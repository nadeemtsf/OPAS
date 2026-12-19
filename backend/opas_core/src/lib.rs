//! Parallel SGP4 screening kernels for OPAS.
//!
//! These kernels only *reject* objects that cannot obstruct a launch. Anything
//! they flag, and anything they cannot propagate, is re-checked by the Python
//! reference path (Skyfield + Vallado SGP4 + `encounters.has_close_approach`),
//! so launch decisions do not depend on this crate's numerics beyond the
//! measured agreement covered by the caller's margin.
//!
//! Propagation uses the `sgp4` crate with the WGS72 geopotential and the IAU
//! sidereal-time expression, matching the Vallado "improved" mode that Skyfield
//! uses. Work is spread across objects with rayon and runs without the GIL.

use numpy::{PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use sgp4::{iau_epoch_to_sidereal_time, Constants, Elements, MinutesSinceEpoch, Orbit, WGS72};

/// WGS72 equatorial radius (km). Vallado reports error 6 ("decayed") when the
/// satellite drops below roughly one Earth radius; this crate does not, so any
/// sample within `DECAY_GUARD_KM` of it is reported as a failure and left to
/// the reference path.
const EARTH_RADIUS_KM: f64 = 6378.135;
const DECAY_GUARD_KM: f64 = 50.0;

/// Flags returned by `screen`.
const CLEAR: u8 = 0;
const NEEDS_EXACT: u8 = 1;
const FAILED: u8 = 2;

struct Satellite {
    constants: Constants,
    epoch_jd: f64,
    epoch_fr: f64,
}

fn build(line1: &str, line2: &str, epoch_jd: f64, epoch_fr: f64) -> Option<Satellite> {
    let elements = Elements::from_tle(None, line1.as_bytes(), line2.as_bytes()).ok()?;
    let deg = std::f64::consts::PI / 180.0;
    let orbit = Orbit::from_kozai_elements(
        &WGS72,
        elements.inclination * deg,
        elements.right_ascension * deg,
        elements.eccentricity,
        elements.argument_of_perigee * deg,
        elements.mean_anomaly * deg,
        elements.mean_motion * (std::f64::consts::PI / 720.0),
    )
    .ok()?;
    let constants = Constants::new(
        WGS72,
        iau_epoch_to_sidereal_time,
        elements.epoch(),
        elements.drag_term,
        orbit,
    )
    .ok()?;
    Some(Satellite {
        constants,
        epoch_jd,
        epoch_fr,
    })
}

impl Satellite {
    /// TEME position (km) at a split Julian date, or None on any failure.
    #[inline]
    fn position(&self, jd: f64, fr: f64) -> Option<[f64; 3]> {
        // Same split arithmetic as Vallado's sgp4 wrapper.
        let minutes = ((jd - self.epoch_jd) + (fr - self.epoch_fr)) * 1440.0;
        let p = self
            .constants
            .propagate(MinutesSinceEpoch(minutes))
            .ok()?
            .position;
        let r2 = p[0] * p[0] + p[1] * p[1] + p[2] * p[2];
        if !r2.is_finite() || r2.sqrt() < EARTH_RADIUS_KM + DECAY_GUARD_KM {
            return None;
        }
        Some(p)
    }
}

/// (minimum radius, maximum radius, propagated without error) per object.
type RadiusBounds<'py> = (
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<bool>>,
);

/// A catalogue of SGP4 propagators, built once and reused for every launch.
#[pyclass(frozen)]
struct Propagators {
    satellites: Vec<Option<Satellite>>,
}

#[pymethods]
impl Propagators {
    /// `epoch_jd`/`epoch_fr` are Vallado's `jdsatepoch`/`jdsatepochF` for each TLE,
    /// so minutes-since-epoch are computed exactly as the reference does.
    #[new]
    fn new(
        lines1: Vec<String>,
        lines2: Vec<String>,
        epoch_jd: Vec<f64>,
        epoch_fr: Vec<f64>,
    ) -> PyResult<Self> {
        let n = lines1.len();
        if lines2.len() != n || epoch_jd.len() != n || epoch_fr.len() != n {
            return Err(PyValueError::new_err("input lengths differ"));
        }
        let satellites = (0..n)
            .into_par_iter()
            .map(|i| build(&lines1[i], &lines2[i], epoch_jd[i], epoch_fr[i]))
            .collect();
        Ok(Propagators { satellites })
    }

