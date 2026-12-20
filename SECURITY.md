# Security Policy

## Supported versions

OPAS is a personal project with a single active line of development. Only the
latest commit on `main` receives fixes.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report them privately through GitHub's
[private vulnerability reporting](https://github.com/nadeemtsf/OPAS/security/advisories/new)
form. Include:

- a description of the issue and its impact
- steps to reproduce (requests, payloads, or a minimal script)
- any suggested fix, if you have one

You can expect an acknowledgement within a week. If the report is confirmed,
a fix will be pushed to `main` and you will be credited in the commit message
unless you prefer otherwise.

## Handling secrets

- Never commit `.env` files, Space-Track credentials, or `MONGO_URI` values.
  Use `backend/.env.example` as a template.
- In CI and on Render, provide secrets through the platform's encrypted
  environment variables / GitHub Actions secrets.
- Space-Track data is subject to the
  [Space-Track User Agreement](https://www.space-track.org/documentation#/user_agree);
  keep polling to the documented rate limits.
