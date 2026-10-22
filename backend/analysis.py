"""A pinned numerical run shared by persistent workers, independent of HTTP."""
from datetime import datetime, timedelta
from math import pi, sqrt
from orbital import EARTH_R, generate_trajectory
from scanner import scan_windows, safe_window_proximity_km
from diagnostics import SearchDiagnostics


def run_analysis(parameters, documents, epoch, request_id, publish=None,
                 checkpoints=None, save_checks=None, snapshot=None, code=None):
    start = datetime.fromisoformat(epoch)
    end = start+timedelta(hours=parameters['search_hours'])
    alt = parameters['target_alt']
    candidates = [d for d in documents if alt-100 <= d['altitude_km'] <= alt+100]
    trajectory = generate_trajectory(parameters['target_lat'], parameters['target_lon'], alt,
                                     parameters['inclination'])
    period = 2*pi*sqrt((EARTH_R+alt)**3/398600.4418)
    step = period/(len(trajectory)-1)
    trace = SearchDiagnostics(request_id, publish)
    diagnostics = dict(request_id=request_id, search_start_utc=start.isoformat(), search_end_utc=end.isoformat(),
                       candidates_checked=len(candidates), catalogue_version=snapshot, code_sha256=code,
                       trajectory_waypoints=len(trajectory), altitude_filter_km=[alt-100, alt+100],
                       flight_start_seconds=round(min(len(trajectory)-1,max(1,round(600/step)))*step,6),
                       flight_end_seconds=round(period,6),
                       scope='Sampled launches in the nominal post-ascent model; physical safety is not certified.')
    windows = scan_windows(candidates, trajectory, parameters['target_lat'], parameters['target_lon'], alt,
                           start, end, safe_window_proximity_km(alt), verification_step_seconds=5,
                           progress=trace.update, diagnostics=diagnostics, age_epoch=start,
                           checkpoints=checkpoints, save_checks=save_checks)
    trace.update({'phase': 'complete', **diagnostics, 'status': 'complete'})
    return dict(search_hours=parameters['search_hours'], candidates_checked=len(candidates),
                windows=windows, diagnostics=trace.data)
