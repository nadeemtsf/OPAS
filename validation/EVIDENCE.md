# Report evidence index

**Review update, 17 October 2026, extended 20 December 2026:** read [the report review](REPORT_REVIEW.md)
before reusing the claims below or later performance records. The revised
report corrects the 0.5 m statistic's denominator, supplies
`recount_baseline.py` for the original-radius baseline, and reruns the later
full-grid reference because its inserted boundary violated the minimum
routine's equal-spacing assumption. No classification changed. Historical result files remain unchanged.

Use this index to locate the records behind the revised **OPAS safe-window
scanner audit**, revised 20 December 2026. Report descriptions and table numbers
map to the exact files below; long filenames do not need to be repeated in the
paper. See [the validation guide](README.md) for reproduction commands and
[the handoff](HANDOFF.md) for the final implementation checks.

Local measured commit IDs map to their published GitHub counterparts in
[published history](PUBLISHED_HISTORY.md). Every published stage has a verified
identical Git file tree; the publication changed commit metadata, not the
measured source or result files.

The revised [Overleaf source](opas_audit_report.tex) is included without a newly
compiled PDF. [Runtime checks](RUNTIME_CHECKS.md) describe the later application
diagnostics and 5-second final validation; the historical tables below retain
their measured code versions.

## Code versions and where to look

| Stage | Code version | Evidence location |
| --- | --- | --- |
| Original scanner | `a89f2e726f08dad71498a091b60d06a80267f07f` | Historical research checkout below |
| Corrected four-fix research and archived references | Research checkout `8fef312648e542060256b94fef2cbce49be4e161`; production counterpart `fix/scanner-accuracy` at `50fb28f61a2fef1a1f29ea1d92e2089333fb24cc` | `research/` on `research-branch` |
| Full follow-up ISS numerical search | `19548cdbc9486f1b990fd2ad881544e6482d02d3` | `validation/results/rerun_20261006T115728Z/` |
| Final integration checks and fresh pair replay | `9637985` | `validation/results/handoff_20261006T140107Z/` |
| Duration recount for the revised report | Derived from the archived research distances; no new propagation run | `validation/results/report_evidence/historical_run_recount.json` |

The historical links below pin the research checkout instead of following a
moving branch. Follow-up records and this index belong to
`fix/refine-close-approaches`; they are not evidence for the repository's
default branch. Read the guides and follow-up files from a checkout of this
branch containing them; the historical links identify their own code versions.

## Frozen input

The launch horizon is `2026-09-21T08:52:54.811735+00:00` through
`2026-09-21T14:52:54.811735+00:00`. The collection contains 32,517 objects;
the follow-up ISS filter selects 11,997.

- [Snapshot metadata](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/data/snapshot_meta.json): `research/data/snapshot_meta.json`.
- [Compressed catalogue](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/data/debris_snapshot_20260921T085254Z.jsonl.gz): `research/data/debris_snapshot_20260921T085254Z.jsonl.gz`.
- SHA-256 of the **uncompressed** snapshot: `c13469e0cee49549504c9de7e45388c926e32ebe5c3b3ec6ccb81855838b1fa8`.

## Historical report results

These paths are relative to `research/results/` in the pinned research checkout.
The [historical inventory](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/README.md)
also explains the producing scripts and invalidated runs.

| Report result | Exact evidence files |
| --- | --- |
| Table 1: original returned windows and boundary defect | [baseline_20260921T090905Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/baseline_20260921T090905Z.json) |
| Table 1: original sampled false-safe rates | [compare_iss_20260922T070022Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_iss_20260922T070022Z.json), [compare_starlink_20260922T071627Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_starlink_20260922T071627Z.json), [compare_sso_20260922T072131Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_sso_20260922T072131Z.json), [compare_geo_20260922T073520Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_geo_20260922T073520Z.json) |
| Sampling sweep: 24 inner intervals produce no ISS, Starlink or SSO windows at the tested coarse steps | [sweep_iss_20260928T192528Z.jsonl](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/sweep_iss_20260928T192528Z.jsonl), [sweep_starlink_20260928T190843Z.jsonl](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/sweep_starlink_20260928T190843Z.jsonl), [sweep_sso_20260928T185956Z.jsonl](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/sweep_sso_20260928T185956Z.jsonl) |
| Table 2: corrected four-fix windows, 5/52 ISS and 4/19 Starlink unsafe samples | [compare_fixed_iss_20260928T185703Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_fixed_iss_20260928T185703Z.json), [compare_fixed_starlink_20260928T185705Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/compare_fixed_starlink_20260928T185705Z.json) |
| Four-fix scanner raw output, including the SSO zero-window case | [fixed_iss_20260928T125736Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/fixed_iss_20260928T125736Z.json), [fixed_starlink_20260928T124617Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/fixed_starlink_20260928T124617Z.json), [fixed_sso_20260928T123422Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/fixed_sso_20260928T123422Z.json) |
| Residual waypoint misses: five ISS and five Starlink object-launch pairs | [prove_sampling_gap_iss_20260928T185708Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/prove_sampling_gap_iss_20260928T185708Z.json), [prove_sampling_gap_starlink_20260928T185711Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/prove_sampling_gap_starlink_20260928T185711Z.json) |

