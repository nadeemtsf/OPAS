"""Bounded MongoDB job queue with capability access and fenced worker leases.

Run one or more workers with `python job_worker.py`. The HTTP process never
starts expensive work. Capability tokens are returned once and must stay private.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


def utcnow():
    return datetime.now(timezone.utc)


def code_version():
    from pathlib import Path
    root = Path(__file__).parent
    h = hashlib.sha256()
    for name in ('scanner.py', 'batch_screen.py', 'windows.py', 'orbital.py', 'prediction.py',
                 'encounters.py', 'proximity.py', 'requirements.txt', 'analysis.py', 'job_worker.py',
                 'jobs.py', 'db.py', 'catalogues.py'):
        h.update(name.encode()); h.update((root/name).read_bytes())
    import sys, skyfield, numpy
    h.update(f'{sys.version}|{skyfield.__version__}|{numpy.__version__}'.encode())
    # The optional Rust core only rejects objects (decisions are made by the
    # Python reference path), but record whether and which version ran.
    try:
        from importlib.metadata import version
        h.update(f"opas_core={version('opas-core')}".encode())
    except Exception:
        h.update(b'opas_core=none')
    for source in sorted((root/'opas_core').glob('src/*.rs')) + [root/'opas_core'/'Cargo.toml']:
        if source.is_file(): h.update(source.read_bytes())
    return h.hexdigest()


class Jobs:
    def __init__(self, db, capacity=32):
        self.db, self.rows = db, db.analysis_jobs
        self.capacity = capacity

    def initialise(self):
        self.rows.create_index('job_id', unique=True, sparse=True)
        self.rows.create_index('access_hash', unique=True, sparse=True)
        self.db.analysis_checks.create_index([('job_id', 1), ('launch', 1)], unique=True)
        for i in range(self.capacity):
            self.rows.update_one({'_id': i}, {'$setOnInsert': {'status': 'free'}}, upsert=True)

    def create(self, parameters, snapshot, epoch, code, token=None):
        token = token or secrets.token_urlsafe(32)
        if len(token) < 40 or len(token) > 128:
            raise ValueError('A strong access token is required')
        digest = hashlib.sha256(token.encode()).hexdigest()
        prior = self.rows.find_one({'access_hash': digest})
        if prior:
            if prior['parameters'] != parameters:
                raise ValueError('Access token already belongs to another request')
            return prior['job_id'], token
        now = utcnow()
        job = dict(job_id=uuid4().hex, access_hash=digest, parameters=parameters,
                   snapshot=snapshot, epoch=epoch, code=code, status='queued',
                   created_at=now, progress={}, attempts=0)
        try:
            row = self.rows.find_one_and_replace({'$or': [{'status': 'free'},
                 {'status': {'$in': ['complete', 'failed', 'cancelled']}, 'expires_at': {'$lt': now}}]},
                 job, return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            prior = self.rows.find_one({'access_hash': digest})
            if prior is None or prior['parameters'] != parameters:
                raise ValueError('Concurrent submission conflict; retry with the same access token')
            return prior['job_id'], token
        if row is None:
            raise OverflowError('Analysis capacity is full; retry later')
        return row['job_id'], token

    def get(self, job_id, token):
        return self.rows.find_one({'job_id': job_id,
             'access_hash': hashlib.sha256(token.encode()).hexdigest()}, {'_id': 0, 'access_hash': 0, 'lease': 0})

    def cancel(self, job_id, token):
        row = self.get(job_id, token)
        if row is None:
            return False
        self.rows.update_one({'job_id': job_id, 'status': {'$in': ['queued', 'running']}},
            {'$set': {'status': 'cancelled', 'expires_at': utcnow()+timedelta(days=7)}})
        return True

    def claim(self, code):
        now = utcnow()
        return self.rows.find_one_and_update({'code': code, 'attempts': {'$lt': 3}, '$or': [
            {'status': 'queued'}, {'status': 'running', 'lease_until': {'$lt': now}}]},
            {'$set': {'status': 'running', 'lease': uuid4().hex,
                      'lease_until': now+timedelta(seconds=90)}, '$inc': {'attempts': 1}},
            sort=[('created_at', 1)], return_document=ReturnDocument.AFTER)

    def update(self, job, values):
        result = self.rows.update_one({'job_id': job['job_id'], 'status': 'running',
            'lease': job['lease'], 'lease_until': {'$gt': utcnow()}}, {'$set': {
                **values, 'lease_until': utcnow()+timedelta(seconds=90)}})
        if result.matched_count != 1:
            raise RuntimeError('Job cancelled or worker lease lost')

    def reap(self):
        self.rows.update_many({'status': 'running', 'attempts': {'$gte': 3},
            'lease_until': {'$lt': utcnow()}}, {'$set': {'status': 'failed',
             'error': 'Worker retry limit reached', 'expires_at': utcnow()+timedelta(days=7)}})
        # Expire checkpoints independently; do not delete retained snapshots.
        self.db.analysis_checks.create_index('expires_at', expireAfterSeconds=0)
