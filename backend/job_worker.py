"""Persistent analysis worker; database credentials stay outside the browser."""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from pymongo import MongoClient, UpdateOne
from catalogues import Catalogues, digest
from jobs import Jobs, code_version, utcnow
from analysis import run_analysis


def execute(store, job, runner=run_analysis):
    collection = Catalogues(store.db).collection(job['snapshot'])
    docs = list(collection.find({}, {'_id': 0}))
    manifest = store.db.catalogue_versions.find_one({'_id': job['snapshot']})
    if digest(docs) != manifest['sha256']:
        raise ValueError('Pinned catalogue integrity check failed')
    checks = {r['launch']: r['obstructed'] for r in store.db.analysis_checks.find({'job_id': job['job_id']})}
    def save(points):
        store.update(job, {})
        store.db.analysis_checks.bulk_write([UpdateOne({'job_id': job['job_id'], 'launch': launch},
            {'$setOnInsert': {'obstructed': state, 'expires_at': utcnow()+timedelta(days=14)}}, upsert=True)
            for launch, state in points.items()])
    def progress(event):
        store.update(job, {'progress': event['data']})
    result = runner(job['parameters'], docs, job['epoch'], job['job_id'], progress,
                    checks, save, job['snapshot'], job['code'])
    store.update(job, {'status': 'complete', 'result': result,
                       'expires_at': utcnow()+timedelta(days=7)})


def main():
    # Native numeric dependencies and model source must match the submitting API.
    with MongoClient(os.environ['MONGO_URI'], serverSelectionTimeoutMS=10000) as client:
        store = Jobs(client['opas_db']); store.initialise()
        version = code_version()
        while True:
            store.reap()
            job = store.claim(version)
            if not job:
                time.sleep(3); continue
            # Heartbeat is separate from numerical progress, which may stall for
            # longer than a lease during an expensive propagation batch.
            stop = Event()
            def heartbeat():
                while not stop.wait(20):
                    try: store.update(job, {})
                    except Exception: return
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(heartbeat)
                try:
                    execute(store, job)
                except Exception:
                    try: store.update(job, {'status': 'failed', 'error': 'Analysis failed; inspect worker logs',
                                           'expires_at': utcnow()+timedelta(days=7)})
                    except RuntimeError: pass
                    import logging
                    logging.exception('Analysis %s failed', job['job_id'])
                finally:
                    stop.set()


if __name__ == '__main__':
    main()
