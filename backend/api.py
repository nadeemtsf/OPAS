import os
import sys
import time
import logging
import asyncio
import hashlib
import json
import re
from math import pi, sqrt
from threading import Event, Thread
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pymongo.errors import PyMongoError

from db import check_connection, collection, make_skyfield_time, ts
from orbital import EARTH_R, generate_trajectory
from batch_screen import HAS_RUST_CORE
from scanner import full_check, scan_windows, safe_window_proximity_km, WindowVerificationError
from diagnostics import SearchDiagnostics
from evidence import RunEvidence, evidence_root
from sgp4.api import accelerated as SGP4_ACCELERATED

logging.basicConfig(level=getattr(logging, os.getenv('OPAS_LOG_LEVEL', 'INFO').upper(), logging.INFO),
                    format="%(asctime)s | %(levelname)s | %(message)s")
# OPAS debug output should not enable database topology/heartbeat traffic.
logging.getLogger('pymongo').setLevel(logging.WARNING)
log = logging.getLogger("opas")



@asynccontextmanager
async def lifespan(_app):
    # Report database reachability in the background so a slow or missing
    # cluster never delays the server from accepting requests.
    Thread(target=check_connection, name='mongo-startup-check', daemon=True).start()
    yield


app = FastAPI(
    title="OPAS – Orbital Proximity Alert System",
    description="Screens launch trajectories against the tracked-object catalogue and finds verified launch windows.",
    lifespan=lifespan,
)


@app.exception_handler(PyMongoError)
async def database_unavailable(request: Request, error: PyMongoError):
    log.error('request=%s | database unavailable: %s',
              getattr(request.state, 'request_id', '-'), error)
    return JSONResponse(
        status_code=503,
        content={'detail': 'The debris catalogue database is unavailable. Please try again later.'},
    )

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
# The catalogue responses are several MB of JSON. Starlette never compresses
# text/event-stream, so the window-search progress stream is unaffected.
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)

log.info("CORS origins: %s", ALLOWED_ORIGINS)
log.info("Rust screening core (opas_core): %s | SGP4: %s",
         "ACTIVE" if HAS_RUST_CORE else "not installed, using NumPy",
         "C++" if SGP4_ACCELERATED else "Python")
log.info("Python %s | CPUs: %d | Window workers: %d", sys.version.split()[0],
         os.cpu_count() or 4, min(os.cpu_count() or 4, 4))
log.info('Safe-window checks: post-ascent interval detector, 10s discovery refinement, '
         '5s final validation and endpoint/coverage/duration/horizon audits. '
         'OPAS_LOG_LEVEL=DEBUG logs each launch classification.')