    fn __len__(&self) -> usize {
        self.satellites.len()
    }

    /// Minimum and maximum geocentric radius (km) of each object over the given
    /// times, and whether every sample propagated. Radius is frame-independent,
    /// so TEME output is used directly.
    fn radius_bounds<'py>(
        &self,
        py: Python<'py>,
        jd: PyReadonlyArray1<'py, f64>,
        fr: PyReadonlyArray1<'py, f64>,
    ) -> PyResult<RadiusBounds<'py>> {
        let jd = jd.as_slice()?.to_vec();
        let fr = fr.as_slice()?.to_vec();
        if jd.len() != fr.len() {
            return Err(PyValueError::new_err("jd and fr lengths differ"));
        }
        let results: Vec<(f64, f64, bool)> = py.allow_threads(|| {
            self.satellites
                .par_iter()
                .map(|sat| {
                    let Some(sat) = sat else {
                        return (f64::NAN, f64::NAN, false);
                    };
                    let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
                    for k in 0..jd.len() {
                        match sat.position(jd[k], fr[k]) {
                            Some(p) => {
                                let r = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt();
                                lo = lo.min(r);
                                hi = hi.max(r);
                            }
                            None => return (f64::NAN, f64::NAN, false),
                        }
                    }
                    (lo, hi, true)
                })
                .collect()
        });
        let lo: Vec<f64> = results.iter().map(|r| r.0).collect();
        let hi: Vec<f64> = results.iter().map(|r| r.1).collect();
        let ok: Vec<bool> = results.iter().map(|r| r.2).collect();
        Ok((
            PyArray1::from_vec(py, lo),
            PyArray1::from_vec(py, hi),
            PyArray1::from_vec(py, ok),
        ))
    }

    /// Fused broad screen for one launch: propagate, rotate TEME->ITRS with the
    /// caller's per-sample matrices, and apply the reference's point and
    /// interval tests with radii widened by `margin_km`.
    ///
    /// `indices` selects the objects to screen. Returns one flag per index:
    /// 0 = cannot obstruct, 1 = needs the exact check, 2 = propagation failed.
    #[allow(clippy::too_many_arguments)]
    fn screen<'py>(
        &self,
        py: Python<'py>,
        indices: PyReadonlyArray1<'py, i64>,
        jd: PyReadonlyArray1<'py, f64>,
        fr: PyReadonlyArray1<'py, f64>,
        rotation: PyReadonlyArray3<'py, f64>,
        vehicle: PyReadonlyArray2<'py, f64>,
        allowance: PyReadonlyArray1<'py, f64>,
        radii: PyReadonlyArray1<'py, f64>,
        margin_km: f64,
    ) -> PyResult<Bound<'py, PyArray1<u8>>> {
        let indices = indices.as_slice()?.to_vec();
        let jd = jd.as_slice()?.to_vec();
        let fr = fr.as_slice()?.to_vec();
        let s = jd.len();
        let rot = rotation.as_array();
        let veh = vehicle.as_array();
        if fr.len() != s || rot.shape() != [s, 3, 3] || veh.shape() != [s, 3] {
            return Err(PyValueError::new_err(
                "sample arrays have inconsistent shapes",
            ));
        }
        let allowance = allowance.as_slice()?.to_vec();
        if s > 1 && allowance.len() != s - 1 {
            return Err(PyValueError::new_err(
                "allowance must have one value per interval",
            ));
        }
        let radii = radii.as_slice()?.to_vec();
        if radii.len() != indices.len() {
            return Err(PyValueError::new_err("one radius per index is required"));
        }
        let rot: Vec<[[f64; 3]; 3]> = (0..s)
            .map(|k| {
                let mut m = [[0.0; 3]; 3];
                for i in 0..3 {
                    for j in 0..3 {
                        m[i][j] = rot[[k, i, j]];
                    }
                }
                m
            })
            .collect();
        let veh: Vec<[f64; 3]> = (0..s)
            .map(|k| [veh[[k, 0]], veh[[k, 1]], veh[[k, 2]]])
            .collect();
        for &i in &indices {
            if i < 0 || i as usize >= self.satellites.len() {
                return Err(PyValueError::new_err("index out of range"));
            }
        }

        let flags: Vec<u8> = py.allow_threads(|| {
            indices
                .par_iter()
                .zip(radii.par_iter())
                .map(|(&index, &radius)| {
                    let Some(sat) = &self.satellites[index as usize] else {
                        return FAILED;
                    };
                    let r = radius + margin_km;
                    let mut previous: Option<[f64; 3]> = None;
                    let mut needs_exact = false;
                    for k in 0..s {
                        let Some(p) = sat.position(jd[k], fr[k]) else {
                            return FAILED;
                        };
                        let m = &rot[k];
                        let rel = [
                            m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] - veh[k][0],
                            m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] - veh[k][1],
                            m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2] - veh[k][2],
                        ];
                        if !needs_exact {
                            if dot(&rel, &rel) < r * r {
                                needs_exact = true;
                            } else if let Some(prev) = previous {
                                // Closest point on the chord between consecutive
                                // relative positions (as in has_close_approach).
                                let delta = [rel[0] - prev[0], rel[1] - prev[1], rel[2] - prev[2]];
                                let speed2 = dot(&delta, &delta);
                                let f = if speed2 > 0.0 {
                                    (-dot(&prev, &delta) / speed2).clamp(0.0, 1.0)
                                } else {
                                    0.0
                                };
                                let c = [
                                    prev[0] + f * delta[0],
                                    prev[1] + f * delta[1],
                                    prev[2] + f * delta[2],
                                ];
                                let limit = r + allowance[k - 1];
                                if dot(&c, &c) < limit * limit {
                                    needs_exact = true;
                                }
                            }
                        }
                        // Keep propagating after a flag so failures still surface,
                        // exactly as the reference propagates the whole flight.
                        previous = Some(rel);
                    }
                    if needs_exact {
                        NEEDS_EXACT
                    } else {
                        CLEAR
                    }
                })
                .collect()
        });
        Ok(PyArray1::from_vec(py, flags))
    }
}

