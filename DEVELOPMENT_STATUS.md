# Byzantine Resolve — persistence checkpoint

Baseline: 788 tests passed. This batch adds version-pinned scenario sessions and atomic simulated action/evidence persistence, with a new Alembic revision. 789 tests passed in Linux. Alembic upgrade and schema comparison passed. Ruff is unavailable in this environment; Windows and CI verification remain pending.

Run `python -m alembic upgrade head` against a backed-up local database, then `python -m pytest -q` and `python -m ruff check src tests migrations`.

ScenarioService is an internal service, not an HTTP API. Its progress object includes answer keys and must not be exposed directly. Simulated evidence starts unverified. No real commands or cloud AI are enabled. Remaining: hypothesis identity mapping and evaluation, concurrency checks across existing services, rollback tests, dashboard, additional scenarios, AI privacy and command runner milestones. This is not a finished release.

## Dashboard checkpoint

Launch from the project root after installing dependencies and migrating a backed-up database:

```powershell
python -m pip install -e ".[dev]"
python -m alembic upgrade head
python -m uvicorn byzantine_resolve.dashboard:create_app --factory --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/dashboard. The existing JSON API entrypoint remains separate. The dashboard uses server-rendered Jinja HTML and local CSS, no CDN or JavaScript. It supports simulation creation, diagnostic actions, evidence review, manual associations and hypothesis decisions, resolution and closure, and persistent history. Learning mode reveals explanations only for completed actions. Professional mode hides those explanations. The dashboard uses a process-local form token, host validation and a process-local lock; run one worker on loopback only. Reviewer identity is not authenticated. Do not expose this app to a network or use real sensitive data. Automated grading of conclusions, additional scenarios, cross-process concurrency protection, browser visual verification, Windows verification and Ruff remain outstanding. No live commands or external AI are enabled.

## Five-scenario checkpoint

Added four fictional branching cases: AD account lockout, Windows process memory retention, unauthorized privileged session, and phishing-linked unauthorized file access. All are available through the existing dashboard registry. Four new persistent workflow tests pass; full suite: 794 passed in Linux. Commands remain display-only. Automated grading is deferred until stable hypothesis identity mapping is implemented; no automatic evidence verification or hypothesis confirmation. Windows, Ruff, browser visual testing and prior security limitations remain outstanding.

## Evaluation checkpoint

New sessions persist stable hypothesis identities with migration ce1101653c8e. After resolution or closure, the dashboard displays root-cause correctness, verified observation count, expected evidence links recorded, and unexpected links for predefined hypotheses. No automatic verification, free-text grading or claim of real remediation. Older sessions without identity mappings remain readable but cannot be graded; no speculative backfill. Full Linux suite: 796 passed in 16.04 seconds. Migration upgrade and Alembic check passed. Ruff and Windows verification remain pending. Cloud and live commands remain disabled.

## Offline copilot foundation

Added advisory provider protocol, deterministic offline demo provider and local redaction preview for common credential, email and IPv4-like patterns. No cloud transport, dashboard integration or real model yet. Redaction is incomplete and must not be treated as a guarantee of safety. Full Linux suite: 806 passed in 15.97 seconds using PYTHONPATH=src. Windows and Ruff verification pending.
