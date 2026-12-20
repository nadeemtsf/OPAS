"""Batched catalogue screening for the window search: same decisions, far less work.

``scanner.count_threats_fast`` (the reference) screens objects one at a time:
Skyfield runs SGP4, then rebuilds the TEME -> GCRS -> ITRS rotation for every
flight sample, although those rotations depend only on time. That repeated work
and per-object Python overhead dominated a launch check. This module removes it
in two layers.

1. Radial shell filter (once per search)
   An object can only come within its screening radius of the vehicle if its
   distance from Earth's centre gets close to the vehicle's. ``shell_filter``
   propagates every object across the whole search span at ``SHELL_STEP_S`` and
   records its minimum and maximum geocentric radius (frame-independent, so no
   rotations are needed). An object is skipped for the whole search only if
   that range clears the vehicle's radius range by more than its screening
   radius plus every allowance the reference uses (interval allowance, chord
   sag, radial drift between shell samples under the same acceleration ceiling
   ``encounters`` already assumes, and a 1 km margin). Objects whose SGP4
   propagation reports an error anywhere in the span are always kept, so
   prediction failures are still raised exactly where the reference raises them.
   This is the classic apogee/perigee filter of conjunction screening, using
   propagated radii instead of mean elements.

2. Batched prefilter (every launch)
   ``BatchScreen`` propagates chunks of the remaining objects at once with the
   compiled ``sgp4`` ``SatrecArray``, applies each time's rotation once, and runs
   the broad interval test for a chunk as array operations. Its threshold is
   widened by ``PREFILTER_MARGIN_KM`` (batched and Skyfield positions agree to
   ~1e-11 km), so it can only pass extra objects on. Every object that passes,
   and every object whose propagation fails, goes in catalogue order through the
   reference path (Skyfield propagation and ``encounters.has_close_approach``).

Launch decisions, and errors in strict mode, therefore match
``count_threats_fast(..., stop_after_first=True)``. The one modelling assumption
added is the shell filter's: an SGP4 error confined entirely between two shell
samples 10 s apart, for an object far outside the vehicle's shell, would not be
reported.

Rust core (optional)
   When the ``opas_core`` extension (backend/opas_core, PyO3 + rayon) is
   installed, both layers run in Rust instead: one fused propagate-rotate-screen
   pass per object, in parallel across cores, with no intermediate arrays. It
   only replaces the *rejection* step. Its SGP4 (the ``sgp4`` crate, configured
   for WGS72 and IAU sidereal time like Vallado's "improved" mode) agrees with
   Vallado to within 6e-8 km for near-Earth and 4e-6 km for deep-space orbits on
   the frozen 32,517-object catalogue, so its threshold is widened by
   ``RUST_PREFILTER_MARGIN_KM`` (1 m). Objects it cannot propagate, or that come
   within 50 km of the surface (Vallado's "decayed" error, which the crate does
   not raise), are re-run through Vallado so the reference error is reported.
   Set ``OPAS_DISABLE_RUST=1`` to force the NumPy path.
"""
import os

import numpy as np
from sgp4.api import SatrecArray
from skyfield.framelib import itrs
from skyfield.functions import _T, mxm
from skyfield.sgp4lib import SGP4_ERRORS, TEME

from encounters import RELATIVE_ACCELERATION_KM_S2, WAYPOINT_ALLOWANCE_KM, has_close_approach
from prediction import satellite_positions

DAY_S = 86400.0
CHUNK_SIZE = 1024
# Batched and Skyfield positions agree to ~1e-11 km (only floating-point
# operation order differs); 1 mm is far beyond that yet negligible next to the
# 10 km screening radius.
PREFILTER_MARGIN_KM = 1e-6
SHELL_STEP_S = 10.0
SHELL_CHUNK_SIZE = 256
SHELL_MARGIN_KM = 1.0
# Rust vs Vallado SGP4: <= 4e-6 km on the frozen catalogue; 1 m is ~250x that.
RUST_PREFILTER_MARGIN_KM = 1e-3

try:
    if os.environ.get('OPAS_DISABLE_RUST') == '1':
        raise ImportError('disabled by OPAS_DISABLE_RUST')
    import opas_core
    # Without the built extension, the backend/opas_core source directory still
    # imports as an empty namespace package.
    if not hasattr(opas_core, 'Propagators'):
        raise ImportError('opas_core is not built')
except ImportError:
    opas_core = None
HAS_RUST_CORE = opas_core is not None


def rust_propagators(items):
    """opas_core.Propagators for (sat, doc, radius) items that have a propagator."""
    return opas_core.Propagators(
        [doc['tle_line1'] for _, doc, _ in items], [doc['tle_line2'] for _, doc, _ in items],
        [float(sat.model.jdsatepoch) for sat, _, _ in items],
        [float(sat.model.jdsatepochF) for sat, _, _ in items])


