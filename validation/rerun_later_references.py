"""Rerun the later full-grid references with time-aware boundary refinement.

Exports the measured source and archived production results from pinned Git
objects to a temporary directory, changes only the minimum-distance calls to
pass the actual flight times, then runs the three references, their unfiltered
and 0.2-second controls, and the original comparison script. Every pair is also
graded with the measured equal-spacing routine on the same propagated positions,
so classification changes caused by the defect are separated from environment
differences. Production searches are not rerun.
"""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

PRESETS = ['iss', 'starlink', 'sso']
LATER = '55918a38c3e37a437be16fee69bec1cdfa5b7eff'
RESEARCH = '8fef312648e542060256b94fef2cbce49be4e161'
ARCHIVE = 'validation/results/performance'

REFERENCE_EDITS = [
    ('from verify_iss_windows import minimum_distances\n',
     'from reference_minima import minimum_distances\n'
     'from verify_iss_windows import minimum_distances as equal_spacing_minimum\n'),
    ('        distances = np.full(len(offsets), np.inf)\n',
     '        distances = np.full(len(offsets), np.inf)\n'
     '        measured = np.full(len(offsets), np.inf)\n'),
    ('            distances[rows] = minimum_distances(positions, vehicle)\n',
     '            distances[rows] = minimum_distances(positions, vehicle, flight)\n'
     '            measured[rows] = equal_spacing_minimum(positions, vehicle)\n'),
    ('        near = np.flatnonzero(distances <= radius+.02)\n',
     '        near = np.flatnonzero(np.minimum(distances, measured) <= radius+.02)\n'),
    ('            distances[row] = minimum_distances(exact[None, :, :], vehicle)[0]\n',
     '            distances[row] = minimum_distances(exact[None, :, :], vehicle, flight)[0]\n'
     '            measured[row] = equal_spacing_minimum(exact[None, :, :], vehicle)[0]\n'),
    ('        return distances, bounds, len(selected), len(near)\n',
     '        refined_differently = np.flatnonzero(np.abs(distances[selected]-measured[selected]) > 1e-6)\n'
     '        pair_changes = [dict(offset_s=float(offsets[r]), norad_id=doc.get("norad_id"),\n'
     '                             screening_radius_km=float(radius), time_aware_km=float(distances[r]),\n'
     '                             equal_spacing_km=float(measured[r]))\n'
     '                        for r in near if (distances[r] < radius) != (measured[r] < radius)]\n'
     '        return distances, bounds, len(selected), len(near), measured, len(refined_differently), pair_changes\n'),
    ('    dense_pairs = direct_pairs = 0\n',
     '    dense_pairs = direct_pairs = differing_pairs = 0\n'
     '    measured_unsafe = np.zeros(len(offsets), dtype=bool); pair_changes = []\n'),
    ('(distances, bounds, n_dense, n_direct))',
     '(distances, bounds, n_dense, n_direct, measured, n_differing, changes))'),
    ('            unsafe |= distances < radius\n',
     '            unsafe |= distances < radius\n'
     '            measured_unsafe |= measured < radius\n'
     '            differing_pairs += n_differing; pair_changes += changes\n'),
    ("        entry['obstructed'] = bool(unsafe[row])\n",
     "        entry['obstructed'] = bool(unsafe[row])\n"
     "        entry['equal_spacing_obstructed'] = bool(measured_unsafe[row])\n"),
    ("    report.update(status='complete', launches=launches,",
     "    report.update(pairs_refined_differently=differing_pairs, pair_classification_changes=pair_changes)\n"
     "    report.update(status='complete', launches=launches,"),
]
RESOLUTION_EDITS = [
    ('minimum_distances(xyz[None,:,:],vehicle)', 'minimum_distances(xyz[None,:,:],vehicle,flight)'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='new result directory')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--git', default='git', help='Git executable')
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    output = args.output.resolve()
    output.mkdir(parents=True)

    with tempfile.TemporaryDirectory(prefix='opas-rerun-') as temporary:
        root = Path(temporary)
        for commit, path in [(LATER, 'backend'), (LATER, 'validation'), (RESEARCH, 'research/data')]:
            data = subprocess.check_output([args.git, 'archive', commit, path], cwd=here.parent)
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                archive.extractall(root, filter='data')
        shutil.copy(here/'reference_minima.py', root/'validation')
        for name, edits in [('reference_presets.py', REFERENCE_EDITS),
                            ('check_preset_resolution.py', RESOLUTION_EDITS)]:
            path = root/'validation'/name
            source = path.read_bytes().decode('utf-8').replace('\r\n', '\n')
            for old, new in edits:
                if source.count(old) != 1:
                    raise ValueError(f'Pinned {name} does not match the expected source: {old!r}')
                source = source.replace(old, new)
            path.write_bytes(source.encode('utf-8'))

        work = root/'results'
        work.mkdir()
        archived = root/ARCHIVE
        for preset in PRESETS:
            for kind in ['baseline', 'optimized']:
                shutil.copy(archived/f'{kind}_{preset}.json', work)
        env = {**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}

        def run(script, *options, check=True):
            print('START', script, *options, flush=True)
            result = subprocess.run([sys.executable, '-B', f'validation/{script}', *map(str, options)],
                                    cwd=root, env=env, stdout=subprocess.DEVNULL if not check else None)
            if check and result.returncode:
                raise RuntimeError(f'{script} exited {result.returncode}')

        research = ['--research-root', root/'research']
        summary = {'status': 'complete', 'source_commit': LATER, 'research_commit': RESEARCH,
                   'python': sys.version.split()[0], 'workers': args.workers, 'presets': {}}
        for package in ['numpy', 'skyfield', 'sgp4']:
            from importlib.metadata import version
            summary[package] = version(package)
        for preset in PRESETS:
            reference = work/f'reference_{preset}.json'
            run('reference_presets.py', *research, '--preset', preset, '--workers', args.workers,
                '--output', reference)
            shutil.copy(reference, output)
            report = json.loads(reference.read_text())
            # Same control selection as run_performance_suite.py.
            offsets = {0, 1800, 3600, 7200, 10800, 14400, 18000, 21600}
            for obstructed in [False, True]:
                nearest = sorted((e for e in report['launches'] if e['obstructed'] == obstructed
                                  and 'clearance_margin_km' in e),
                                 key=lambda e: abs(e['clearance_margin_km']))[:3]
                offsets.update(e['offset_s'] for e in nearest)
            controls = work/f'control_offsets_{preset}.json'
            controls.write_text(json.dumps({'offsets_s': sorted(offsets)}, indent=2)+'\n')
            run('reference_presets.py', *research, '--preset', preset, '--workers', args.workers,
                '--prefilter-stride', 1, '--offsets-file', controls, '--output', work/f'control_{preset}.json')
            run('check_preset_resolution.py', *research, '--reference', reference,
                '--output', work/f'resolution_{preset}.json', check=False)
            for kind in ['control', 'resolution']:
                shutil.copy(work/f'{kind}_{preset}.json', output)

            old = {e['offset_s']: e['obstructed'] for e in
                   json.loads((archived/f'reference_{preset}.json').read_text())['launches']}
            launches = report['launches']
            summary['presets'][preset] = {
                'launches': len(launches), 'clear': report['clear'], 'obstructed': report['obstructed'],
                'dense_pairs': report['dense_pairs'],
                'pairs_refined_differently': report['pairs_refined_differently'],
                'pair_classification_changes': report['pair_classification_changes'],
                'launches_changed_by_time_aware_refinement':
                    [e['offset_s'] for e in launches if e['obstructed'] != e['equal_spacing_obstructed']],
                'launches_changed_from_archived_reference':
                    [e['offset_s'] for e in launches if e['obstructed'] != old[e['offset_s']]],
                'equal_spacing_launches_changed_from_archived_reference':
                    [e['offset_s'] for e in launches if e['equal_spacing_obstructed'] != old[e['offset_s']]]}
        run('compare_presets.py', '--results', work, '--output', output/'comparison.json', check=False)
        comparison = json.loads((output/'comparison.json').read_text())
        summary['production_comparison_successful'] = comparison['successful']
        (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
        print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
