"""The batched screen must make exactly the reference's decisions.

``batch_screen`` replaces one-object-at-a-time Skyfield screening in the window
search. These tests compare it with ``scanner.count_threats_fast`` (the
reference) on synthetic catalogues: clear and obstructed launches, objects whose
SGP4 propagation fails, static objects, different catalogue orders, and the
radial shell filter.
"""
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np

os.environ['MONGO_URI'] = 'mongodb://localhost:1/?serverSelectionTimeoutMS=1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scanner
import batch_screen
from batch_screen import BatchScreen, broad_pass, shell_filter, teme_to_itrs_matrices, _sgp4_time
from encounters import has_close_approach
from orbital import generate_trajectory
from prediction import satellite_positions
from skyfield.api import EarthSatellite
from sgp4.api import SatrecArray
from windows import WindowVerificationError

MU = 398600.4418
EPOCH = '26263.50000000'  # 2026-09-20 12:00 UTC
LAUNCH = datetime(2026, 9, 20, 18, 0, tzinfo=timezone.utc)
TRAJECTORY = generate_trajectory(28.573, -80.649, 420, 51.6)


def checksum(line):
    total = sum(int(c) if c.isdigit() else (1 if c == '-' else 0) for c in line[:68])
    return line[:68] + str(total % 10)


def tle(norad, altitude_km, inclination, raan, anomaly, bstar='00000-0'):
    """Synthetic near-circular TLE at `altitude_km` (format-exact, valid checksum)."""
    a = 6378.137 + altitude_km
    mean_motion = math.sqrt(MU / a ** 3) * 86400 / (2 * math.pi)
    line1 = checksum(f'1 {norad:05d}U 26001A   {EPOCH}  .00000000  00000-0  {bstar} 0  999 ')
    line2 = checksum(f'2 {norad:05d} {inclination:8.4f} {raan:8.4f} 0001000  90.0000 {anomaly:8.4f} '
                     f'{mean_motion:11.8f}    1 ')
    return line1, line2


def tle_item(norad, altitude_km, rng, radius=10.0, **kwargs):
    line1, line2 = tle(norad, altitude_km, rng.uniform(45, 100), rng.uniform(0, 360),
                       rng.uniform(0, 360), **kwargs)
    doc = {'name': f'OBJ {norad}', 'norad_id': norad, 'altitude_km': altitude_km,
           'tle_line1': line1, 'tle_line2': line2, 'location': {'type': 'Point', 'coordinates': [0, 0]}}
    return (EarthSatellite(line1, line2, doc['name'], scanner.ts), doc, radius)


def static_item(lat, lon, alt, radius=10.0, norad=1):
    doc = {'name': 'STATIC', 'norad_id': norad, 'altitude_km': alt,
           'location': {'type': 'Point', 'coordinates': [lon, lat]}}
    return (None, doc, radius)


def failing_item(norad=99001):
    # A huge drag term on a low orbit makes SGP4 report an error at every time.
    line1, line2 = tle(norad, 150, 51.6, 100, 270, bstar='50000-0')
    doc = {'name': 'FAILING', 'norad_id': norad, 'altitude_km': 420,
           'tle_line1': line1, 'tle_line2': line2, 'location': {'type': 'Point', 'coordinates': [0, 0]}}
    return (EarthSatellite(line1, line2, doc['name'], scanner.ts), doc, 10.0)


def outcome(function):
    """Decision, or the error message, so strict-mode errors are compared too."""
    try:
        return bool(function())
    except WindowVerificationError as error:
        return f'error: {error}'


def reference(items, launch, strict):
    t = scanner.ts.from_datetime(launch)
    return outcome(lambda: scanner.count_threats_fast(items, TRAJECTORY, 420, t, 10,
                                                      stop_after_first=True, strict=strict) > 0)


# Every parity test runs on the NumPy engine and, when the extension is built,
# on the Rust core too.
ENGINES = [False] + ([True] if batch_screen.HAS_RUST_CORE else [])


def batched(items, launch, strict, active=None, use_rust=False):
    t = scanner.ts.from_datetime(launch)
    screen = BatchScreen(items, active, chunk_size=7, use_rust=use_rust)  # small chunks: boundaries
    return outcome(lambda: scanner.first_threat_batched(screen, TRAJECTORY, 420, t, strict=strict))


def on_path_waypoint(launch, index=300):
    """A static object sitting on the vehicle's post-ascent path."""
    wp = TRAJECTORY[index]
    return static_item(wp['lat'], wp['lon'], wp['alt'], norad=2)


