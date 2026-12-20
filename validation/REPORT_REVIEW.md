# Report review — 17 October 2026

**Updated 20 December 2026:** the refinement routine in finding 3 has since been
corrected and the later reference rerun, with no classification changes. See [the update](#update--20-december-2026).

Reviewed the supplied report, historical research at `8fef312`, the measured
follow-up versions, and published branch head
`55918a38c3e37a437be16fee69bec1cdfa5b7eff`. The report source now distinguishes
verified historical results, recorded later production performance, and a
provisional later reference. No saved experiment was overwritten, no branch
was checked out, and no full propagation benchmark was rerun or PDF compiled.

## Findings and disposition

1. **Historical Table 1 is correct; its old reproduction script is not.**
   `research/compare.py:126–128` at `8fef312` hard-codes a 10 km threshold.
   Regrading stored distances at `obj_radius_km` reproduces 24/24 ISS,
   46/46 and 16/16 Starlink, 20/20 SSO, and 0/360 clipped GEO. The companion
   `recount_baseline.py` provides that regrade without changing historical files.
2. **The 0.5 m statistic has a narrower denominator.**
   `research/FINDINGS.md:364–367` and `research/reference.py:226–244` describe
   195 pairs within 100 km at either resolution; zero classification flips
   covers all 38,000 pairs. Individual validation distances were not retained.
   The revised report states both the denominator and evidence limitation.
3. **Later full-grid accuracy remains provisional.**
   At `55918a3`, `reference_presets.py:122–127` inserts an exact start before
   the regular flight grid; calls at lines 176 and 182 use
   `verify_iss_windows.py:42–49`, whose parabola assumes equal spacing.
   `check_preset_resolution.py:20–29` repeats that construction and routine.
   A constant-speed synthetic trajectory with true minimum 10.01 km and
   radius 10 km gives incorrect refined minima 9.894413, 9.572097 and
   9.918577 km on the ISS, Starlink and SSO boundary grids. Uniform controls
   return 10.01 km. Saved records omit flight-time minima, so their affected
   classifications cannot be identified from those records alone.
   `check_reference_boundary.py` reproduces the defect from the pinned source.
   A time-aware quadratic fit and a boundary recheck are needed before stronger
   claims. This review documents the issue; it does not patch measured algorithms
   or claim a corrected full-grid experiment. Earlier uniform-grid ISS results
   do not contain this inserted-boundary defect.
4. **Scope and provenance wording corrected.**
   The later 42 launch controls cover altitude-selected catalogues with the
   flight prefilter disabled, not all 32,517 objects. Published commit links
   replace local-only references. The 6.789 s backend test time is the wrapper
   time; the test runner records 5.933 s. Later performance is presented as
   production-to-production agreement, with single-run timing qualifications.

## Checks completed

- Uncompressed snapshot: 32,517 unique objects and matching SHA-256
  `c13469e0cee49549504c9de7e45388c926e32ebe5c3b3ec6ccb81855838b1fa8`.
- Historical NPZ recount: four-fix 5/52 ISS and 4/19 Starlink; all ten recorded
  waypoint misses across nine launches; two ISS runs with endpoints at least
  15 minutes apart. Longest ISS/Starlink/SSO spans: 18.001424, 13.000288,
  4.999743 minutes.
- Earlier follow-up launch arrays: 691 unique checks, 565 clear/126 obstructed;
  all covered by 736 reference records, zero disagreements. Minute-gap recount:
  25/165 plus 27/115 = 52/280 unsafe extra launches.
- Archived pair replay selection/denominators: 451 unsafe and 3,089 nearby clear
  pairs, six scope exclusions. Detector success remains the recorded replay
  result; this review did not rerun all pair propagation.
- Later raw arrays: 1,380 unchanged production classifications (990 clear,
  390 obstructed); each preset has 4,321 reference records. Recorded agreement
  and runtime arithmetic reproduce, subject to the reference limitation above.
- All 141 later manifest source/artifact hashes match their Git objects.
  Earlier measured source hashes match the published commits: 8/8 at `6dc2146`
  and 10/10 at `fbb9993`. Later journals contain 691/418/271 launch records.
- Historical software logs record 38 backend and nine frontend passes; later
  logs record 77 backend and 25 frontend passes. Additionally, 23 later window
  tests passed during this review. This is not a fresh full application suite.
- Four cited primary publications support the background numerical claims.
  Rich's result is described relative to the study's expected positions.

## Lightweight reproduction

From the repository root, with NumPy installed and Git available:

```text
python -B validation/recount_baseline.py
python -B validation/check_reference_boundary.py
```

Both scripts read pinned Git objects and print JSON; neither writes results.
Use `--git PATH_TO_GIT` when Git is not on PATH. Report environments, references
and bibliography keys passed static checks; PDF layout has not been checked.

## Update — 20 December 2026

The sections above record the 17 October review as it was completed.

- **Finding 3, routine corrected.** Commit `775dc01` added
  `reference_minima.py`, which fits the local quadratic to the actual sample
  times, and `verify_iss_windows.py` now passes them.
  `check_reference_boundary.py` also runs this replacement: it returns 10.01 km
  on all three boundary grids where the measured routine does not.
- **Finding 3, resolved by rerun.** `rerun_later_references.py` runs the pinned
  `55918a3` references with only the minimum-distance calls changed, and grades
  each pair with both routines. Refined distances differed for 194 ISS, 179
  Starlink and 141 SSO pairs; zero pair or launch classifications changed. All
  3 x 4,321 launches match the archived references, all 1,380 archived production
  checks agree, and the 42 unfiltered and 18 resolution controls show no changes.
  No clear span reaches 15 minutes. The later accuracy result is no longer
  provisional, within the report's sampled-model scope. Results are in
  `results/boundary_rerun/`.
- **Limits of the rerun.** It ran on Windows with NumPy 2.4.4, Skyfield 1.54 and
  sgp4 2.25, and did not repeat the production searches. The smallest clearance
  margin was 0.58 m (Starlink).
- **Source fixed on merge.** `reference_presets.py` and `check_preset_resolution.py`
  now pass `flight` to the time-aware `minimum_distances`.
- **Current scanner checked.** After merging, the shell-filtered `batch_screen.py`
  scanner (NumPy engine) reproduced all 1,380 archived decisions with no
  disagreement with the corrected reference (`results/main_integration/`).
- **Report build checked.** The source compiles with pdfLaTeX (MiKTeX) to eleven
  pages with no undefined references or overfull boxes. No PDF is included.
- **Checks rerun.** Both lightweight scripts pass. On the `775dc01` application
  source, 78 backend and 30 frontend tests and the frontend lint pass.