class ScreeningFailure(Exception):
    """An object could not be screened; carries what the reference would report.

    ``kind`` is 'radius' (invalid screening radius), 'propagator' (an object with
    elements but no propagator) or 'prediction' (SGP4 or refinement failure).
    ``index`` is the object's position in the original catalogue list.
    """

    def __init__(self, index, kind, error=None):
        super().__init__(str(error) if error else kind)
        self.index = index
        self.kind = kind
        self.error = error


def _sgp4_time(t):
    """Split a Skyfield Time the way EarthSatellite does for SGP4 (UTC-based)."""
    return t.whole, t.tai_fraction - t._leap_seconds() / DAY_S


def teme_to_itrs_matrices(t):
    """Per-sample rotation taking SGP4 TEME vectors to ITRS, shape (samples, 3, 3).

    Composes the same two Skyfield rotations that ``EarthSatellite.at(t)`` and
    ``frame_xyz(itrs)`` apply, but once for all objects.
    """
    teme_to_gcrs = _T(TEME.rotation_at(t))
    gcrs_to_itrs = itrs.rotation_at(t)
    return np.moveaxis(mxm(gcrs_to_itrs, teme_to_gcrs), -1, 0)


def interval_allowance_km(sample_tt):
    """The reference's allowance per flight interval (see encounters.py)."""
    dt = np.diff(sample_tt) * DAY_S
    return RELATIVE_ACCELERATION_KM_S2 * dt ** 2 / 8 + WAYPOINT_ALLOWANCE_KM


def broad_pass(relative, sample_tt, radii_km, margin_km=PREFILTER_MARGIN_KM):
    """Vectorized form of the broad tests in ``encounters.has_close_approach``.

    ``relative`` is object-minus-vehicle positions, shape (objects, samples, 3).
    Returns a boolean per object: True if the exact check must run.
    """
    radius = radii_km[:, None] + margin_km
    d2 = np.einsum('nsi,nsi->ns', relative, relative)
    flagged = np.any(d2 < radius ** 2, axis=1)
    if relative.shape[1] < 2:
        return flagged
    delta = np.diff(relative, axis=1)
    speed2 = np.einsum('nsi,nsi->ns', delta, delta)
    along = -np.einsum('nsi,nsi->ns', relative[:, :-1], delta)
    fraction = np.clip(np.divide(along, speed2, out=np.zeros_like(speed2), where=speed2 > 0), 0, 1)
    closest = relative[:, :-1] + fraction[..., None] * delta
    closest2 = np.einsum('nsi,nsi->ns', closest, closest)
    flagged |= np.any(closest2 < (radius + interval_allowance_km(sample_tt)[None, :]) ** 2, axis=1)
    return flagged


def shell_filter(scan_items, vehicle_ecef, flight_tt, span_start, span_end, timescale,
                 step_s=SHELL_STEP_S):
    """Indices of objects that could approach the vehicle during the search span.

    ``vehicle_ecef``/``flight_tt`` are one launch's post-ascent samples (their
    shape is the same for every launch); ``span_start``/``span_end`` are Skyfield
    Times covering every instant the vehicle is in flight across the search.
    Returns (kept indices, statistics dict).
    """
    vehicle_r = np.linalg.norm(vehicle_ecef, axis=1)
    # A chord between consecutive flight samples dips inside the shell by at
    # most its sagitta; take the largest over the flight (counted for both bodies).
    chord = np.linalg.norm(np.diff(vehicle_ecef, axis=0), axis=1)
    sagitta = float(np.max(chord ** 2 / (8 * vehicle_r[:-1]))) if len(chord) else 0.0
    drift = RELATIVE_ACCELERATION_KM_S2 * step_s ** 2 / 8
    allowance = interval_allowance_km(flight_tt)
    pad_extra = (float(allowance.max()) if len(allowance) else WAYPOINT_ALLOWANCE_KM) \
        + 2 * sagitta + drift + SHELL_MARGIN_KM

    count = max(2, int(np.ceil((span_end.tt - span_start.tt) * DAY_S / step_s)) + 1)
    times = timescale.tt_jd(np.linspace(span_start.tt, span_end.tt, count))
    jd, fraction = _sgp4_time(times)

    keep = []
    skipped = 0
    tle = [i for i, (sat, _, _) in enumerate(scan_items) if sat is not None]
    tle_set = set(tle)

    def classify(index, r_min, r_max, ok):
        nonlocal skipped
        screening = float(scan_items[index][2])
        if not ok or not np.isfinite(screening) or screening <= 0:
            keep.append(index)  # let the reference path report it
            return
        pad = screening + pad_extra
        if r_min > vehicle_r.max() + pad or r_max < vehicle_r.min() - pad:
            skipped += 1
        else:
            keep.append(index)

    if HAS_RUST_CORE and tle:
        r_min, r_max, ok = rust_propagators([scan_items[i] for i in tle]).radius_bounds(
            np.asarray(jd, dtype=float), np.asarray(fraction, dtype=float))
        for row, index in enumerate(tle):
            classify(index, r_min[row], r_max[row], bool(ok[row]))
    else:
        for start in range(0, len(tle), SHELL_CHUNK_SIZE):
            block = tle[start:start + SHELL_CHUNK_SIZE]
            errors, teme, _ = SatrecArray([scan_items[i][0].model for i in block]).sgp4(jd, fraction)
            radius = np.linalg.norm(teme, axis=2)
            for row, index in enumerate(block):
                r = radius[row]
                classify(index, r.min(), r.max(), not errors[row].any() and np.isfinite(r).all())
    # Static objects and objects without a propagator are never filtered.
    keep.extend(i for i in range(len(scan_items)) if i not in tle_set)
    keep.sort()
    stats = {'shell_engine': 'rust' if HAS_RUST_CORE else 'numpy', 'shell_samples': count, 'shell_step_s': step_s, 'shell_pad_extra_km': round(pad_extra, 4),
             'shell_objects_skipped': skipped, 'shell_objects_kept': len(keep)}
    return keep, stats


