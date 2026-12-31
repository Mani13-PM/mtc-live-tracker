# Contributing

Open an issue before starting a large change.

## How it works

1. MTC's buses send their GPS position, about every 3 minutes.
2. Reclaim turns those positions into arrival times.
3. Our client asks Reclaim for them, at most 30 times a minute.
4. The finder picks the next buses, and works out where each one is going.
5. Home Assistant or the Telegram bot shows them.

| Where | What it does |
|---|---|
| `reclaim.py`, `limiter.py` | Ask Reclaim for data, within the request limit |
| `finder.py`, `board.py`, `speed.py`, `bus_type.py` | Choose the buses to show, and work out their destination, speed and type |
| `coordinator.py`, `sensor.py`, `binary_sensor.py`, `device_tracker.py`, `config_flow.py` | The Home Assistant integration |
| `mtc_bot/` | The Telegram bot |
| `dashboards/`, `blueprints/` | The ready-made card and alert |

The Python files in the first three rows are in `custom_components/mtc_live_tracker/`. Those in the first two rows must not import Home Assistant, because the bot uses them without it.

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
- Update the guides in the same pull request. Tests check their links, example automations, commands and entity attributes.
- Tests never call the real Reclaim API, except those in `tests/live`, which GitHub runs once a day. One of them uses the newest Home Assistant.
- One installation never sends Reclaim more than 30 requests a minute. Reclaim is a free service that its team pays for.
