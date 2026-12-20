"""Benchmark single launch checks of the ISS window search on the frozen catalogue.

A launch check is the unit of work the safe-window search repeats hundreds of
times: screen every candidate object against one launch's flight. Clear
launches are the expensive case (every object must be screened); obstructed
launches stop at the first close approach.

Modes:
  reference  scanner.count_threats_fast: one object at a time through Skyfield
  batched    batch_screen.BatchScreen over all candidates
  shell      BatchScreen after the radial shell filter for the recorded 6-hour horizon
             (what the window search now runs; filter cost reported separately)

Usage, from the repository root (the frozen data lives on research-branch):

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python benchmarks/bench_launch_checks.py \
        --research-root ../OPAS-research/research --mode shell [--profile out.prof] [--output result.json]

Launch times are taken from the recorded 2026-10-06 ISS search, so their
expected classifications are known and every timed check is also verified.
"""
import argparse
import cProfile
import gzip
import hashlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import platform
import statistics
import sys
import time

os.environ.setdefault('MONGO_URI', 'mongodb://localhost:1/?serverSelectionTimeoutMS=1')
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'backend'))
import scanner  # noqa: E402
from orbital import generate_trajectory  # noqa: E402
from proximity import screening_radius_km  # noqa: E402
from batch_screen import BatchScreen, shell_filter  # noqa: E402

# (launch time, obstructed) pairs from validation/results/rerun_20261006T115728Z/iss_search.json
LAUNCHES = [
    ('2026-09-21T09:13:54.811735+00:00', False),
    ('2026-09-21T09:58:54.811735+00:00', False),
    ('2026-09-21T10:52:04.811735+00:00', False),
    ('2026-09-21T10:59:44.811735+00:00', False),
    ('2026-09-21T11:07:24.811735+00:00', False),
    ('2026-09-21T08:52:54.811735+00:00', True),
    ('2026-09-21T10:57:04.811735+00:00', True),
    ('2026-09-21T11:19:14.811735+00:00', True),
    ('2026-09-21T12:25:54.811735+00:00', True),
    ('2026-09-21T12:40:24.811735+00:00', True),
]


def load_iss_scenario(research_root):
    meta = json.loads((research_root / 'data/snapshot_meta.json').read_text())
    raw = gzip.decompress((research_root / 'data' / meta['file']).read_bytes())
    if hashlib.sha256(raw).hexdigest() != meta['sha256_uncompressed']:
        raise ValueError('snapshot checksum mismatch')
    docs = [json.loads(line) for line in raw.splitlines()]
    candidates = [d for d in docs if isinstance(d.get('altitude_km'), (int, float))
                  and 320 <= d['altitude_km'] <= 520]
    if len(candidates) != 11997:
        raise ValueError('ISS candidate count mismatch')
    t0 = datetime.fromisoformat(meta['exported_at_utc'])

    def age(line):
        yr = int(line[18:20])
        epoch = datetime(yr + (1900 if yr >= 57 else 2000), 1, 1, tzinfo=t0.tzinfo)
        return (t0 - epoch - timedelta(days=float(line[20:32]) - 1)).total_seconds() / 86400

    items = [(scanner.get_sat(d), d, screening_radius_km(10, age(d['tle_line1']))) for d in candidates]
    if any(sat is None for sat, _, _ in items):
        raise ValueError('satellite construction failed')
    return items, generate_trajectory(28.573, -80.649, 420, 51.6), meta


HORIZON = timedelta(hours=6)  # the recorded search's horizon, from the snapshot epoch


def make_check(mode, items, trajectory, t0):
    """Return (check function, preparation statistics) for a mode."""
    if mode == 'reference':
        def check(launch_iso):
            t = scanner.ts.from_datetime(datetime.fromisoformat(launch_iso))
            return scanner.count_threats_fast(items, trajectory, 420, t, 10,
                                              stop_after_first=True, strict=True) > 0
        return check, {}
    stats = {}
    active = None
    if mode == 'shell':
        before = time.perf_counter()
        start = scanner.ts.from_datetime(t0)
        flight_ecef, flight_t = scanner._flight_samples(trajectory, 420, start)
        first_s = (flight_t.tt[0] - start.tt) * 86400
        last_s = (flight_t.tt[-1] - start.tt) * 86400
        active, stats = shell_filter(items, flight_ecef, flight_t.tt,
                                     scanner.ts.from_datetime(t0 + timedelta(seconds=first_s - 60)),
                                     scanner.ts.from_datetime(t0 + HORIZON + timedelta(seconds=last_s + 60)),
                                     scanner.ts)
        stats['shell_filter_seconds'] = round(time.perf_counter() - before, 3)
    screen = BatchScreen(items, active)

    def check(launch_iso):
        t = scanner.ts.from_datetime(datetime.fromisoformat(launch_iso))
        return scanner.first_threat_batched(screen, trajectory, 420, t, strict=True)
    return check, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--research-root', type=Path, required=True)
    ap.add_argument('--mode', choices=['reference', 'batched', 'shell'], default='shell')
    ap.add_argument('--profile', type=Path, help='write a cProfile of one clear launch check')
    ap.add_argument('--output', type=Path, help='write timings as JSON')
    args = ap.parse_args()

    started = time.perf_counter()
    items, trajectory, meta = load_iss_scenario(args.research_root)
    setup_s = time.perf_counter() - started
    t0 = datetime.fromisoformat(meta['exported_at_utc'])
    check, prep = make_check(args.mode, items, trajectory, t0)
    if prep:
        print('preparation:', json.dumps(prep), flush=True)

    if args.profile:
        cProfile.runctx('check(LAUNCHES[0][0])', globals(), locals(), str(args.profile))

    rows = []
    for launch, expected in LAUNCHES:
        before = time.perf_counter()
        obstructed = check(launch)
        elapsed = time.perf_counter() - before
        if obstructed != expected:
            raise AssertionError(f'{launch}: obstructed={obstructed}, recorded {expected}')
        rows.append({'launch_time': launch, 'obstructed': obstructed, 'seconds': round(elapsed, 4)})
        print(f"{launch}  {'obstructed' if obstructed else 'clear     '}  {elapsed:7.3f} s", flush=True)

    clear = [r['seconds'] for r in rows if not r['obstructed']]
    blocked = [r['seconds'] for r in rows if r['obstructed']]
    result = {
        'mode': args.mode, 'preparation': prep,
        'snapshot_sha256': meta['sha256_uncompressed'], 'candidates': len(items),
        'setup_seconds': round(setup_s, 2),
        'clear_median_s': round(statistics.median(clear), 4),
        'obstructed_median_s': round(statistics.median(blocked), 4),
        'checks': rows,
        'environment': {'python': platform.python_version(), 'machine': platform.machine(),
                        'cpu_count': os.cpu_count()},
    }
    print(f"\n[{args.mode}] clear median {result['clear_median_s']} s | obstructed median {result['obstructed_median_s']} s "
          f"| {len(items)} candidates | setup {result['setup_seconds']} s")
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
