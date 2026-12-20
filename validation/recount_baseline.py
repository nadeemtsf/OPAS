"""Regrade Table 1 from archived distances at the original per-object radii.

Reads pinned Git objects; no propagation, checkout, network or file writes.
Requires NumPy and Git. Does not use research/compare.py's hard-coded 10 km.
"""
import argparse
from datetime import datetime
import io
import json
from pathlib import Path
import subprocess

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git', default='git', help='Git executable')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    revision = '8fef312648e542060256b94fef2cbce49be4e161'

    def read(name):
        return subprocess.check_output(
            [args.git, 'show', f'{revision}:research/results/{name}'], cwd=repo)

    baseline = json.loads(read('baseline_20260921T090905Z.json'))
    t0 = datetime.fromisoformat(baseline['environment']['snapshot_T0_utc'])
    references = {'iss': '20260921T102002Z', 'starlink': '20260922T071313Z',
                  'sso': '20260922T072024Z', 'geo': '20260922T073419Z'}
    expected = {'iss': [(24, 24)], 'starlink': [(46, 46), (16, 16)],
                'sso': [(20, 20)], 'geo': [(360, 0)]}
    results = {}
    for item in baseline['results']:
        preset = item['preset']
        if preset not in references:
            assert not item['windows'], preset
            continue
        prefix = f'reference_{preset}_{references[preset]}'
        metadata = json.loads(read(prefix + '.json'))
        assert metadata['environment']['snapshot_sha256'] == baseline['environment']['snapshot_sha256']
        with np.load(io.BytesIO(read(prefix + '.npz')), allow_pickle=False) as data:
            offsets = data['launch_offset_s']
            radii = data['obj_radius_km']
            # Every potentially obstructed pair is inside the stored distance cap.
            assert np.isfinite(radii).all() and (radii > 0).all()
            assert radii.max() <= metadata['args']['store_km']
            inside = data['pair_dmin_km'] < radii[data['pair_obj_idx']]
            unsafe = np.bincount(data['pair_launch_idx'][inside],
                                 minlength=len(offsets)) > 0
            rows = []
            for window in item['windows']:
                start = max(0., (datetime.fromisoformat(window['start']) - t0).total_seconds())
                end = min(item['horizon_hours'] * 3600.,
                          (datetime.fromisoformat(window['end']) - t0).total_seconds())
                covered = (offsets >= start) & (offsets <= end)
                count, obstructed = int(covered.sum()), int(unsafe[covered].sum())
                rows.append(dict(clipped_duration_minutes=(end-start)/60,
                                 covered_samples=count, unsafe_samples=obstructed,
                                 sampled_false_safe_percent=100*obstructed/count))
        assert [(r['covered_samples'], r['unsafe_samples']) for r in rows] == expected[preset]
        results[preset] = rows
    assert set(results) == set(expected)
    print(json.dumps({'research_commit': revision,
                      'criterion': 'archived original per-object radii',
                      'results': results}, indent=2))


if __name__ == '__main__':
    main()