@app.middleware('http')
async def request_logging(request: Request, call_next):
    request.state.request_id = uuid4().hex[:12]
    started = time.perf_counter()
    log.info('request=%s | %s %s started', request.state.request_id,
             request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception:
        log.exception('request=%s | request failed', request.state.request_id)
        raise
    response.headers['X-Request-ID'] = request.state.request_id
    log.info('request=%s | HTTP %d %s in %.3fs', request.state.request_id,
             response.status_code,
             'stream opened (completion follows in progress log)' if
             request.url.path.endswith('/stream') else 'completed', time.perf_counter()-started)
    return response


@app.get("/health")
def health():
    """Liveness probe for the platform; deliberately does not touch MongoDB."""
    return {"status": "ok"}


@app.get("/debris")
def get_debris():
    docs = list(collection.find({}, {"_id": 0, "tle_line1": 0, "tle_line2": 0}))
    log.info('debris | loaded %d objects for display', len(docs))
    return {"count": len(docs), "debris": docs}


@app.get("/debris/elements")
def get_debris_elements():
    """Two-line elements for client-side propagation, as [norad_id, line1, line2] rows."""
    docs = collection.find({}, {"_id": 0, "norad_id": 1, "tle_line1": 1, "tle_line2": 1})
    elements = [[d["norad_id"], d["tle_line1"], d["tle_line2"]]
                for d in docs if d.get("tle_line1") and d.get("tle_line2")]
    log.info('debris | served elements for %d objects', len(elements))
    return {"count": len(elements), "elements": elements}


@app.get("/alert")
def alert(
    request: Request,
    target_lat: float = Query(..., ge=-90, le=90, allow_inf_nan=False),
    target_lon: float = Query(..., ge=-180, le=180, allow_inf_nan=False),
    target_alt: float = Query(..., gt=0, allow_inf_nan=False),
    launch_time: str = Query(None),
    inclination: float = Query(None, ge=0, le=180, allow_inf_nan=False),
):
    log.info('request=%s | alert lat=%.3f lon=%.3f alt=%.3f inclination=%s launch=%s',
             request.state.request_id, target_lat, target_lon, target_alt, inclination, launch_time)
    trajectory = None
    if inclination is not None:
        trajectory = generate_trajectory(target_lat, target_lon, target_alt, inclination)

    if launch_time:
        try:
            t = make_skyfield_time(launch_time)
            launch_dt = datetime.fromisoformat(launch_time.replace("Z", "+00:00"))
        except (ValueError, OverflowError) as error:
            raise HTTPException(422, 'Launch time must be a valid ISO timestamp.') from error
        if launch_dt.tzinfo is None:
            launch_dt = launch_dt.replace(tzinfo=timezone.utc)
    else:
        t = ts.now()
        launch_dt = datetime.now(timezone.utc)

    if trajectory:
        candidates = list(collection.find(
            {"altitude_km": {"$gte": 0, "$lte": target_alt + 200}},
            {"_id": 0},
        ))
    else:
        candidates = list(collection.find(
            {"altitude_km": {"$gte": target_alt - 200, "$lte": target_alt + 200}},
            {"_id": 0},
        ))

    threats = full_check(candidates, trajectory, target_lat, target_lon, target_alt, t, launch_dt)
    log.info('request=%s | alert candidates=%d threats=%d waypoints=%d status=%s',
             request.state.request_id, len(candidates), len(threats),
             len(trajectory or []), 'danger' if threats else 'safe')

    result = {
        "status": "danger" if threats else "safe",
        "target_coordinates": {"lat": target_lat, "lon": target_lon, "alt_km": target_alt},
        "candidates_checked": len(candidates),
        "threats": threats,
    }
    if trajectory:
        # Waypoints are evenly spaced in time over one orbital period; `t` is
        # seconds after launch, matching the times the scanner propagates to.
        steps = max(len(trajectory) - 1, 1)
        period_s = 2 * pi * sqrt((EARTH_R + target_alt) ** 3 / 398600.4418)
        result["trajectory"] = [
            {"lat": w["lat"], "lng": w["lon"], "alt": w["alt"] / EARTH_R,
             "t": round(period_s * i / steps, 2)}
            for i, w in enumerate(trajectory)
        ]
    result["launch_time"] = launch_time or launch_dt.isoformat()
    return result


def _run_window_search(target_lat, target_lon, target_alt, inclination, search_hours, trace):
    trace.update({'phase': 'loading_catalogue', 'parameters': {
        'target_lat': target_lat, 'target_lon': target_lon, 'target_alt': target_alt,
        'inclination': inclination, 'search_hours': search_hours}})
    trajectory = generate_trajectory(target_lat, target_lon, target_alt, inclination)
    t0 = time.perf_counter()
    try:
        candidates = list(collection.find(
            {"altitude_km": {"$gte": target_alt - 100, "$lte": target_alt + 100}},
            {"_id": 0},
        ))
        if not candidates and collection.find_one({}, {'_id': 1}) is None:
            raise WindowVerificationError('The orbital catalogue is empty. Load data before searching.')
    except WindowVerificationError:
        raise
    except Exception as error:
        raise WindowVerificationError('The orbital catalogue could not be read. Check the database connection.') from error
    now = datetime.now(timezone.utc)
    end = now + timedelta(hours=search_hours)
    period = 2*pi*sqrt((EARTH_R+target_alt)**3/398600.4418)
    step = period/(len(trajectory)-1)
    diagnostics = {'request_id': trace.data['request_id'], 'search_start_utc': now.isoformat(),
                   'search_end_utc': end.isoformat(), 'candidates_checked': len(candidates),
                   'catalogue_sha256': hashlib.sha256(json.dumps(candidates, sort_keys=True, default=str).encode()).hexdigest(),
                   'catalogue_query_seconds': round(time.perf_counter()-t0, 3),
                   'altitude_filter_km': [target_alt-100, target_alt+100],
                   'trajectory_waypoints': len(trajectory),
                   'flight_start_seconds': round(min(len(trajectory)-1, max(1, round(600/step)))*step, 6),
                   'flight_end_seconds': round(period, 6),
                   'scope': 'Sampled launches in the nominal post-ascent model. '
                            'Intervening launch times, ascent and physical uncertainty are not certified.'}
    trace.update({'phase': 'preparing_orbital_data', **diagnostics})
    capture = None
    if os.getenv('OPAS_CAPTURE_RUNS', '1') != '0':
        capture = RunEvidence(trace.data['request_id'], {
            'catalogue': candidates, 'trajectory': trajectory,
            'parameters': dict(target_lat=target_lat, target_lon=target_lon,
                               target_alt=target_alt, inclination=inclination,
                               search_hours=search_hours),
            'search_start_utc': now.isoformat(), 'search_end_utc': end.isoformat(),
            'proximity_km': safe_window_proximity_km(target_alt),
            'launch_step_seconds': 10, 'verification_step_seconds': 5,
            'catalogue_sha256': diagnostics['catalogue_sha256']})
    def prepared(items):
        if capture:
            capture.prepared(items)
            diagnostics['evidence'] = capture.links()
            trace.update({'evidence': capture.links()})
    try:
        if capture:
            trace.update({'evidence': capture.links()})
        windows = scan_windows(
            candidates, trajectory, target_lat, target_lon, target_alt,
            now, end, safe_window_proximity_km(target_alt), verification_step_seconds=5,
            progress=trace.update, diagnostics=diagnostics,
            record_check=capture.record if capture else None,
            on_prepared=prepared if capture else None,
        )
        if capture:
            diagnostics['evidence'] = capture.links()
        trace.update({'phase': 'complete', **diagnostics, 'status': 'complete'})
        result = {
            "search_hours": search_hours,
            "candidates_checked": len(candidates),
            "windows": windows,
            "diagnostics": dict(trace.data),
        }
        if capture:
            capture.finish(result)
        return result
    except Exception as error:
        if capture:
            capture.finish({'status': 'incomplete', 'detail': str(error),
                            'diagnostics': {**trace.data, 'status': 'incomplete'},
                            'evidence': capture.links()})
        raise


@app.get('/safe-windows/evidence/{request_id}/{part}')
def download_window_evidence(request_id: str, part: str):
    names = {'inputs': 'inputs.json.gz', 'checks': 'launches.jsonl',
             'result': 'result.json', 'manifest': 'manifest.json'}
    if not re.fullmatch(r'[a-f0-9]{12}', request_id) or part not in names:
        raise HTTPException(404, 'Evidence not found.')
    path = evidence_root()/request_id/names[part]
    if not path.is_file():
        raise HTTPException(404, 'Evidence not found.')
    media_type = 'application/gzip' if part == 'inputs' else (
                 'application/x-ndjson' if part == 'checks' else 'application/json')
    return FileResponse(path, filename=f'opas-{request_id}-{names[part]}', media_type=media_type)


@app.get('/safe-windows')
def safe_windows(
    request: Request,
    target_lat: float = Query(..., ge=-90, le=90, allow_inf_nan=False),
    target_lon: float = Query(..., ge=-180, le=180, allow_inf_nan=False),
    target_alt: float = Query(..., gt=0, allow_inf_nan=False),
    inclination: float = Query(..., ge=0, le=180, allow_inf_nan=False),
    search_hours: int = Query(24, ge=1, le=336),
):
    trace = SearchDiagnostics(request.state.request_id)
    try:
        return _run_window_search(target_lat, target_lon, target_alt, inclination, search_hours, trace)
    except WindowVerificationError as error:
        log.warning('request=%s | window verification incomplete: %s', request.state.request_id, error)
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.get('/safe-windows/stream')
async def safe_windows_stream(
    request: Request,
    target_lat: float = Query(..., ge=-90, le=90, allow_inf_nan=False),
    target_lon: float = Query(..., ge=-180, le=180, allow_inf_nan=False),
    target_alt: float = Query(..., gt=0, allow_inf_nan=False),
    inclination: float = Query(..., ge=0, le=180, allow_inf_nan=False),
    search_hours: int = Query(24, ge=1, le=336),
):
    async def events():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()
        cancelled = Event()

        def publish(event):
            if cancelled.is_set():
                raise WindowVerificationError('The client disconnected; the window search was cancelled.')
            loop.call_soon_threadsafe(queue.put_nowait, event)

        def run():
            trace = SearchDiagnostics(request.state.request_id, publish)
            try:
                result = _run_window_search(target_lat, target_lon, target_alt, inclination, search_hours, trace)
                publish({'event': 'result', 'data': result})
            except Exception as error:
                if cancelled.is_set():
                    log.info('request=%s | disconnected search stopped', request.state.request_id)
                    return
                detail = str(error) if isinstance(error, WindowVerificationError) else 'Window verification failed unexpectedly. Check the request log.'
                log.exception('request=%s | window verification incomplete', request.state.request_id)
                publish({'event': 'error', 'data': {'detail': detail, 'request_id': request.state.request_id,
                                                 'status': 'incomplete'}})

        task = asyncio.create_task(asyncio.to_thread(run))
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10)
                except asyncio.TimeoutError:
                    yield ': still working\n\n'
                    continue
                yield 'event: '+event['event']+'\ndata: '+json.dumps(event['data'], allow_nan=False)+'\n\n'
                if event['event'] in ('result', 'error'):
                    break
        finally:
            cancelled.set()
            if not task.done():
                task.cancel()

    return StreamingResponse(events(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


from pydantic import BaseModel, Field, ConfigDict
from fastapi import Header
from jobs import Jobs, code_version
from catalogues import Catalogues

class AnalysisParameters(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    target_lat: float = Field(ge=-90, le=90)
    target_lon: float = Field(ge=-180, le=180)
    target_alt: float = Field(gt=0, le=100000)
    inclination: float = Field(ge=0, le=180)
    search_hours: int = Field(default=6, ge=1, le=336)


def job_store():
    if os.getenv('OPAS_JOBS_ENABLED') != '1':
        raise HTTPException(503, 'Persistent analysis is not enabled on this server.')
    from db import client
    return Jobs(client['opas_db'])


def access_token(authorization):
    if not authorization or not authorization.startswith('Bearer ') or not 40 <= len(authorization[7:]) <= 128:
        raise HTTPException(401, 'A private analysis access token is required.')
    return authorization[7:]


@app.post('/analysis/jobs', status_code=202)
def create_analysis(parameters: AnalysisParameters, authorization: str = Header(None)):
    token = access_token(authorization)
    store = job_store()
    catalogues = Catalogues(store.db)
    snapshot = catalogues.current()
    if snapshot is None:
        raise HTTPException(409, 'Publish a versioned catalogue before submitting persistent analyses.')
    try:
        job_id, _ = store.create(parameters.model_dump(), snapshot, datetime.now(timezone.utc).isoformat(), code_version(), token)
    except OverflowError as error:
        raise HTTPException(429, str(error)) from error
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return {'job_id': job_id}


@app.get('/analysis/jobs/{job_id}')
def get_analysis(job_id: str, authorization: str = Header(None)):
    row = job_store().get(job_id, access_token(authorization))
    if row is None: raise HTTPException(404, 'Analysis not found.')
    return row


@app.delete('/analysis/jobs/{job_id}', status_code=204)
def cancel_analysis(job_id: str, authorization: str = Header(None)):
    if not job_store().cancel(job_id, access_token(authorization)):
        raise HTTPException(404, 'Analysis not found.')
