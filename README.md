# OPAS: Orbital Proximity Alert System

[![Verification](https://github.com/nadeemtsf/OPAS/actions/workflows/verify.yml/badge.svg)](https://github.com/nadeemtsf/OPAS/actions/workflows/verify.yml)
![Python](https://img.shields.io/badge/python-FastAPI%20%C2%B7%20Skyfield-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-React%2019%20%C2%B7%20Three.js-3178C6?logo=typescript&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-PyO3%20%C2%B7%20rayon-000000?logo=rust&logoColor=white)

**OPAS screens a planned launch against every tracked object in Earth orbit, flags close approaches along the first orbit, and searches ahead for verified launch windows.** You can then replay the flight on a 3D globe while the debris moves around the vehicle.

**[Live demo →](https://opas.onrender.com/)**
<sub>The backend runs on a free tier that sleeps when idle; the first request can take up to a minute.</sub>

<!-- Screenshot: save a capture of the live app as docs/screenshot.png and uncomment.
![OPAS replaying a Cape Canaveral launch as it passes a debris object](docs/screenshot.png)
-->

## Highlights

- **Real catalogue data.** Ingests the [Space-Track](https://www.space-track.org) GP catalogue, validates every record and publishes it as an immutable, checksummed catalogue version behind an atomic pointer, with rollback.
- **41× faster window search, identical results.** Profiling-led optimization cut the full 6-hour ISS search from 38.5 min to 56 s on the same machine: batched SGP4, a radial shell filter, and an optional Rust core (PyO3 + rayon). Every launch decision matches the audited run ([details](#performance)).
- **Time-aware screening.** Each candidate object is propagated with SGP4 to the moment the vehicle reaches each point on its path; close approaches are refined between waypoints rather than only at samples.
- **Verified launch windows.** Candidate windows are discovered at 10-second launch spacing, re-checked at 5-second spacing, and audited for clear endpoints, duration, horizon bounds and coverage before they are returned. Progress streams live to the browser.
- **Live orbital motion and mission replay.** The browser propagates the whole catalogue in a Web Worker, so debris actually orbits. After a check, the first orbit replays with the vehicle, the debris at the same instants, and a pulse at every close approach.
- **Independent accuracy audit.** A research study of the window search, with frozen fixtures and reproducible validation scripts ([below](#research-audit)).
- **Engineered for failure.** Incomplete data produces an incomplete search, never a false "safe"; a missing database yields a clear HTTP 503 and UI message instead of a crash; every request carries an `X-Request-ID` for tracing.

## Architecture

```mermaid
flowchart LR
    ST[(Space-Track<br/>GP catalogue)] -->|weekly GitHub Action| ING[ingest.py<br/>validate + SGP4]
    ING -->|versioned snapshot,<br/>atomic pointer| DB[(MongoDB<br/>catalogue versions)]
    DB --> API[FastAPI<br/>/alert · /safe-windows/stream<br/>/debris · /debris/elements]
    API -->|JSON / SSE| UI[React + Three.js globe]
    API -->|TLEs| WK[Web Worker<br/>satellite.js SGP4]
    WK -->|positions| UI
```

| Layer     | Tech                                                                        |
| --------- | --------------------------------------------------------------------------- |
| Frontend  | React 19, TypeScript, Vite, Tailwind CSS, react-globe.gl / Three.js, satellite.js |
| Backend   | FastAPI, Skyfield (SGP4), NumPy, PyMongo, multiprocessing                   |
| Native    | Rust (PyO3, rayon, `sgp4` crate), optional                                  |
| Data      | MongoDB (versioned catalogue snapshots, 2dsphere index)                     |
| Ops       | GitHub Actions (verification + scheduled refresh), Render                   |

## How it works

1. **Trajectory.** From the launch site, target altitude and inclination, OPAS builds a 600-step ground track for one circular orbit, including Earth's rotation, with a linear climb to orbit over the first ~600 seconds. Each waypoint has a time after launch.
2. **Candidates.** MongoDB returns only objects in the relevant altitude band of the active catalogue version.
3. **Screening.** Candidates are propagated to the waypoint times in vectorized Skyfield calls and compared in Earth-fixed coordinates; close approaches are refined between waypoints.
4. **Scoring.** Approaches inside the screening radius are reported with miss distance, severity band, an estimated collision probability, and the time and place of closest approach.
5. **Window search.** `/safe-windows` slides the launch time across the requested horizon (up to 14 days), finds clear spans, then verifies them as described in the [API reference](#api-reference).

## Research audit

An independent study auditing the `/safe-windows` endpoint's collision-screening accuracy is available on the [`research-branch`](https://github.com/nadeemtsf/OPAS/tree/research-branch/research). The study's files stay on that branch; the scanner fixes in `main` were derived from its findings.

On the frozen six-hour scenarios, the scanner agreed with a separate dense reference calculation at all 1,380 launch times it checked across ISS, Starlink and SSO orbits, with no observed false-safe samples among the 990 it classified clear. The reference covered every 5-second launch time in each horizon and found no clear 15-minute span. See the [audit report source](validation/opas_audit_report.tex), the [numerical verification report](validation/results/rerun_20261006T115728Z/report.md) for the first ISS run, and [validation instructions](validation/README.md) to reproduce the checks.

For the exact files behind each table in the revised audit report, use the [report evidence index](validation/EVIDENCE.md). It maps historical research, the corrected duration recount, the full ISS search, the later three-orbit references and their [review](validation/REPORT_REVIEW.md) to their records and code versions.

The app now captures exact request inputs and individual checks, batches SGP4 propagation and validates qualifying/near-qualifying spans every 5 seconds. See [runtime checks](validation/RUNTIME_CHECKS.md) and [performance validation](validation/PERFORMANCE.md) for downloads, offline replay, the checklist and the separate preset benchmarks.

Windows describe checked launch times in the post-ascent model. The current search uses an altitude filter of ±100 km and starts checking the flight at approximately 600 seconds. Accuracy between launch samples, ascent coverage and real-world propagation uncertainty require separate validation.

## Performance

The window search repeats one unit of work hundreds of times: screen every candidate object against one launch's flight. Benchmarked on the audit's frozen ISS scenario (11,997 candidates, 6-hour horizon), on one 2-vCPU machine:

| Version | Clear launch check | Full 6-h search |
| --- | ---: | ---: |
| Reference: one object at a time through Skyfield | 6.73 s | 2,312.8 s |
| Batched SGP4 + radial shell filter (NumPy) | 0.21 s | 108.6 s |
| + Rust core (PyO3 + rayon) | **0.082 s** | **56.0 s** |

All three full searches made the **same decision at all 691 launches** and returned the same windows as the audited 2026-10-06 run.

How:
1. **Profile first.** A third of each check was Skyfield rebuilding a TEME→ITRS rotation 11,997 times per instant, although it depends only on time.
2. **Batch.** Propagate whole chunks with `SatrecArray` and rotate once per instant.
3. **Filter.** A radial shell filter (the classic apogee/perigee filter, on propagated radii with every reference allowance added) skips the ~94% of objects that never reach the vehicle's altitude.
4. **Rust.** A fused propagate-rotate-screen kernel runs in parallel without the GIL. Its SGP4 is configured for WGS72 to match Vallado and agrees to within 4×10⁻⁶ km on the whole catalogue.

Each layer only *rejects* objects that cannot obstruct; anything flagged is decided by the unchanged reference code, and parity tests run every case on both engines. See [benchmarks/](benchmarks/README.md) for the profile, raw results and reproduction commands.

## Methodology and limitations

OPAS is an educational and portfolio project, not an operational conjunction-assessment service. The main simplifications:

- **Trajectory model.** Circular orbit, spherical-Earth ground track and a linear altitude ramp. Real ascent profiles, staging and orbit insertion are not modelled; windows describe checked launch times in the post-ascent model.
- **Screening radius.** 10 km in LEO (below 2,000 km) and 50 km above for window searches, plus a margin of 0.5 km per day of TLE age (capped at 5 km).
- **Collision probability.** A single isotropic σ that grows with TLE age (σ = 1 km + 2 km · age<sup>1.5</sup>, age in days) in the 2D short-encounter approximation Pc ≈ HBR² / 2σ² · exp(−d² / 2σ²) with a 10 m combined hard-body radius. Use it to rank threats, not as an absolute probability; real screening uses per-object covariance.
- **Shell filter.** Skips objects whose propagated geocentric radius, sampled every 10 s across the search, stays clear of the vehicle's by the screening radius plus the reference's interval allowance, chord sag, radial drift between samples (under the same acceleration ceiling the encounter refinement assumes) and a 1 km margin. Objects with any SGP4 error are always screened.
- **Display positions.** The globe propagates TLEs in the browser with satellite.js; a unit test cross-checks it against the backend's Skyfield output for the same TLE (within 0.05° and 2 km).

## Getting started

**Prerequisites:** Python 3.10+, Node.js 22.12+, a MongoDB instance (Atlas free tier works) and a free [Space-Track](https://www.space-track.org/auth/createAccount) account.

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # fill in MONGO_URI and Space-Track credentials

python ingest.py                   # validate and publish a catalogue version
python -m uvicorn api:app --reload # http://localhost:8000/docs
```

Optional, for the ~2× faster Rust screening core (needs a [Rust toolchain](https://rustup.rs)):

```bash
pip install ./opas_core            # OPAS_DISABLE_RUST=1 forces the NumPy path
```

### Frontend

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

Set `VITE_API_URL` in `frontend/.env.local` if the API isn't on `http://localhost:8000`.

If a window request fails because an object's orbital prediction is invalid,
refresh that specific object from the backend directory, for example:

```bash
python refresh_catalogue.py --norad-id 69980
```

This uses the Space-Track credentials in `backend/.env`, validates the fetched
TLE at one-minute samples over eight hours, and updates only the existing named
object. It does not delete the catalogue or silently remove failed objects.
The scanner still checks actual launch/flight times; this data validation is not
a collision-safety certificate. See [recovery instructions](validation/RUNTIME_CHECKS.md#recovering-an-invalid-orbital-prediction).

## Configuration

| Variable                               | Where    | Description |
| -------------------------------------- | -------- | ----------- |
| `MONGO_URI`                            | backend  | MongoDB connection string (required) |
| `SPACE_TRACK_USER`, `SPACE_TRACK_PASS` | backend  | Space-Track credentials (ingestion only) |
| `ALLOWED_ORIGINS`                      | backend  | Comma-separated CORS origins (default `http://localhost:5173`) |
| `OPAS_LOG_LEVEL`                       | backend  | `INFO` by default; `DEBUG` also logs every launch classification |
| `VITE_API_URL`                         | frontend | API base URL (default `http://localhost:8000`) |
| `VITE_PERSISTENT_JOBS`                 | frontend | `1` to run window searches as resumable server-side jobs |

For the scheduled refresh, add `MONGO_URI`, `SPACE_TRACK_USER` and `SPACE_TRACK_PASS` as repository secrets. Catalogue versions are retained by design, so prune old ones periodically on a size-limited cluster.

## API reference

Interactive docs are served at `/docs`. Every response carries an `X-Request-ID` header, and if MongoDB is unreachable, endpoints that need it return HTTP 503 with a `detail` message.

GET `/health`
- Liveness probe; does not touch the database.

GET `/debris`
- Returns `{ count, debris }`: the active catalogue's display positions, with TLE lines omitted.

GET `/debris/elements`
- Returns `{ count, elements }` with `[norad_id, tle_line1, tle_line2]` rows for client-side propagation. Large responses are gzip-compressed.

GET `/alert`
Query parameters:
- `target_lat`, `target_lon` (float, required)
- `target_alt` (float, km, required)
- `inclination` (float, degrees, optional)
- `launch_time` (ISO 8601 string, optional; defaults to now)

Response fields:
- `status`: `safe` or `danger`
- `candidates_checked`
- `threats`: list of threat objects (see [Data model](#data-model))
- `trajectory`: optional list of waypoints `{ lat, lng, alt, t }`, where `alt` is `alt_km / EARTH_RADIUS_KM` (globe units) and `t` is seconds after launch
- `launch_time`: resolved ISO timestamp

GET `/safe-windows`
Query parameters:
- `target_lat`, `target_lon`, `target_alt`, `inclination` (required)
- `search_hours` (optional; default `24`, allowed `1..336`)

Returns up to five windows of at least 15 minutes, sorted by actual duration, with `start`, `end`, `duration_minutes`, and `verification`. Candidate windows are checked at 10-second launch spacing; all qualifying spans then receive additional 5-second checks before selection. New obstructions split spans. A final audit requires clear endpoints, correct duration, requested-horizon bounds and complete sampled coverage.

The response includes `diagnostics`: request ID, exact horizon, catalogue fingerprint, screened object count, model scope, screening radii, clear/obstructed launch counts, extra validation results, timings and per-window checks. An empty catalogue or failed prediction produces an incomplete search instead of a clear window.

If an orbital object cannot be loaded, the endpoint returns HTTP 503 with a `detail` message. The frontend displays the incomplete search separately from a successful result with no qualifying windows. Selecting a window sends its exact checked ISO timestamp, including fractional seconds; the launch-time input represents UTC.

GET `/safe-windows/stream`
- Accepts the same query parameters and runs the same search.
- Streams `progress`, followed by either `result` or `error`, as server-sent events, with ten-second heartbeat comments while calculations run.
- Used by the frontend for live phase/count/timing updates. An `error` event is incomplete even if the stream's HTTP headers already returned 200.
- Closing the stream cancels further work between bounded batches; already running prediction work finishes first.

Every API response has an `X-Request-ID` header to match browser messages with server logs. In the UI, start with a one-hour test, open the browser console, and use **Download check details** to retain the model and coverage evidence. Mission inputs are locked while requests run so their results cannot be mistaken for another mission.

## Verification

```bash
pip install -r backend/requirements-dev.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python validation/run_focused_tests.py --output /tmp/opas-focused-tests.json
pip install ./backend/opas_core    # then rerun the line above to test the Rust engine
cd frontend
npm ci
npm test
npm run build
npm run lint
```

The focused tests use frozen fixtures and mock database reads. HTTP tests exercise the production scanner with spawned workers, resilience tests cover a missing database, and parity tests check that the batched screen (NumPy and Rust) decides exactly like the reference. Frontend tests cover exact checked timestamps, UTC input and display in multiple time zones, HTML escaping, trajectory interpolation, and browser SGP4 against Skyfield. The [verification workflow](.github/workflows/verify.yml) runs all of this, plus MongoDB persistence checks, on every push.

## Data model

Collection: `opas_db.debris`

```json
{
  "name": "OBJECT NAME",
  "norad_id": 12345,
  "altitude_km": 412.34,
  "tle_line1": "1 ...",
  "tle_line2": "2 ...",
  "location": { "type": "Point", "coordinates": [lon, lat] }
}
```

Threat object fields (from `/alert`):
- `name`, `norad_id`, `altitude_km`, `altitude_diff_km`, `distance_km`, `location`
- Optional TLE-derived fields: `tle_age_days`, `collision_probability`, `threat_level`, `position_uncertainty_km`
- Trajectory context: `approach_location`, `closest_approach_time`

## Reproducible catalogue and analysis jobs

See [publication, rollback, persistent jobs and validation](docs/REPRODUCIBLE_ANALYSIS.md). Persistent analysis is opt-in; it requires a dedicated worker and a versioned catalogue.

## Project structure

```
backend/
├── api.py                 FastAPI app, endpoints, request tracing, SSE streaming
├── scanner.py             Trajectory screening and window search orchestration
├── batch_screen.py        Batched SGP4 screening and the radial shell filter
├── encounters.py          Interval close-approach refinement between waypoints
├── windows.py             Launch-window discovery and verification audits
├── prediction.py          Vectorized SGP4 positions with explicit failure reporting
├── proximity.py           ECEF geometry, screening radius, Pc and severity
├── orbital.py             Trajectory generation, TLE epoch parsing
├── catalogues.py          Immutable catalogue versions and the active pointer
├── jobs.py, job_worker.py Persistent, resumable analysis jobs
├── ingest.py              Space-Track → validation → versioned publication
├── refresh_catalogue.py   Targeted refresh of named objects
├── opas_core/             Optional Rust screening core (PyO3 + rayon)
└── tests/                 Detector, window, API, persistence and resilience tests
frontend/src/
├── App.tsx                State and orchestration
├── components/            Globe (lazy-loaded), sidebars, mission timeline, banners
├── hooks/                 Catalogue loading, live positions, mission clock, rendering
├── workers/               SGP4 propagation worker
└── utils/                 HTTP client, UTC helpers, window streaming, trajectory math
validation/                Research reproduction scripts, evidence and results
benchmarks/                Launch-check benchmark, profile and recorded results
```

## Rust screening core

`backend/opas_core` is an optional PyO3 extension (built with maturin) used by `batch_screen.py` when installed. It provides two kernels, both parallel with rayon and running without the GIL:

- `radius_bounds`: each object's minimum and maximum geocentric radius over the search span, for the shell filter
- `screen`: a fused propagate → rotate TEME→ITRS → point and interval test per object, for each launch

Propagation uses the [`sgp4`](https://crates.io/crates/sgp4) crate, configured explicitly for the WGS72 geopotential and IAU sidereal time (its default is WGS84) to match the Vallado "improved" mode Skyfield uses. The crate doesn't report Vallado's "decayed" error, so samples within 50 km of the surface are flagged and re-run through Vallado. The kernels only reject objects: everything they flag is decided by the Python reference path. The Rust core replaced an earlier C++/pybind11 extension that the current scanner no longer called.

## Deployment

`render.yaml` defines the backend web service (health check on `/health`) and the static frontend. The backend build compiles the Rust core when a toolchain is available and otherwise uses the NumPy path, with identical results. Set `MONGO_URI` in the Render dashboard.

## Security

See [SECURITY.md](SECURITY.md). Never commit `.env` files; use the provided `.env.example` templates. Space-Track data is subject to the Space-Track user agreement; keep polling within its limits.

## License

See [LICENSE](LICENSE).
