"""Time-aware local quadratic interpolation; not a physical error bound."""
import numpy as np


def minimum_distances(positions, vehicle, times=None):
    positions, vehicle = np.asarray(positions), np.asarray(vehicle)
    if positions.ndim != 3 or positions.shape[1:] != vehicle.shape or vehicle.shape[1] != 3:
        raise ValueError('Expected object x time x xyz and time x xyz arrays')
    if not np.isfinite(positions).all() or not np.isfinite(vehicle).all() or len(vehicle) < 1:
        raise ValueError('Finite nonempty trajectories required')
    t = np.arange(len(vehicle), dtype=float) if times is None else np.asarray(times, dtype=float)
    if t.shape != (len(vehicle),) or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
        raise ValueError('Times must be finite and strictly increasing')
    delta = positions - vehicle[None, :, :]
    d2 = np.einsum('kij,kij->ki', delta, delta)
    rows = np.arange(len(d2))
    cols = d2.argmin(axis=1)
    minimum = d2[rows, cols].copy()
    interior = (cols > 0) & (cols < len(t)-1)
    r, c = rows[interior], cols[interior]
    left, right = t[c]-t[c-1], t[c+1]-t[c]
    a, b, z = d2[r, c-1], d2[r, c], d2[r, c+1]
    slope_left, slope_right = (b-a)/left, (z-b)/right
    quadratic = (slope_right-slope_left)/(left+right)
    linear = slope_left+quadratic*left
    convex = quadratic > 1e-12
    vertex = np.zeros(len(r))
    vertex[convex] = -linear[convex]/(2*quadratic[convex])
    valid = convex & (vertex >= -left) & (vertex <= right)
    values = b+linear*vertex+quadratic*vertex**2
    minimum[r[valid]] = np.minimum(minimum[r[valid]], np.maximum(values[valid], 0))
    return np.sqrt(minimum)
