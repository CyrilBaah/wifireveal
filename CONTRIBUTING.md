# Contributing to wifireveal

Thanks for considering a contribution. This project handles a genuinely
sensitive piece of data (the user's own WiFi password), so review is a bit
stricter around password handling — see the checklist below.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -e ".[dev]"
```

## Running tests

```bash
pytest              # full suite
pytest tests/unit    # backend + clipboard + qr unit tests (mocked, any OS)
pytest tests/cli      # CLI smoke tests
```

Every backend module (`src/wifireveal/backends/*.py`) must keep its
subprocess calls mocked in tests — none of the unit tests should require a
real OS credential store or a specific host OS to pass.

## Linting

```bash
ruff check .
```

## Project layout

- `src/wifireveal/backends/` — one module per OS (`macos.py`, `windows.py`,
  `linux.py`), each implementing the `WifiBackend` protocol independently.
  Backends must never import one another.
- `src/wifireveal/cli.py` — the only module that does argument parsing,
  output formatting, and clipboard/QR orchestration. It must not contain
  OS-detection branches for credential extraction — that belongs in a
  backend module.
- `src/wifireveal/models.py` — shared data types and the exception
  hierarchy backends raise.


## Submitting a change

1. Fork and branch from `main`.
2. Add or update tests for any behavior change — a backend change without
   test coverage will be rejected in review.
3. Run `ruff check .` and `pytest` locally; both must pass.
4. If your change touches password handling, clipboard behavior, or output
   formatting, call that out explicitly in your PR description (Security-
   Conscious by Default is a non-negotiable review gate).
5. Open a PR describing what changed and why.

### Adding a Windows or Linux backend change

This project is developed primarily on macOS. Windows/Linux backend changes
are implemented against documented command behavior (`netsh wlan`, `nmcli`)
and unit-tested with mocked subprocess calls, but real-machine verification
before merge is strongly encouraged if you have access to the platform in
question — mocked tests can't catch a wording change in real command output.