class PositionTests(unittest.TestCase):
    def test_batched_positions_match_skyfield(self):
        rng = random.Random(1)
        items = [tle_item(10000 + i, rng.uniform(350, 500), rng) for i in range(20)]
        _, t_samples = scanner._flight_samples(TRAJECTORY, 420, scanner.ts.from_datetime(LAUNCH))
        _, teme, _ = SatrecArray([sat.model for sat, _, _ in items]).sgp4(*_sgp4_time(t_samples))
        batched_positions = np.einsum('sij,nsj->nsi', teme_to_itrs_matrices(t_samples), teme)
        skyfield = np.stack([satellite_positions(sat, t_samples) for sat, _, _ in items])
        self.assertLess(np.abs(batched_positions - skyfield).max(), 1e-8)  # km


class EngineSelectionTests(unittest.TestCase):
    def test_unbuilt_source_directory_is_not_mistaken_for_the_rust_core(self):
        # backend/opas_core (the crate source) is importable as a namespace package.
        code = 'import sys, types; sys.modules["opas_core"] = types.ModuleType("opas_core"); ' \
               'import batch_screen; print(batch_screen.HAS_RUST_CORE)'
        result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(result.stdout.strip(), 'False', result.stderr)


class DecisionParityTests(unittest.TestCase):
    def test_random_catalogues_match_the_reference(self):
        for seed in range(6):
            rng = random.Random(seed)
            items = [tle_item(20000 + i, rng.uniform(380, 460), rng, radius=rng.choice([10, 50, 400]))
                     for i in range(25)]
            for hours in (0, 1.5, 4):
                launch = LAUNCH + timedelta(hours=hours)
                for strict in (False, True):
                    expected = reference(items, launch, strict)
                    for rust in ENGINES:
                        with self.subTest(seed=seed, hours=hours, strict=strict, rust=rust):
                            self.assertEqual(batched(items, launch, strict, use_rust=rust), expected)

    def test_obstruction_and_failure_order_is_preserved(self):
        rng = random.Random(7)
        clear = [tle_item(30000 + i, 600, rng) for i in range(10)]  # far above the vehicle
        blocker, failing = on_path_waypoint(LAUNCH), failing_item()
        cases = {
            'blocker first': clear[:5] + [blocker] + clear[5:] + [failing],
            'failure first': clear[:3] + [failing] + clear[3:] + [blocker],
            'failure only': clear + [failing],
            'clear': clear,
        }
        for name, items in cases.items():
            for strict in (False, True):
                expected = reference(items, LAUNCH, strict)
                for rust in ENGINES:
                    with self.subTest(case=name, strict=strict, rust=rust):
                        self.assertEqual(batched(items, LAUNCH, strict, use_rust=rust), expected)
        self.assertTrue(reference(cases['blocker first'], LAUNCH, True) is True)
        self.assertIn('Orbital verification failed for object 99001',
                      reference(cases['failure first'], LAUNCH, True))

    def test_invalid_radius_and_missing_propagator_errors_match(self):
        rng = random.Random(3)
        ok = tle_item(40000, 420, rng)
        bad_radius = (ok[0], ok[1], float('nan'))
        no_propagator = (None, {**ok[1], 'norad_id': 40001}, 10.0)
        for items in ([ok, bad_radius], [ok, no_propagator]):
            for strict in (False, True):
                for rust in ENGINES:
                    with self.subTest(items=[i[2] for i in items], strict=strict, rust=rust):
                        self.assertEqual(batched(items, LAUNCH, strict, use_rust=rust),
                                         reference(items, LAUNCH, strict))


class BroadPassTests(unittest.TestCase):
    def test_archived_waypoint_gaps_and_real_decay_are_handled(self):
        fixtures = Path(__file__).parent/'fixtures'
        gaps = json.loads((fixtures/'gap_cases.json').read_text())
        decayed = json.loads((fixtures/'decayed_prediction.json').read_text())
        for rust in ENGINES:
            for entry in gaps['cases']:
                alt, inc = (420, 51.6) if entry['preset'] == 'iss' else (550, 53)
                launch = datetime.fromisoformat(gaps['t0']) + timedelta(seconds=entry['case']['launch_offset_s'])
                item = (scanner.get_sat(entry['object']), entry['object'], entry['case']['radius_km'])
                with self.subTest(norad=entry['object']['norad_id'], rust=rust):
                    self.assertTrue(scanner.first_threat_batched(
                        BatchScreen([item], use_rust=rust), generate_trajectory(28.573, -80.649, alt, inc),
                        alt, scanner.ts.from_datetime(launch), strict=True))
            screen = BatchScreen([(scanner.get_sat(decayed['object']), decayed['object'], 15)], use_rust=rust)
            with self.subTest('decayed', rust=rust), \
                    self.assertRaisesRegex(WindowVerificationError, '34861.*satellite has decayed'):
                scanner.first_threat_batched(
                    screen, generate_trajectory(28.573, -80.649, 400, 51.6), 400,
                    scanner.ts.from_datetime(datetime.fromisoformat(decayed['launch_utc'])), strict=True)

    def test_vectorized_prefilter_never_misses_a_reference_obstruction(self):
        rng = np.random.default_rng(5)
        vehicle, t_samples = scanner._flight_samples(TRAJECTORY, 420, scanner.ts.from_datetime(LAUNCH))
        for _ in range(200):
            offset = rng.normal(0, 25, 3)
            fixed = vehicle[rng.integers(len(vehicle))] + offset
            positions = np.broadcast_to(fixed, vehicle.shape)
            radius = float(rng.uniform(5, 40))
            exact = has_close_approach(None, positions, vehicle, t_samples.tt, radius, scanner.ts)
            flagged = broad_pass((positions - vehicle)[None], t_samples.tt, np.array([radius]))[0]
            if exact:
                self.assertTrue(flagged)


