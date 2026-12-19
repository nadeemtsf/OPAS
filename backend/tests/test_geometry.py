"""Reference values for the geodesy, risk-scoring and trajectory helpers."""
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orbital import generate_trajectory, tle_epoch_age_days
from proximity import (WGS84_A, compute_pc, dist_3d_km, estimate_sigma_m, geodetic_to_ecef,
                       proximity_severity, screening_radius_km, threat_level_from_pc)

WGS84_B = 6356.752314245  # polar radius, km
CAPE = (28.573, -80.649)


class GeodesyTests(unittest.TestCase):
    def assertVecAlmostEqual(self, actual, expected, places=6):
        for a, e in zip(actual, expected, strict=True):
            self.assertAlmostEqual(a, e, places=places)

    def test_wgs84_reference_points(self):
        self.assertVecAlmostEqual(geodetic_to_ecef(0, 0, 0), (WGS84_A, 0, 0))
        self.assertVecAlmostEqual(geodetic_to_ecef(0, 90, 0), (0, WGS84_A, 0))
        self.assertVecAlmostEqual(geodetic_to_ecef(90, 0, 0), (0, 0, WGS84_B))

    def test_altitude_is_radial_at_the_equator(self):
        self.assertAlmostEqual(geodetic_to_ecef(0, 0, 400)[0], WGS84_A + 400)

    def test_distance_symmetry_and_antipodes(self):
        a, b = (28.5, -80.6, 400), (30.0, -75.0, 550)
        self.assertAlmostEqual(dist_3d_km(*a, *a), 0)
        self.assertAlmostEqual(dist_3d_km(*a, *b), dist_3d_km(*b, *a))
        self.assertAlmostEqual(dist_3d_km(0, 0, 0, 0, 180, 0), 2 * WGS84_A)


class RiskScoringTests(unittest.TestCase):
    def test_screening_radius_grows_with_tle_age_and_is_capped(self):
        self.assertEqual(screening_radius_km(50, None), 50)
        self.assertAlmostEqual(screening_radius_km(50, 4), 52)  # +0.5 km per day
        self.assertEqual(screening_radius_km(50, 1000), 55)     # margin capped at 5 km

    def test_sigma_grows_with_tle_age(self):
        self.assertEqual(estimate_sigma_m(None), 1000)
        self.assertLess(estimate_sigma_m(1), estimate_sigma_m(5))

    def test_pc_head_on_matches_closed_form_and_decreases_with_distance(self):
        self.assertAlmostEqual(compute_pc(0, sigma_m=1000, hbr_m=10), 100 / 2e6)
        pcs = [compute_pc(d, 1000) for d in (0, 500, 1000, 5000)]
        self.assertEqual(pcs, sorted(pcs, reverse=True))
        self.assertEqual(compute_pc(100, 0), 0)

    def test_threshold_bands(self):
        for pc, level in ((1e-4, 'RED'), (5e-5, 'YELLOW'), (1e-6, 'WATCH'), (1e-9, 'GREEN')):
            self.assertEqual(threat_level_from_pc(pc), level)
        for km, severity in ((4.9, 'CRITICAL'), (5, 'HIGH'), (25, 'MODERATE'), (100, 'LOW')):
            self.assertEqual(proximity_severity(km), severity)


class TrajectoryTests(unittest.TestCase):
    def test_starts_on_the_pad_and_climbs_to_target(self):
        traj = generate_trajectory(*CAPE, 400, 51.6, steps=120)
        self.assertEqual(len(traj), 121)
        self.assertAlmostEqual(traj[0]['lat'], CAPE[0], places=3)
        self.assertAlmostEqual(traj[0]['lon'], CAPE[1], places=3)
        self.assertEqual(traj[0]['alt'], 0)
        self.assertAlmostEqual(traj[-1]['alt'], 400)

    def test_ground_track_is_bounded_by_inclination(self):
        for inc in (28.6, 51.6, 90.0, 98.2):
            with self.subTest(inc=inc):
                bound = inc if inc <= 90 else 180 - inc
                traj = generate_trajectory(34.632, -120.611, 700, inc)
                self.assertTrue(all(abs(w['lat']) <= bound + 1e-3 for w in traj))
                self.assertTrue(all(-180 <= w['lon'] < 180 for w in traj))

    def test_tle_epoch_age(self):
        line1 = '1 25544U 98067A   26350.50000000  .00016717  00000-0  10270-3 0  9005'
        epoch = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=349.5)
        expected = (datetime.now(timezone.utc) - epoch).total_seconds() / 86400
        self.assertTrue(math.isclose(tle_epoch_age_days(line1), expected, abs_tol=1e-3))
        self.assertIsNone(tle_epoch_age_days('not a tle'))


if __name__ == '__main__':
    unittest.main()
