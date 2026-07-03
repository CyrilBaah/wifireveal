# Phase 0 Research: WiFi Password Retrieval CLI

All Technical Context fields were fully specified by the user-supplied technical
plan; no `NEEDS CLARIFICATION` markers remain. This document records the
decision/rationale/alternatives for each notable choice, so the reasoning survives
independently of the plan input.

## CLI framework: typer

- **Decision**: Use `typer` for argument parsing, `--help` generation, and type
  validation of the CLI surface (`ssid` positional arg, `--list`, `--qr`, `--json`,
  `--no-clear`, `--no-clipboard`).
- **Rationale**: Built on Click, gives typed function-signature-driven parsing with
  minimal boilerplate, and is one of the four dependencies pre-approved in the
  constitution's Technology & Dependency Constraints section.
- **Alternatives considered**: `argparse` (stdlib, zero dependency cost, but
  materially more boilerplate for typed args/subcommand-like flags and no built-in
  rich `--help` formatting); `click` directly (typer is a thin, typed layer over
  exactly this — no reason to drop to the lower-level API).

## Terminal UX: rich

- **Decision**: Use `rich` for styled confirmation/error panels, the `--list`
  table, and status spinners during subprocess calls.
- **Rationale**: Single dependency replaces what would otherwise be several
  (color output, table formatting, spinner) — directly satisfies the constitution's
  "meaningfully reduces code" bar for taking a dependency.
- **Alternatives considered**: Plain `print`/ANSI codes (stdlib-only, but pushes
  formatting logic into the CLI layer and degrades `--list`/error readability);
  `colorama` (narrower — color only, doesn't cover tables/spinners so wouldn't
  actually reduce the dependency count).

## Clipboard: pyperclip + delayed clear

- **Decision**: Use `pyperclip` to write the password to the clipboard; implement
  the 30s auto-clear (FR-004) as a background thread started right after the copy,
  which re-checks the clipboard still holds the password it wrote before clearing
  it (so it doesn't wipe something the user copied in the meantime), skipped
  entirely when `--no-clear` is passed.
- **Rationale**: `pyperclip` is cross-platform (macOS/Windows via native
  mechanisms, Linux via `xclip`/`xsel`/`wl-clipboard`) and is a pre-approved
  dependency. A background thread lets the CLI process exit normally for
  `--no-clear`/`--no-clipboard` while still supporting the default clear-after-30s
  behavior without a separate long-running daemon.
- **Alternatives considered**: A detached subprocess that sleeps then clears
  (works even if the parent exits immediately, but adds process-management
  complexity and a second code path to test); OS-native clipboard clearing tools
  (not available uniformly across all three platforms, so still needs a
  `pyperclip` fallback — no complexity reduction).
- **Risk noted for tasks/testing**: the background-thread approach only clears the
  clipboard if the process is still alive 30s later. This is acceptable because the
  CLI's default (non-`--no-clear`) behavior is expected to keep the process running
  for the clear (documented in quickstart.md); this constraint should be covered by
  an explicit CLI-level test and called out in the README.

## QR codes: qrcode, rendered to terminal only

- **Decision**: Use the `qrcode` library's terminal/ASCII renderer to print a QR
  code encoding the standard `WIFI:S:<ssid>;T:<security>;P:<password>;;` string; no
  image file is ever written.
- **Rationale**: Pre-approved dependency; the `WIFI:` URI scheme is already
  recognized by iOS/Android camera apps (per spec Assumptions), so no custom
  encoding work is needed; terminal-only rendering avoids any disk write of
  password-bearing data (Principle III).
- **Alternatives considered**: Writing a PNG to a temp file for display (violates
  the "never written to disk" constraint from the constitution and spec FR-012);
  hand-rolling QR encoding (pure reinvention with no benefit over the
  well-established library).

## OS backends & current-SSID detection

- **Decision**: One module per OS under `backends/`, each wrapping the platform's
  native WiFi/keychain CLI: `security` (macOS Keychain), `netsh wlan` (Windows),
  `nmcli` (Linux, primary). All are invoked via `subprocess`, never a native/ctypes
  binding.
- **Rationale**: These are the standard, already-installed OS utilities for this
  purpose on each platform, keeping the dependency list unchanged (stdlib
  `subprocess` only) — directly satisfies Principle VI ("standard library is the
  default choice") for the highest-risk part of the system.
- **Alternatives considered**: Platform-specific bindings (`pywin32` for Windows,
  `pyobjc`/Keychain APIs for macOS) — more "native," but adds three more
  dependencies (one of which — `pyobjc` — is a heavy binding), each with its own
  install/compat burden, for no behavior the CLI tools don't already provide;
  rejected under Principle VI.
- **Linux fallback**: the user-supplied plan names NetworkManager connection-file
  parsing (`/etc/NetworkManager/system-connections/*`) as a fallback when `nmcli`
  is unavailable or insufficiently privileged. This fallback requires root to read
  the files directly, so its practical value is limited to environments where
  `nmcli` itself is missing (not just under-privileged) — worth keeping as a
  fallback path per the original plan, but it converges on the same permission
  error UX as the primary path when access is denied.
- **Current-SSID detection**: `system_profiler`/`airport` (macOS),
  `netsh wlan show interfaces` (Windows), `nmcli -t -f active,ssid dev wifi`
  (Linux) — each backend exposes this as one method on the shared interface so the
  CLI layer never branches on OS to figure out "what am I connected to."

## Packaging & release

- **Decision**: `pyproject.toml` with the `hatchling` build backend, a
  `[project.scripts]` entry point (`wifireveal = wifireveal.cli:app`), installable
  via `pipx install wifireveal` / `uvx wifireveal`; GitHub Actions matrix
  (`macos-latest`, `windows-latest`, `ubuntu-latest`) running `ruff` + `pytest` on
  every PR; PyPI publish via trusted publishing on tag push.
- **Rationale**: `hatchling` is a modern, low-config PEP 517 backend with no
  runtime footprint; trusted publishing avoids storing a long-lived PyPI token as
  a repo secret, reducing supply-chain risk consistent with Principle VI's
  concerns.
- **Alternatives considered**: `setuptools` (older, more config for the same
  outcome); `poetry` (adds its own lockfile/dependency-resolution tooling beyond
  what a 4-dependency CLI needs — rejected as unnecessary complexity per
  Principle VI).

## Testing strategy

- **Decision**: `pytest` + `unittest.mock`/`pytest-mock` to stub every
  `subprocess.run`/`subprocess.check_output` call inside backend modules, so the
  full success/not-found/permission-denied/malformed-output matrix required by
  Constitution Principle V runs on any contributor's machine regardless of host OS.
  `typer.testing.CliRunner` drives CLI-level smoke tests (argument parsing, exit
  codes, output-mode selection) without exercising real backends.
- **Rationale**: This is the only practical way to keep all three backends
  regression-safe in CI without three real WiFi environments, and is explicitly
  mandated by Constitution Principle V.
- **Alternatives considered**: Real subprocess calls gated behind
  platform-specific `skipif` markers (would leave two of three backends untested
  on any given contributor/CI run — directly conflicts with Principle V's "MUST
  pass on any host OS" requirement).
