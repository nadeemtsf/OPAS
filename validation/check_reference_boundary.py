"""Reproduce the later reference's irregular-grid defect without propagation.

Reads the measured function from Git and compares the time-aware replacement in
reference_minima.py. Writes nothing. Requires NumPy and Git.
This synthetic control does not determine whether any archived case changed.
"""
import argparse
import ast
import json
import math
from pathlib import Path
import subprocess

import numpy as np

from reference_minima import minimum_distances as time_aware


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git', default='git', help='Git executable')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    commit = '55918a38c3e37a437be16fee69bec1cdfa5b7eff'
    source = subprocess.check_output(
        [args.git, 'show', f'{commit}:validation/verify_iss_windows.py'],
        cwd=repo, text=True,
    )
    function = next(node for node in ast.parse(source).body
                    if isinstance(node, ast.FunctionDef)
                    and node.name == 'minimum_distances')
    namespace = {'np': np}
    exec(compile(ast.Module(body=[function], type_ignores=[]),
                 '<measured-minimum-distances>', 'exec'), namespace)

    def trajectory(times, closest_time):
        return np.column_stack((10 * (times - closest_time),
                                np.full(3, 10.01), np.zeros(3)))[None, :, :]

    def measured(times, closest_time):
        return float(namespace['minimum_distances'](
            trajectory(times, closest_time), np.zeros((3, 3)))[0])

    results = []
    for altitude in (420, 550, 705):
        period = 2 * math.pi * math.sqrt((6371 + altitude)**3 / 398600.4418)
        step = period / round(period)
        scope_start = round(600 / (period / 600)) * period / 600
        first = (math.floor(scope_start / step) + 1) * step - scope_start
        boundary = np.array([0, first, first + step])
        unequal = measured(boundary, first)
        corrected = float(time_aware(trajectory(boundary, first),
                                     np.zeros((3, 3)), boundary)[0])
        uniform = measured(np.array([0, step, 2 * step]), step)
        assert abs(uniform - 10.01) < 1e-10
        assert unequal < 10 < 10.01
        assert abs(corrected - 10.01) < 1e-9
        results.append(dict(altitude_km=altitude, first_interval_s=first,
                            normal_interval_s=step, true_minimum_km=10.01,
                            radius_km=10, uniform_result_km=uniform,
                            unequal_result_km=unequal, false_obstructed=True,
                            time_aware_result_km=corrected))
    print(json.dumps({'measured_commit': commit, 'cases': results}, indent=2))


if __name__ == '__main__':
    main()
