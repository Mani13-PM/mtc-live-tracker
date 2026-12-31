# Contributing

Open an issue before starting a large change.

## Checks

You need Python 3.14 on Linux, macOS or WSL. Home Assistant does not run directly on Windows.

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy custom_components mtc_bot tests
pytest
```

GitHub runs the same checks on every pull request, and all of them must pass.

## Rules

- One change per pull request. Each is squashed into a single commit on `main`, so it can be reverted on its own.
- If a merged change breaks something, revert it first, then fix it in a new pull request.
- Every change comes with tests.
- Tests never call the real Reclaim API, except those in `tests/live`, which GitHub runs once a day. One of them uses the newest Home Assistant.
- One installation never sends Reclaim more than 30 requests a minute. Reclaim is a free service that its team pays for.