The dense reference archives are:

| Preset | Metadata | Stored distances and launch offsets |
| --- | --- | --- |
| ISS | [reference_iss_20260921T102002Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_iss_20260921T102002Z.json) | [reference_iss_20260921T102002Z.npz](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_iss_20260921T102002Z.npz) |
| Starlink | [reference_starlink_20260922T071313Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_starlink_20260922T071313Z.json) | [reference_starlink_20260922T071313Z.npz](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_starlink_20260922T071313Z.npz) |
| SSO | [reference_sso_20260922T072024Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_sso_20260922T072024Z.json) | [reference_sso_20260922T072024Z.npz](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_sso_20260922T072024Z.npz) |
| GEO control | [reference_geo_20260922T073419Z.json](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_geo_20260922T073419Z.json) | [reference_geo_20260922T073419Z.npz](https://github.com/nadeemtsf/OPAS/blob/8fef312648e542060256b94fef2cbce49be4e161/research/results/reference_geo_20260922T073419Z.npz) |

### Table 3: corrected duration recount

Use [historical_run_recount.json](results/report_evidence/historical_run_recount.json)
for the saved endpoint-span recount and its input/method details. It preserves
the already computed recount; publishing this record did not rerun propagation.
The original enumeration added one minute to `last offset - first offset`.
Its five ISS runs labelled 15–19 minutes contain 15–19 samples; only **two**
have endpoints at least 15 minutes apart. The longest endpoint spans are
18.0014 minutes for ISS, 13.0003 for Starlink and 4.9997 for SSO.

The historical inventory and enumeration script retain the older duration
convention. Use this recount for Table 3 rather than copying their five-run
claim. These are sampled clear runs, not continuous clearance certificates.
Research outputs under `_stale_unfrozen_age/` remain invalidated and must not
be used for the report's corrected four-fix results.

## Follow-up ISS search and supplementary checks

The following files are in `validation/results/rerun_20261006T115728Z/`.

| Report result | Exact evidence |
| --- | --- |
| Table 4: 691/691 agreement, 0/565 observed false-safe launch samples, no qualifying window | [summary.json](results/rerun_20261006T115728Z/summary.json); individual production checks in [iss_search.json](results/rerun_20261006T115728Z/iss_search.json), matched independent checks in [iss_reference.json](results/rerun_20261006T115728Z/iss_reference.json) |
| Independent coverage: 361 minute launches and 375 finer launches | [iss_minute_reference.json](results/rerun_20261006T115728Z/iss_minute_reference.json), [iss_fine_reference.json](results/rerun_20261006T115728Z/iss_fine_reference.json); requested extra timestamps in [fine_plan.json](results/rerun_20261006T115728Z/fine_plan.json) |
| Table 5: 52 unsafe intervening launches among 280 checks inside the 33- and 23-minute apparent spans | [launch_sampling.json](results/rerun_20261006T115728Z/launch_sampling.json), together with the minute and merged references above |
| Numerical resolution: six selected ISS pairs checked at approximately 0.2 seconds | [resolution_control.json](results/rerun_20261006T115728Z/resolution_control.json) |
| Measured search/reference runtime, environment, source hashes and recovery provenance | [manifest.json](results/rerun_20261006T115728Z/manifest.json), [search_phase_runtime.json](results/rerun_20261006T115728Z/search_phase_runtime.json), [report.md](results/rerun_20261006T115728Z/report.md) |

The minute-grid spans were generated by the new independent reference; they
are not the historical four-fix scanner's returned windows. The unsafe
fraction inside them is separate from the final scanner's false-safe rate.

## Final integration evidence

These files are in `validation/results/handoff_20261006T140107Z/`.

| Report result | Exact evidence |
| --- | --- |
| Final detector replay: 451 unsafe pairs detected and 3,089 nearby clear controls retained, zero disagreements | [archived_pair_replay.json](results/handoff_20261006T140107Z/archived_pair_replay.json); per-preset counts and six scope exclusions are recorded here |
| Backend: 38 tests passed in 6.789 seconds | [focused_tests.json](results/handoff_20261006T140107Z/focused_tests.json), [focused_tests.log](results/handoff_20261006T140107Z/focused_tests.log) |
| Frontend: nine timestamp tests, successful build and lint | [frontend_tests.xml](results/handoff_20261006T140107Z/frontend_tests.xml), [frontend_build.log](results/handoff_20261006T140107Z/frontend_build.log), [frontend_lint.log](results/handoff_20261006T140107Z/frontend_lint.log) |
| All 11,997 ISS objects construct; encounter, window and vehicle modules unchanged | [snapshot_compatibility.json](results/handoff_20261006T140107Z/snapshot_compatibility.json) |
| Final environment, commands, source and artifact checksums | [manifest.json](results/handoff_20261006T140107Z/manifest.json) |

The full six-hour numerical search preceded these integration changes and was
not repeated or retimed afterward. Pair replay is not a full Starlink or SSO
window search. All numerical agreement concerns sampled launches in the frozen
post-ascent model; it does not certify intervening launch times, ascent or
physical launch safety. The report's literature claims have their own
bibliographic citations and are not established by these result files.

## Later profiling, optimization and full preset validation

Use the [performance results](results/performance/README.md) for matched
before/after timings, coverage counts and limitations, and the
[performance guide](PERFORMANCE.md) for commands. The baseline is `85ff387`;
optimized records identify measured production files by their SHA-256 hashes.

| Report result | Exact evidence in `results/performance/` |
| --- | --- |
| Later preset/runtime table and full five-second coverage | `comparison.json`, `baseline_{iss,starlink,sso}.json`, `optimized_{iss,starlink,sso}.json`, `reference_{iss,starlink,sso}.json` |
| Propagation/frame/broad-screen and worker measurements | `profile_summary.json`, `*_profile.profile.txt`, `*_profile.pstats`, `*_workers_{1,4}.json` |
| Unfiltered full-catalogue controls and 0.2-second selected pairs | `control_{iss,starlink,sso}.json`, `resolution_{iss,starlink,sso}.json` |
| Exact replay inputs and complete launch journals | `captures/`, `capture_integrity.json`; initial journal gaps under `initial_capture_journal_gaps/`; cloud-interrupted capture under `interrupted_capture_rerun/` |
| Fresh archived pair replay and final software checks | `archived_pair_replay.json`, `focused_tests.json`, `native_mode.json`, `frontend_checks.json` and associated logs |
| Preserved partial evidence of the fresh 40-minute Windows run | `live_run/`; missing completed JSON and exact catalogue explicitly recorded |
| Synthetic custom-400-km capture/replay/reference control | `capture_control_request.json`, `capture_control/`, `capture_replay.json`, `capture_reference.json` |
| Final source/environment/artifact checksums | `manifest.json` |

The full-grid preset references establish sampled-model agreement, not a
physical or continuous-time safety certificate. They do not independently
verify the fresh Windows run's 849 clear samples. Its exact inputs were absent.

## Report review and later evidence

| Report result | Exact evidence |
| --- | --- |
| Table 1 regraded at the original per-object radii | [recount_baseline.py](recount_baseline.py); prints the counts from pinned Git objects |
| Table 6: later runtimes and 1,380 unchanged production checks | [comparison.json](https://github.com/nadeemtsf/OPAS/blob/55918a38c3e37a437be16fee69bec1cdfa5b7eff/validation/results/performance/comparison.json) and [manifest.json](https://github.com/nadeemtsf/OPAS/blob/55918a38c3e37a437be16fee69bec1cdfa5b7eff/validation/results/performance/manifest.json) on `fix/refine-close-approaches` |
| Section 4.7: boundary-grid defect and time-aware replacement | [check_reference_boundary.py](check_reference_boundary.py), [reference_minima.py](reference_minima.py) |
| Section 4.7: current application scanner reproduces all 1,380 decisions | [summary.json](results/main_integration/summary.json) and the per-preset searches in `results/main_integration/`, produced by `benchmark_scanner.py --mode search` |
| Section 4.7: corrected references, controls and production agreement | [summary.json](results/boundary_rerun/summary.json), [comparison.json](results/boundary_rerun/comparison.json) and the per-preset files in `results/boundary_rerun/`, produced by [rerun_later_references.py](rerun_later_references.py). Production entries in `comparison.json` are the archived `55918a3` records |

The catalogue-publication and resumable-job changes in `775dc01` have software
checks only, recorded on 22 October 2026: 78 backend tests in
[persistence_tests.json](results/persistence_tests.json) and
[persistence_tests.log](results/persistence_tests.log), 30 frontend tests in
[persistent_frontend_tests.log](results/persistent_frontend_tests.log), and the
[build](results/persistent_frontend_build.log) and
[lint](results/persistent_frontend_lint.log) logs. They are not report results
and add no numerical accuracy evidence.
