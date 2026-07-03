# Implementation Plan: WiFi Password Retrieval CLI

**Branch**: `001-wifi-password-cli` | **Date**: 2026-07-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-wifi-password-cli/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

`wifireveal` is a cross-platform CLI that reads a WiFi network's password out of
the operating system's own credential store (macOS Keychain, Windows WLAN profile
store, Linux NetworkManager/`nmcli`) and hands it to the user via clipboard, stdout,
a QR code, or JSON — never persisting the secret anywhere. The technical approach:
a thin `typer`-based CLI layer that only parses arguments, formats output (via
`rich`), and manages the clipboard (`pyperclip`) and QR rendering (`qrcode`); all
OS-specific credential extraction lives behind a single backend `Protocol`
implemented independently per platform under `wifireveal/backends/`, selected at
runtime via `platform.system()` and fully unit-testable through mocked subprocess
calls.

## Technical Context

**Language/Version**: Python 3.10+

**Primary Dependencies**: `typer` (CLI parsing/help), `rich` (styled output, tables,
status spinners), `pyperclip` (clipboard read/write), `qrcode` (terminal QR
rendering); `hatchling` as the PEP 517 build backend

**Storage**: N/A — the tool only reads OS-native credential stores at request time;
it never persists any data of its own (no config file, no cache, no database)

**Testing**: `pytest` with `unittest.mock`/`pytest-mock` to stub every
`subprocess` call in backend modules; `typer.testing.CliRunner` for CLI-level smoke
tests; `ruff` for lint/format checks

**Target Platform**: Cross-platform desktop CLI — macOS, Windows, and Linux, each
via its own isolated backend module

**Project Type**: Single-project CLI tool (Option 1 structure: `src/` + `tests/`)

**Performance Goals**: Password retrieval completes in well under the 5s budget
from SC-001; `--list` returns in well under the 2s budget from SC-005 for up to 50
saved networks — both are dominated by a single local subprocess call, not a
architectural bottleneck

**Constraints**: Zero network/internet calls at runtime (Principle III); zero
plaintext-password writes to disk, log, or shell history under any code path
(Principle III); clipboard contents containing the password cleared within 30-35s
by default (SC-007); every backend fully unit-testable via mocked subprocess calls
without the real OS credential store (Principle V)

**Scale/Scope**: Single local user, single machine, per invocation — bounded by
however many WiFi profiles the host OS has saved (tested up to 50 per SC-005); no
multi-user or concurrent-session considerations

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|---|---|---|
| I. Cross-Platform Correctness First | Backends live in separate, non-importing modules (`backends/macos.py`, `backends/windows.py`, `backends/linux.py`) behind one shared `Protocol`; CLI dispatches by `platform.system()` and only ever loads the one backend needed, so a bug in the Windows backend can't be reached or crash anything on macOS/Linux | PASS |
| II. Fail-Soft, Never Fail-Loud | Shared exception hierarchy (`WifiRevealError` and subclasses) raised by backends is caught exactly once at the CLI layer and mapped to a `rich`-formatted stderr message + documented exit code; no bare `except: pass` or unhandled propagation | PASS |
| III. Security-Conscious by Default | No file/log I/O for password data anywhere in the design; clipboard is the default sink with a 30s auto-clear (`--no-clear` to disable); `--no-clipboard` opts into stdout-only; zero HTTP/socket dependencies in the dependency list | PASS |
| IV. Thin Orchestration, Isolated Logic | `cli.py` only parses args, calls one backend method, formats with `rich`/`qrcode`, and touches the clipboard; all `security`/`netsh`/`nmcli` subprocess calls and their parsing live inside `backends/*.py` behind the shared interface | PASS |
| V. Test-Backed Backends | Every backend's subprocess calls are mocked in `tests/unit/backends/`; each backend test module covers success, not-found, permission-denied, and malformed-output per the constitution's minimum bar | PASS |
| VI. Simple, Typed, Minimal Dependencies | All four runtime dependencies (`typer`, `rich`, `pyperclip`, `qrcode`) are exactly the pre-approved set named in the constitution's Technology & Dependency Constraints section; full type hints checked via `ruff`/static typing in CI | PASS |
| VII. Open Source From Day One | MIT license, public repo, semver releases, and CONTRIBUTING guide are packaging/process deliverables tracked as setup tasks, not a design gate — no architectural conflict | PASS |

No violations identified; **Complexity Tracking is empty** (see below).

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/
└── wifireveal/
    ├── __init__.py
    ├── cli.py                 # typer app: args, output formatting, clipboard, QR — thin orchestration only
    ├── models.py               # NetworkProfile, LookupResult/exception types (data-model.md)
    ├── clipboard.py            # pyperclip wrapper + delayed-clear timer
    ├── qr.py                   # WIFI: string encoding + terminal QR rendering
    └── backends/
        ├── __init__.py         # Protocol definition + platform.system() dispatch
        ├── macos.py             # `security` subprocess calls
        ├── windows.py           # `netsh wlan` subprocess calls
        └── linux.py             # `nmcli` subprocess calls

tests/
├── unit/
│   ├── backends/
│   │   ├── test_macos.py       # mocked subprocess: success/not-found/permission-denied/malformed
│   │   ├── test_windows.py
│   │   └── test_linux.py
│   ├── test_clipboard.py
│   └── test_qr.py
└── cli/
    └── test_cli.py              # typer.testing.CliRunner smoke tests per FR

pyproject.toml                   # hatchling build backend, [project.scripts] wifireveal = wifireveal.cli:app
```

**Structure Decision**: Single-project CLI layout (Option 1). All OS-specific
extraction logic is isolated under `src/wifireveal/backends/`, one module per
platform, behind the shared `Protocol` defined in `backends/__init__.py` — this is
the concrete mechanism satisfying Constitution Principles I and IV. `cli.py` is the
only module that imports `typer`/`rich`/`pyperclip`/`qrcode` together and wires them
to exactly one backend selected at startup.

**Post-Phase 1 Constitution Re-check**: The `data-model.md` exception hierarchy and
`contracts/cli-interface.md` exit-code table make the Fail-Soft (II) and Thin
Orchestration (IV) gates concrete without introducing anything outside the
approved dependency set or crossing backend/CLI responsibility lines. No new
violations introduced during design — all seven gates remain **PASS**.

## Complexity Tracking

*No violations — table intentionally left empty.*