class ShellFilterTests(unittest.TestCase):
    def span(self, hours=6):
        start = scanner.ts.from_datetime(LAUNCH)
        vehicle, t_samples = scanner._flight_samples(TRAJECTORY, 420, start)
        end = scanner.ts.from_datetime(LAUNCH + timedelta(hours=hours, seconds=6000))
        return vehicle, t_samples, start, end

    def test_skips_only_objects_that_never_reach_the_vehicle_shell(self):
        rng = random.Random(11)
        items = [tle_item(50000, 420, rng), tle_item(50001, 700, rng), tle_item(50002, 300, rng),
                 failing_item(), static_item(0, 0, 900, norad=50003)]
        vehicle, t_samples, start, end = self.span()
        for rust in ENGINES:
            with self.subTest(rust=rust), patch.object(batch_screen, 'HAS_RUST_CORE', rust):
                keep, stats = shell_filter(items, vehicle, t_samples.tt, start, end, scanner.ts)
                self.assertEqual(keep, [0, 3, 4])  # near-shell, failing and static objects stay
                self.assertEqual(stats['shell_objects_skipped'], 2)

    def test_filtered_screen_decides_like_the_reference(self):
        for seed in range(4):
            rng = random.Random(100 + seed)
            items = [tle_item(60000 + i, rng.choice([rng.uniform(410, 430), rng.uniform(300, 600)]), rng)
                     for i in range(30)]
            items.insert(rng.randrange(len(items)), on_path_waypoint(LAUNCH))
            vehicle, t_samples, start, end = self.span()
            for rust in ENGINES:
                with patch.object(batch_screen, 'HAS_RUST_CORE', rust):
                    keep, _ = shell_filter(items, vehicle, t_samples.tt, start, end, scanner.ts)
                for hours in (0, 2, 5):
                    launch = LAUNCH + timedelta(hours=hours)
                    with self.subTest(seed=seed, hours=hours, rust=rust):
                        self.assertEqual(batched(items, launch, True, keep, use_rust=rust),
                                         reference(items, launch, True))


@unittest.skipUnless(batch_screen.HAS_RUST_CORE, 'opas_core (Rust) extension not built')
class RustCoreTests(unittest.TestCase):
    def test_rust_sgp4_agrees_with_vallado(self):
        import opas_core
        rng = random.Random(21)
        items = [tle_item(70000 + i, rng.uniform(300, 1500), rng) for i in range(30)]
        _, t_samples = scanner._flight_samples(TRAJECTORY, 420, scanner.ts.from_datetime(LAUNCH))
        jd, fraction = _sgp4_time(t_samples)
        _, vallado, _ = SatrecArray([sat.model for sat, _, _ in items]).sgp4(jd, fraction)
        for (sat, doc, _), expected in zip(items, vallado):
            rust = opas_core.propagate_teme(doc['tle_line1'], doc['tle_line2'], sat.model.jdsatepoch,
                                            sat.model.jdsatepochF, np.asarray(jd, float),
                                            np.asarray(fraction, float)).reshape(-1, 3)
            self.assertLess(np.abs(rust - expected).max(), batch_screen.RUST_PREFILTER_MARGIN_KM / 100)

    def test_decayed_objects_are_failures_not_clear(self):
        import opas_core
        sat, doc, _ = failing_item()
        _, t_samples = scanner._flight_samples(TRAJECTORY, 420, scanner.ts.from_datetime(LAUNCH))
        jd, fraction = _sgp4_time(t_samples)
        flags = batch_screen.rust_propagators([(sat, doc, 10.0)]).screen(
            np.array([0], dtype=np.int64), np.asarray(jd, float), np.asarray(fraction, float),
            np.ascontiguousarray(teme_to_itrs_matrices(t_samples)), np.zeros((len(jd), 3)),
            np.zeros(len(jd) - 1), np.array([10.0]), 0.001)
        self.assertEqual(int(flags[0]), opas_core.FAILED)


if __name__ == '__main__':
    unittest.main()
