"""Inspect retained catalogue manifests or publish/roll back an existing version."""
import argparse
import json
import os
from pymongo import MongoClient
from catalogues import Catalogues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--activate', help='Ready version to activate; can be an older version')
    parser.add_argument('--expected', help='Expected currently active version (CAS)')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    with MongoClient(os.environ['MONGO_URI'], serverSelectionTimeoutMS=10000) as client:
        catalogues = Catalogues(client['opas_db'])
        print(json.dumps({'active': catalogues.current(), 'versions': list(
            client['opas_db'].catalogue_versions.find({}, {'collection': 0}))}, default=str, indent=2))
        if args.activate:
            if not args.expected:
                parser.error('--expected is required for publication or rollback')
            if args.apply:
                catalogues.activate(args.activate, args.expected)
                print('Catalogue pointer updated')
            else:
                print('Dry run: no pointer changed. Use --apply after reviewing the versions.')


if __name__ == '__main__':
    main()
