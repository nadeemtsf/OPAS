"""Immutable catalogue versions; one atomic pointer publishes a validated import.

No TTL deletes snapshots: jobs and rollback may still reference them. Retention
is an explicit operator action. MongoDB must use acknowledged durable writes.
"""
import hashlib
import json
import math
from datetime import datetime, timezone
from uuid import uuid4


def digest(documents):
    rows = sorted(({k: v for k, v in d.items() if k != '_id'} for d in documents),
                  key=lambda d: d['norad_id'])
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def validate_documents(documents):
    if not documents:
        raise ValueError('An empty catalogue cannot be published')
    ids = set()
    for d in documents:
        n = d.get('norad_id')
        if not isinstance(n, int) or isinstance(n, bool) or n <= 0 or n in ids:
            raise ValueError('Invalid or duplicate NORAD identifier')
        ids.add(n)
        coords = d.get('location', {}).get('coordinates', [])
        if len(coords) != 2 or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in coords):
            raise ValueError('Invalid coordinates')
        if not -180 <= coords[0] <= 180 or not -90 <= coords[1] <= 90:
            raise ValueError('Coordinates outside geospatial bounds')
        if not isinstance(d.get('altitude_km'), (int, float)) or not math.isfinite(d['altitude_km']):
            raise ValueError('Invalid altitude')
        if not all(isinstance(d.get(k), str) and d[k].strip() for k in ('tle_line1', 'tle_line2')):
            raise ValueError('Missing orbital elements')


class Catalogues:
    def __init__(self, db):
        self.db = db

    def current(self):
        state = self.db.catalogue_state.find_one({'_id': 'active'})
        return state.get('version') if state else None

    def collection(self, version=None):
        version = version or self.current()
        if version is None:
            return self.db['debris']
        manifest = self.db.catalogue_versions.find_one({'_id': version, 'status': 'ready'})
        if manifest is None:
            raise ValueError('Catalogue version is not ready')
        return self.db[manifest['collection']]

    def stage(self, documents, received, rejected, source, min_acceptance=.98):
        validate_documents(documents)
        if received != len(documents) + rejected or rejected < 0 or received <= 0:
            raise ValueError('Import counts do not reconcile')
        if not 0 < min_acceptance <= 1 or len(documents) / received < min_acceptance:
            raise ValueError('Import failed the accepted-record quality threshold')
        version = uuid4().hex
        name = 'catalogue_' + version
        manifest = {'_id': version, 'collection': name, 'status': 'staging',
                    'received': received, 'accepted': len(documents), 'rejected': rejected,
                    'source': source, 'sha256': digest(documents),
                    'created_at': datetime.now(timezone.utc).isoformat()}
        self.db.catalogue_versions.insert_one(manifest)
        try:
            target = self.db[name]
            target.insert_many([{k: v for k, v in d.items() if k != '_id'} for d in documents])
            target.create_index('norad_id', unique=True)
            target.create_index([('location', '2dsphere')])
            target.create_index('altitude_km')
            if target.count_documents({}) != len(documents) or digest(list(target.find({}))) != manifest['sha256']:
                raise ValueError('Stored catalogue failed integrity verification')
            self.db.catalogue_versions.update_one({'_id': version}, {'$set': {'status': 'ready'}})
            return version
        except Exception:
            self.db.catalogue_versions.update_one({'_id': version}, {'$set': {'status': 'failed'}})
            raise

    def activate(self, version, expected):
        # CAS protects against an older import overwriting a newer publication.
        if not isinstance(version, str) or len(version) != 32 or any(c not in '0123456789abcdef' for c in version):
            raise ValueError('Invalid catalogue version')
        self.collection(version)
        if expected is None:
            from pymongo.errors import DuplicateKeyError
            try:
                self.db.catalogue_state.insert_one({'_id': 'active', 'version': version})
                return
            except DuplicateKeyError as error:
                raise ValueError('Active catalogue changed; review before publishing') from error
        result = self.db.catalogue_state.update_one({'_id': 'active', 'version': expected},
                                                   {'$set': {'version': version}})
        if result.matched_count != 1:
            raise ValueError('Active catalogue changed; review before publishing')


class ActiveCatalogue:
    """Resolve the pointer once per query; a running cursor pins that collection."""
    def __init__(self, db):
        self.catalogues = Catalogues(db)

    def find(self, *args, **kwargs):
        return self.catalogues.collection().find(*args, **kwargs)

    def find_one(self, *args, **kwargs):
        return self.catalogues.collection().find_one(*args, **kwargs)

    def estimated_document_count(self):
        return self.catalogues.collection().estimated_document_count()
