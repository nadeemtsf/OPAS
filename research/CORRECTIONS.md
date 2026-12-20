# Corrections to this study

This branch is kept as the historical record of the September 2026 study, and
its result files are unchanged. A later review (17 October and 20 December
2026) found the issues below. The corrected report and the scripts that
reproduce each correction are on `main`:

- Report source: `validation/opas_audit_report.tex`
- Review notes: `validation/REPORT_REVIEW.md`
- Evidence index: `validation/EVIDENCE.md`

Cite the corrected report rather than `Code.tex` or `opas_audit_report.pdf` here.

## What changed

1. **`compare.py` uses a hard-coded 10 km radius.** Table 1 was computed at
   each object's original screening radius, so rerunning `compare.py`
   unchanged does not reproduce it. `validation/recount_baseline.py` on `main`
   regrades the archived distances at the stored radii and reproduces Table 1
   exactly: 24/24 ISS, 46/46 and 16/16 Starlink, 20/20 SSO and 0/360 GEO.
2. **The 0.5 m median applies to 195 pairs, not 38,000.** `FINDINGS.md` and
   `reference.py` compare one- and two-second resolution. Zero classification
   flips holds for all 38,000 pairs; the 0.5 m median distance difference covers
   only the 195 pairs within 100 km at either resolution.
3. **Clear-run durations were one minute too long.** The enumeration added one
   minute to `last offset - first offset`. Of the five ISS runs labelled 15–19
   minutes, only two have endpoints at least 15 minutes apart. The recount is
   `validation/results/report_evidence/historical_run_recount.json` on `main`.

Findings F1–F10 otherwise stand. The follow-up work on `main` repeats the
independent comparison on exact launch grids for ISS, Starlink and SSO.
