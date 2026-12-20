"""Failure and recovery invariants against an isolated MongoDB double."""
import os
from uuid import uuid4
from pymongo import MongoClient
import sys
from pathlib import Path
from datetime import timedelta
import unittest
from unittest.mock import patch
import mongomock
os.environ['MONGO_URI'] = 'mongodb://localhost:1/?serverSelectionTimeoutMS=1'

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'validation'))
from catalogues import Catalogues, ActiveCatalogue
from jobs import Jobs, utcnow
from reference_minima import minimum_distances
import numpy as np


def document(n=1):
    return dict(norad_id=n, name='Control', tle_line1='line 1', tle_line2='line 2',
                altitude_km=420, location={'type': 'Point', 'coordinates': [0, 0]})


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.client = MongoClient(os.environ['TEST_MONGO_URI']) if os.getenv('TEST_MONGO_URI') else mongomock.MongoClient()
        self.db = self.client['opas_test_'+uuid4().hex]
        self.store = Catalogues(self.db)

    def tearDown(self):
        self.client.drop_database(self.db.name); self.client.close()

    def stage(self, docs=None):
        docs = docs or [document()]
        return self.store.stage(docs, len(docs), 0, 'test')

    def test_publish_and_rollback_preserve_old_snapshots(self):
        first, second = self.stage(), self.stage([document(2)])
        self.store.activate(first, None)
        self.store.activate(second, first)
        self.assertEqual(ActiveCatalogue(self.db).find_one({})['norad_id'], 2)
        self.assertEqual(self.store.collection(first).find_one({})['norad_id'], 1)
        self.store.activate(first, second)
        self.assertEqual(self.store.current(), first)

    def test_failed_quality_and_duplicate_ids_cannot_replace_active(self):
        version = self.stage(); self.store.activate(version, None)
        for docs, received, rejected in [([], 0, 0), ([document()], 100, 99),
                                         ([document(), document()], 2, 0)]:
            with self.assertRaises(ValueError): self.store.stage(docs, received, rejected, 'test')
        self.assertEqual(self.store.current(), version)

    def test_staging_write_failure_leaves_active_and_manifest_diagnostic(self):
        version = self.stage(); self.store.activate(version, None)
        with patch('catalogues.digest', side_effect=['expected', 'mismatch']):
            with self.assertRaises(ValueError): self.stage([document(3)])
        self.assertEqual(self.store.current(), version)
        self.assertEqual(self.db.catalogue_versions.count_documents({'status': 'failed'}), 1)

    def test_concurrent_publish_requires_compare_and_swap(self):
        first, second, third = self.stage(), self.stage([document(2)]), self.stage([document(3)])
        self.store.activate(first, None); self.store.activate(second, first)
        with self.assertRaises(ValueError): self.store.activate(third, first)
        self.assertEqual(self.store.current(), second)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.client = MongoClient(os.environ['TEST_MONGO_URI']) if os.getenv('TEST_MONGO_URI') else mongomock.MongoClient()
        self.db = self.client['opas_test_'+uuid4().hex]
        self.jobs = Jobs(self.db, capacity=2); self.jobs.initialise()

    def tearDown(self):
        self.client.drop_database(self.db.name); self.client.close()

    def create(self, token=None):
        return self.jobs.create({'search_hours': 1}, 'snapshot', utcnow().isoformat(), 'code', token)

    def test_capability_is_required_and_idempotent_retry_does_not_duplicate(self):
        job, token = self.create()
        self.assertIsNone(self.jobs.get(job, 'wrong'))
        self.assertEqual(self.create(token)[0], job)
        self.assertNotIn('access_hash', self.jobs.get(job, token))
        with self.assertRaises(ValueError):
            self.jobs.create({'search_hours': 2}, 'snapshot', 'epoch', 'code', token)

    def test_queue_is_bounded_and_code_mismatch_does_not_execute(self):
        self.create(); self.create()
        with self.assertRaises(OverflowError): self.create()
        self.assertIsNone(self.jobs.claim('other-code'))

    def test_reclaim_fences_stale_worker_and_preserves_checkpoint(self):
        job_id, token = self.create(); first = self.jobs.claim('code')
        self.db.analysis_checks.insert_one({'job_id': job_id, 'launch': 't', 'obstructed': False})
        self.jobs.rows.update_one({'job_id': job_id}, {'$set': {'lease_until': utcnow()-timedelta(seconds=1)}})
        second = self.jobs.claim('code')
        with self.assertRaises(RuntimeError): self.jobs.update(first, {'status': 'complete'})
        self.assertEqual(self.db.analysis_checks.count_documents({'job_id': job_id}), 1)
        self.jobs.update(second, {'status': 'complete', 'result': {'windows': []}})
        self.assertEqual(self.jobs.get(job_id, token)['status'], 'complete')

    def test_cancel_prevents_late_completion_and_retry_limit_is_terminal(self):
        job_id, token = self.create(); first = self.jobs.claim('code')
        self.jobs.cancel(job_id, token)
        with self.assertRaises(RuntimeError): self.jobs.update(first, {'status': 'complete'})
        other, _ = self.create()
        self.jobs.rows.update_one({'job_id': other}, {'$set': {'status': 'running', 'attempts': 3,
            'lease_until': utcnow()-timedelta(seconds=1)}})
        self.jobs.reap()
        self.assertEqual(self.jobs.rows.find_one({'job_id': other})['status'], 'failed')


