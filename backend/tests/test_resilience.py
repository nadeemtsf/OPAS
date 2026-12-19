"""The API must stay up when MongoDB is missing and report it as HTTP 503."""
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ['MONGO_URI'] = 'mongodb://localhost:1/?serverSelectionTimeoutMS=1'
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from fastapi.testclient import TestClient
from pymongo.errors import ConfigurationError, ServerSelectionTimeoutError
import api


def failing_collection(error):
    def fail(*_args, **_kwargs):
        raise error
    return SimpleNamespace(find=fail, find_one=fail, estimated_document_count=fail)


class ResilienceTests(unittest.TestCase):
    def test_health_does_not_need_the_database(self):
        with patch.object(api, 'collection', failing_collection(ServerSelectionTimeoutError('down'))), \
                TestClient(api.app) as client:
            response = client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')

    def test_unreachable_database_returns_503_with_message(self):
        for error in (ServerSelectionTimeoutError('timed out'),
                      ConfigurationError('The DNS query name does not exist')):
            with self.subTest(error=type(error).__name__), \
                    patch.object(api, 'collection', failing_collection(error)), \
                    TestClient(api.app) as client:
                for path, params in (('/debris', {}),
                                     ('/alert', {'target_lat': 0, 'target_lon': 0, 'target_alt': 400})):
                    response = client.get(path, params=params)
                    self.assertEqual(response.status_code, 503, path)
                    self.assertIn('database is unavailable', response.json()['detail'])

    def test_import_survives_a_cluster_whose_dns_record_is_gone(self):
        """Regression: a deleted Atlas cluster used to crash the server at import time."""
        env = {**os.environ, 'MONGO_URI': 'mongodb+srv://opas.cluster-removed.invalid/'}
        result = subprocess.run([sys.executable, '-c', 'import api; print("ok")'],
                                cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn('ok', result.stdout)


if __name__ == '__main__':
    unittest.main()