class BatchScreen:
    """Prepared catalogue for repeated launch checks (build once per search).

    ``active`` optionally restricts screening to these indices (from
    ``shell_filter``); reported indices always refer to ``scan_items``.
    """

    def __init__(self, scan_items, active=None, chunk_size=CHUNK_SIZE, use_rust=None):
        self.items = scan_items
        order = list(range(len(scan_items))) if active is None else sorted(active)
        self.use_rust = HAS_RUST_CORE if use_rust is None else (use_rust and HAS_RUST_CORE)
        if self.use_rust:
            self.order = np.array(order, dtype=int)
            self.tle_rows = np.array([k for k, i in enumerate(order) if scan_items[i][0] is not None],
                                     dtype=int)
            self.static_rows = np.array(
                [k for k, i in enumerate(order) if scan_items[i][0] is None
                 and not (scan_items[i][1].get('tle_line1') or scan_items[i][1].get('tle_line2'))],
                dtype=int)
            self.radii = np.array([float(scan_items[i][2]) for i in order], dtype=float)
            self.propagators = rust_propagators([scan_items[i] for i in self.order[self.tle_rows]])
            self.chunks = []
            return
        self.chunks = []
        for start in range(0, len(order), chunk_size):
            index = np.array(order[start:start + chunk_size], dtype=int)
            chunk = [scan_items[i] for i in index]
            tle = [k for k, (sat, _, _) in enumerate(chunk) if sat is not None]
            static = [k for k, (sat, doc, _) in enumerate(chunk)
                      if sat is None and not (doc.get('tle_line1') or doc.get('tle_line2'))]
            self.chunks.append({
                'index': index,
                'items': chunk,
                'tle': np.array(tle, dtype=int),
                'static': np.array(static, dtype=int),
                'satrecs': SatrecArray([chunk[k][0].model for k in tle]) if tle else None,
                'radii': np.array([float(item[2]) for item in chunk], dtype=float),
            })

    def first_obstruction(self, t_samples, vehicle_ecef, strict):
        """Index of the first object (catalogue order) with a close approach, or None.

        Raises ``ScreeningFailure`` where the reference implementation would
        raise or, in non-strict mode, count a failed prediction as obstructed.
        """
        if self.use_rust:
            return self._first_obstruction_rust(t_samples, vehicle_ecef, strict)
        from proximity import geodetic_to_ecef  # local: avoids an import cycle

        rotation = teme_to_itrs_matrices(t_samples)
        jd, fraction = _sgp4_time(t_samples)
        sample_tt = t_samples.tt

        for chunk in self.chunks:
            items, radii = chunk['items'], chunk['radii']
            needs_exact = np.zeros(len(items), dtype=bool)
            failed = {}

            if chunk['satrecs'] is not None:
                errors, teme, _ = chunk['satrecs'].sgp4(jd, fraction)
                positions = np.einsum('sij,nsj->nsi', rotation, teme)
                for row, k in enumerate(chunk['tle']):
                    codes = errors[row]
                    if codes.any():
                        messages = sorted({SGP4_ERRORS[int(c)] for c in codes if c})
                        failed[int(k)] = ValueError('SGP4: ' + '; '.join(messages))
                    elif not np.isfinite(positions[row]).all():
                        failed[int(k)] = ValueError('Orbital prediction returned non-finite coordinates.')
                rows = np.array([r for r, k in enumerate(chunk['tle']) if int(k) not in failed], dtype=int)
                if len(rows):
                    tle = chunk['tle'][rows]
                    needs_exact[tle] = broad_pass(positions[rows] - vehicle_ecef[None], sample_tt, radii[tle])

            if len(chunk['static']):
                static = chunk['static']
                fixed = np.array([geodetic_to_ecef(items[k][1]['location']['coordinates'][1],
                                                   items[k][1]['location']['coordinates'][0],
                                                   items[k][1]['altitude_km']) for k in static])
                relative = fixed[:, None, :] - vehicle_ecef[None]
                needs_exact[static] = broad_pass(relative, sample_tt, radii[static])

            # Hand over in catalogue order so the first decision matches the reference.
            in_scope = set(chunk['tle'].tolist()) | set(chunk['static'].tolist())
            for k in range(len(items)):
                position = int(chunk['index'][k])
                if not np.isfinite(radii[k]) or radii[k] <= 0:
                    raise ScreeningFailure(position, 'radius')
                if k not in in_scope:
                    raise ScreeningFailure(position, 'propagator')
                if k in failed:
                    raise ScreeningFailure(position, 'prediction', failed[k])
                if not needs_exact[k]:
                    continue
                sat, doc, radius = items[k]
                if sat is None:
                    coords = doc['location']['coordinates']
                    xyz = np.broadcast_to(geodetic_to_ecef(coords[1], coords[0], doc['altitude_km']),
                                          vehicle_ecef.shape)
                else:
                    try:
                        xyz = satellite_positions(sat, t_samples)
                    except Exception as error:
                        raise ScreeningFailure(position, 'prediction', error) from error
                try:
                    obstructed = has_close_approach(sat, xyz, vehicle_ecef, sample_tt, radius,
                                                    t_samples.ts, strict=strict)
                except ValueError as error:
                    raise ScreeningFailure(position, 'prediction', error) from error
                if obstructed:
                    return position
        return None

    def _first_obstruction_rust(self, t_samples, vehicle_ecef, strict):
        from proximity import geodetic_to_ecef  # local: avoids an import cycle

        jd, fraction = _sgp4_time(t_samples)
        sample_tt = t_samples.tt
        flags = np.zeros(len(self.order), dtype=np.uint8)
        if len(self.tle_rows):
            flags[self.tle_rows] = self.propagators.screen(
                np.arange(len(self.tle_rows), dtype=np.int64),
                np.asarray(jd, dtype=float), np.asarray(fraction, dtype=float),
                np.ascontiguousarray(teme_to_itrs_matrices(t_samples)),
                np.ascontiguousarray(vehicle_ecef, dtype=float),
                np.ascontiguousarray(interval_allowance_km(sample_tt)),
                self.radii[self.tle_rows], RUST_PREFILTER_MARGIN_KM)
        if len(self.static_rows):
            fixed = np.array([geodetic_to_ecef(self.items[i][1]['location']['coordinates'][1],
                                               self.items[i][1]['location']['coordinates'][0],
                                               self.items[i][1]['altitude_km'])
                              for i in self.order[self.static_rows]])
            flagged = broad_pass(fixed[:, None, :] - vehicle_ecef[None], sample_tt, self.radii[self.static_rows])
            flags[self.static_rows] = np.where(flagged, opas_core.NEEDS_EXACT, opas_core.CLEAR)

        tle_rows, static_rows = set(self.tle_rows.tolist()), set(self.static_rows.tolist())
        for k, position in enumerate(self.order):
            position = int(position)
            radius = self.radii[k]
            if not np.isfinite(radius) or radius <= 0:
                raise ScreeningFailure(position, 'radius')
            if k not in tle_rows and k not in static_rows:
                raise ScreeningFailure(position, 'propagator')
            if flags[k] == opas_core.CLEAR:
                continue
            sat, doc, radius = self.items[position]
            if sat is None:
                coords = doc['location']['coordinates']
                xyz = np.broadcast_to(geodetic_to_ecef(coords[1], coords[0], doc['altitude_km']),
                                      vehicle_ecef.shape)
            else:
                # NEEDS_EXACT or FAILED: the reference propagator decides, and
                # raises its own error if the prediction really fails.
                try:
                    xyz = satellite_positions(sat, t_samples)
                except Exception as error:
                    raise ScreeningFailure(position, 'prediction', error) from error
            try:
                obstructed = has_close_approach(sat, xyz, vehicle_ecef, sample_tt, radius,
                                                t_samples.ts, strict=strict)
            except ValueError as error:
                raise ScreeningFailure(position, 'prediction', error) from error
            if obstructed:
                return position
        return None
