# Reproducible catalogue and analysis operations

## Catalogue publication

`backend/ingest.py` validates record counts, IDs, finite coordinates/altitudes,
orbital-element presence and accepted-record fraction (at least 98% by default).
It creates a separate version collection, verifies stored count and canonical
SHA-256, builds indexes, marks it ready, then atomically updates the active pointer
using compare-and-swap. Failed staging leaves the old pointer intact. A losing
concurrent import stays ready for inspection and is not silently published.
No live Space-Track import was run to test this feature.

Existing HTTP reads use the active snapshot, with a legacy `debris` fallback
until the first version is published. Snapshots are not automatically deleted.
Use a read-only application database role; only ingestion operators should write
snapshots. Persistent workers verify the stored hash before computing.
The legacy targeted-refresh CLI refuses in-place changes after versioning is
active. Publish a validated new import instead; this preserves old job inputs.

`python backend/catalogue_admin.py` lists versions. Publication/rollback requires
`--activate VERSION --expected CURRENT --apply`; without --apply it is read-only.
Rollback reuses a retained ready snapshot; it does not mutate it or reinterpret
old numerical results. Review freshness before rolling back an orbital catalogue.

## Persistent analysis

Set OPAS_JOBS_ENABLED=1 only on a server with a dedicated worker and validated
versioned catalogue. Start `python backend/job_worker.py` with the same environment
and source as the API; it initialises the indexes and 32 bounded job slots.
Use durable acknowledged MongoDB storage with backups. Local tests use a MongoDB
double; CI also defines a MongoDB 7 service for native collection/lease checks.
Native MongoDB checks were not run locally because Docker was unavailable.

The browser enables persistence only when built with VITE_PERSISTENT_JOBS=1.
Otherwise existing SSE behaviour remains. Persistent jobs use POST/GET/DELETE
/analysis/jobs, with a per-job random capability in the Authorization header.
The browser saves the capability and request in sessionStorage; never put it in
URLs or logs. Same-tab reload followed by the same search resumes polling. Tab
closure, cleared storage or a different device do not recover a capability.
Cancellation requires server confirmation before the browser discards recovery
state. Do not expose these optional compute endpoints without upstream admission
controls appropriate to a public service; the queue is global, not per-user auth.

Each job pins catalogue version, exact start/TLE-age epoch, parameters and a hash
of numerical/service sources, dependency versions and the available native binary.
Code-mismatched jobs wait for a compatible worker rather than running new code.
Workers persist per-launch classifications between bounded batches and reuse them
on a reclaimed job. Each completed batch is reusable; in-flight work may repeat.
Leases last 90 seconds and heartbeat every 20 seconds. Tokens fence late workers;
expired work can be reclaimed up to 3 attempts. Cancellation rejects subsequent
progress and completion. A failed heartbeat cannot commit a result without a
current lease. Heartbeat/lease recovery is not exactly-once computation.

Terminal results remain available for 7 days; checkpoints expire after 14 days.
Completed rows occupy their bounded slot until their retention expires. Capacity
is intentionally conservative (32 retained/active jobs), not an unlimited queue.
Review capacity and retention for actual demand before exposing the feature.
Catalogue retention is explicit and must account for retained jobs and rollback.
Source matching also requires aligned Python/numeric library versions; this is
not a portable scientific container or a validated physical model.

## Numerical reference

The time-aware local quadratic minimum helper in validation/reference_minima.py
uses actual sample times. Analytic linear-motion controls verify unequal-grid
boundaries and finite-input handling. The historical irregular-grid bug is fixed
in the helper and in `verify_iss_windows.py`. The later `reference_presets.py` on
`fix/refine-close-approaches` still needs to pass its sample times. Its archived
full-catalogue results were rerun with the corrected routine by
`validation/rerun_later_references.py`: no classification changed. Earlier
uniform-grid historical records and their revision attribution remain unchanged.

## Checks

Run `python validation/run_focused_tests.py --output validation/results/persistence_tests.json`,
`npm test --prefix frontend`, `npm run lint --prefix frontend`, and
`npm run build --prefix frontend`. CI adds native MongoDB checks using an isolated
TEST_MONGO_URI. No deployment, production import or production job submission
is part of these checks.