class ReferenceTests(unittest.TestCase):
    def test_unequal_and_uniform_grids_recover_exact_linear_motion_minimum(self):
        for t in [np.array([0., .03, 1.03]), np.array([0., 1., 2.]), np.array([0., .8, 2.5])]:
            for closest in [t[1], t[1]-.01, t[1]+.01]:
                pos = np.column_stack((10*(t-closest), np.full(3, 10.01), np.zeros(3)))
                self.assertAlmostEqual(minimum_distances(pos[None], np.zeros((3, 3)), t)[0], 10.01, places=9)

    def test_invalid_times_and_nonfinite_positions_are_rejected(self):
        pos = np.zeros((1, 3, 3)); vehicle = np.zeros((3, 3))
        with self.assertRaises(ValueError): minimum_distances(pos, vehicle, [0, 0, 1])
        pos[0, 0, 0] = np.nan
        with self.assertRaises(ValueError): minimum_distances(pos, vehicle)


class CheckpointTests(unittest.TestCase):
    def test_resumed_scanner_reuses_exact_launch_checks(self):
        from scanner import scan_windows
        from orbital import generate_trajectory
        from datetime import datetime, timezone
        start = datetime(2026, 10, 22, tzinfo=timezone.utc)
        trajectory = generate_trajectory(28.573, -80.649, 420, 51.6)
        candidates = [{'altitude_km': 420, 'location': {'coordinates': [0, 90]}}]
        cache = {}
        def save(points): cache.update(points)
        args = (candidates, trajectory, 28.573, -80.649, 420, start, start+timedelta(hours=1), 10)
        first = scan_windows(*args, workers=1, verification_step_seconds=5, checkpoints=cache, save_checks=save, age_epoch=start)
        self.assertGreater(len(cache), 100)
        with patch('scanner.count_threats_fast', side_effect=AssertionError('Must reuse persisted checks')):
            second = scan_windows(*args, workers=1, verification_step_seconds=5, checkpoints=cache, age_epoch=start)
        self.assertEqual(first, second)


class PersistentApiTests(unittest.TestCase):
    def test_submission_poll_and_cancel_are_capability_protected(self):
        import api
        from fastapi.testclient import TestClient
        db = mongomock.MongoClient().opas_db
        store = Jobs(db); store.initialise()
        version = Catalogues(db).stage([document()], 1, 0, 'test')
        Catalogues(db).activate(version, None)
        token = 'a'*64
        params = dict(target_lat=28.573, target_lon=-80.649, target_alt=420, inclination=51.6, search_hours=1)
        with patch.object(api, 'job_store', return_value=store), TestClient(api.app) as client:
            self.assertEqual(client.post('/analysis/jobs', json=params).status_code, 401)
            headers = {'Authorization': 'Bearer '+token}
            response = client.post('/analysis/jobs', json=params, headers=headers)
            self.assertEqual(response.status_code, 202)
            job_id = response.json()['job_id']
            self.assertEqual(client.post('/analysis/jobs', json=params, headers=headers).json()['job_id'], job_id)
            path = '/analysis/jobs/'+job_id
            self.assertEqual(client.get(path, headers={'Authorization':'Bearer '+'b'*64}).status_code, 404)
            self.assertEqual(client.get(path, headers=headers).json()['snapshot'], version)
            self.assertEqual(client.delete(path, headers=headers).status_code, 204)
            self.assertEqual(client.get(path, headers=headers).json()['status'], 'cancelled')
            self.assertEqual(client.post('/analysis/jobs', json={**params,'target_lat':100}, headers=headers).status_code, 422)
