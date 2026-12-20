"""Data the browser needs for live propagation and the mission timeline."""
import gzip
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ['MONGO_URI'] = 'mongodb://localhost:1/?serverSelectionTimeoutMS=1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import api

ISS = ('1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927',
       '2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537')


def catalogue(documents):
    def find(query=None, projection=None):
        return [dict(d) for d in documents]
    return SimpleNamespace(find=find, find_one=lambda *a, **k: documents[0] if documents else None)


class ElementsTests(unittest.TestCase):
    def test_elements_rows_skip_objects_without_tles(self):
        docs = [{'norad_id': 25544, 'tle_line1': ISS[0], 'tle_line2': ISS[1]},
                {'norad_id': 99999, 'tle_line1': '', 'tle_line2': None}]
        with patch.object(api, 'collection', catalogue(docs)), TestClient(api.app) as client:
            body = client.get('/debris/elements').json()
        self.assertEqual(body, {'count': 1, 'elements': [[25544, ISS[0], ISS[1]]]})

    def test_large_catalogue_responses_are_gzip_compressed(self):
        docs = [{'norad_id': n, 'tle_line1': ISS[0], 'tle_line2': ISS[1]} for n in range(1, 500)]
        with patch.object(api, 'collection', catalogue(docs)), TestClient(api.app) as client:
            response = client.get('/debris/elements', headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(response.headers.get('content-encoding'), 'gzip')
        self.assertEqual(response.json()['count'], 499)  # transparently decoded


class TrajectoryTimingTests(unittest.TestCase):
    def test_waypoints_carry_seconds_after_launch_over_one_period(self):
        with patch.object(api, 'collection', catalogue([])), TestClient(api.app) as client:
            body = client.get('/alert', params={'target_lat': 28.573, 'target_lon': -80.649,
                                                'target_alt': 400, 'inclination': 51.6,
                                                'launch_time': '2026-12-19T15:00:00Z'}).json()
        times = [p['t'] for p in body['trajectory']]
        period = 2 * math.pi * math.sqrt((api.EARTH_R + 400) ** 3 / 398600.4418)
        self.assertEqual(times[0], 0)
        self.assertAlmostEqual(times[-1], period, delta=0.01)
        self.assertTrue(all(b > a for a, b in zip(times, times[1:])))


if __name__ == '__main__':
    unittest.main()
