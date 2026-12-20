# Benchmarks

All numbers use the frozen ISS scenario from the [research audit](../validation/README.md):
the 32,517-object Space-Track snapshot of 2026-09-21 (SHA-256 `c13469e0…`), the
11,997 objects in the 320–520 km band, a Cape Canaveral launch to 420 km at 51.6°,
and a 6-hour search horizon with 10-second launch steps. The frozen data lives on
`research-branch`; check it out next to this repository as `../OPAS-research`.

## Results (2026-12-19)

Same machine for every row: 2-vCPU cloud VM (Intel Xeon @ 2.10 GHz), Python 3.13.18,
NumPy 2.5.5, Skyfield 1.55, sgp4 2.27, Rust 1.97, `OPENBLAS_NUM_THREADS=1`.

| Version | Clear launch check | Obstructed check | Full 6-h search (2 workers) |
| --- | ---: | ---: | ---: |
| Reference: one object at a time through Skyfield | 6.73 s | 5.34 s | 2,312.8 s |
| Batched SGP4, shared rotations (NumPy) | 3.40 s | 3.46 s | — |
| Batched, Rust core | 0.88 s | 0.90 s | — |
| + radial shell filter (NumPy) | 0.21 s | 0.20 s | 108.6 s |
| + radial shell filter, Rust core | **0.082 s** | **0.071 s** | **56.0 s** |

The shell filter runs once per search: 13.2 s with NumPy, 4.3 s with the Rust core. It
keeps 669 of the 11,997 candidates. Its cost is included in the full-search times.

**Every full search made identical decisions:** the same 691 launch times, the same
obstructed/clear classification at each (126 obstructed), and the same returned windows as
the recorded 2026-10-06 run in `validation/results/rerun_20261006T115728Z/`.

The reference full search overlapped with some lower-priority build and test jobs on the
same VM, so its time may be slightly high; the other rows ran on an idle machine. The
per-check rows are medians over five recorded clear and five recorded obstructed launches.

Raw results, including every launch decision and the source checksums of the code that
ran, are in [`results/20261219_iss_6h/`](results/20261219_iss_6h/).

## Where the time went

Profiling one clear check of the reference (`--profile`) showed:

| Share | Work |
| ---: | --- |
| 35% | SGP4 itself (Vallado's C++ via the `sgp4` package) |
| ~33% | Skyfield rebuilding the TEME→GCRS→ITRS rotation for each of 11,997 objects, though it depends only on time |
| ~19% | Per-object screening in NumPy |
| rest | Python per-object overhead |

The fixes, in [`backend/batch_screen.py`](../backend/batch_screen.py) and
[`backend/opas_core`](../backend/opas_core):

1. **Batched propagation:** `SatrecArray` for whole chunks and one rotation per instant.
2. **Radial shell filter:** the classic apogee/perigee filter of conjunction screening, using
   propagated radii instead of mean elements, with every allowance of the reference added.
3. **Rust core:** fused propagate-rotate-screen per object, parallel with rayon, no
   intermediate arrays.

All three only *reject* objects that cannot obstruct a launch; anything they flag goes
through the unchanged reference path, which is why decisions are identical.

## Reproducing

```bash
# Build the optional Rust core (needs a Rust toolchain); skip to measure the NumPy path.
pip install ./backend/opas_core

# Per-check timings: --mode reference | batched | shell; OPAS_DISABLE_RUST=1 forces NumPy.
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python benchmarks/bench_launch_checks.py \
    --research-root ../OPAS-research/research --mode shell --output check.json

# Full 6-hour search with the validation harness.
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python validation/verify_iss_windows.py \
    --research-root ../OPAS-research/research --phase search --horizon-hours 6 \
    --launch-step-s 10 --workers 2 --output search.json
```

To time the reference full search, run the same command on a checkout from before
`batch_screen.py` was introduced (`git worktree add ../opas-baseline <commit>`).