#[inline]
fn dot(a: &[f64; 3], b: &[f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// TEME position (km) of TLE `line1`/`line2` at each split Julian date, for
/// cross-checking this crate against the reference propagator. NaN on failure.
#[pyfunction]
fn propagate_teme<'py>(
    py: Python<'py>,
    line1: &str,
    line2: &str,
    epoch_jd: f64,
    epoch_fr: f64,
    jd: PyReadonlyArray1<'py, f64>,
    fr: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let sat = build(line1, line2, epoch_jd, epoch_fr)
        .ok_or_else(|| PyValueError::new_err("could not initialize SGP4 from these elements"))?;
    let (jd, fr) = (jd.as_slice()?, fr.as_slice()?);
    let mut out = Vec::with_capacity(jd.len() * 3);
    for k in 0..jd.len() {
        let minutes = ((jd[k] - sat.epoch_jd) + (fr[k] - sat.epoch_fr)) * 1440.0;
        match sat.constants.propagate(MinutesSinceEpoch(minutes)) {
            Ok(p) => out.extend_from_slice(&p.position),
            Err(_) => out.extend_from_slice(&[f64::NAN; 3]),
        }
    }
    Ok(PyArray1::from_vec(py, out))
}

#[pymodule]
fn opas_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Propagators>()?;
    m.add_function(wrap_pyfunction!(propagate_teme, m)?)?;
    m.add("CLEAR", CLEAR)?;
    m.add("NEEDS_EXACT", NEEDS_EXACT)?;
    m.add("FAILED", FAILED)?;
    m.add("DECAY_GUARD_KM", DECAY_GUARD_KM)?;
    Ok(())
}
