---

description: "Task list for WiFi Password Retrieval CLI implementation"
---

# Tasks: WiFi Password Retrieval CLI

**Input**: Design documents from `/specs/001-wifi-password-cli/`

**Prerequisites**: plan.md, spec.md, data-model.md, contracts/cli-interface.md, research.md, quickstart.md (all present)

**Tests**: Backend unit tests are included because Constitution Principle V
("Test-Backed Backends") makes them non-negotiable, not optional. Clipboard/QR
unit tests and CLI smoke tests are also included — they are the only practical
way to verify Success Criteria SC-002/SC-003/SC-007 (no traceback ever reaches
the user, password never persisted, clipboard clears on schedule).

**Organization**: Tasks are grouped by user story (from spec.md) to enable
independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete sibling task)
- **[Story]**: Which user story this task belongs to (US1–US5)
- File paths are relative to the repository root

## Path Conventions

Single-project layout per plan.md: `src/wifireveal/` (package) and `tests/`
(unit + CLI smoke tests) at the repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project scaffolding and tooling, no feature logic yet

- [ ] T001 Create project directory structure: `src/wifireveal/`,
      `src/wifireveal/backends/`, `tests/unit/backends/`, `tests/cli/`, each with
      an `__init__.py` where it's a Python package
- [ ] T002 Create `pyproject.toml` at repo root: `hatchling` build backend,
      project metadata, runtime dependencies (`typer`, `rich`, `pyperclip`,
      `qrcode`), dev dependencies (`pytest`, `pytest-mock`, `ruff`),
      `[project.scripts] wifireveal = "wifireveal.cli:app"`, `[tool.ruff]`, and
      `[tool.pytest.ini_options]` config (depends on T001)
- [ ] T003 [P] Create `.github/workflows/ci.yml`: matrix over
      `macos-latest`/`windows-latest`/`ubuntu-latest` running `ruff check .` and
      `pytest` on every push/PR

**Checkpoint**: Repo installs (`pip install -e .`) and CI is wired, before any
feature code exists.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The shared data model, exception hierarchy, backend protocol, and
CLI error-handling skeleton that every user story is built on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T004 Define `SecurityType` enum (`OPEN`, `WPA_PERSONAL`, `WPA_ENTERPRISE`,
      `UNKNOWN`) and `NetworkProfile` dataclass (`ssid`, `password`,
      `security_type`, `profile_id`) per data-model.md in `src/wifireveal/models.py`
- [ ] T005 Define the `WifiRevealError` exception hierarchy
      (`NetworkNotFoundError`, `AmbiguousNetworkError` carrying
      `list[NetworkProfile]`, `PermissionDeniedError`, `UnsupportedPlatformError`,
      `BackendUnavailableError`, `MalformedBackendOutputError`) per data-model.md
      in `src/wifireveal/models.py` (depends on T004)
- [ ] T006 Define the `WifiBackend` `Protocol` (`get_current_ssid`,
      `list_saved_networks`, `find_profiles`) per data-model.md in
      `src/wifireveal/backends/__init__.py` (depends on T005)
- [ ] T007 Implement `get_backend()` dispatch using `platform.system()`, raising
      `UnsupportedPlatformError` for unrecognized platforms, in
      `src/wifireveal/backends/__init__.py` (depends on T006)
- [ ] T008 [P] Implement the macOS backend (`security` subprocess calls for
      `get_current_ssid`/`list_saved_networks`/`find_profiles`, using
      `system_profiler`/`airport` for current-SSID detection) in
      `src/wifireveal/backends/macos.py` (depends on T006)
- [ ] T009 [P] Implement the Windows backend (`netsh wlan` subprocess calls,
      `netsh wlan show interfaces` for current-SSID detection) in
      `src/wifireveal/backends/windows.py` (depends on T006)
- [ ] T010 [P] Implement the Linux backend (`nmcli` subprocess calls as primary
      path, NetworkManager connection-file parsing as fallback, `nmcli -t -f
      active,ssid dev wifi` for current-SSID detection) in
      `src/wifireveal/backends/linux.py` (depends on T006)
- [ ] T011 [P] Unit tests for the macOS backend covering success, SSID not
      found, permission denied, and malformed `security` output, with all
      subprocess calls mocked, in `tests/unit/backends/test_macos.py` (depends
      on T008)
- [ ] T012 [P] Unit tests for the Windows backend covering success, SSID not
      found, permission denied, and malformed `netsh` output, with all
      subprocess calls mocked, in `tests/unit/backends/test_windows.py`
      (depends on T009)
- [ ] T013 [P] Unit tests for the Linux backend covering success, SSID not
      found, permission denied, malformed `nmcli` output, and the
      connection-file fallback path, with all subprocess calls mocked, in
      `tests/unit/backends/test_linux.py` (depends on T010)
- [ ] T014 Create the `typer` app skeleton in `src/wifireveal/cli.py` with a
      centralized handler that catches every `WifiRevealError` subclass exactly
      once and maps it to the exit codes and stderr messages defined in
      contracts/cli-interface.md (depends on T005, T007)

**Checkpoint**: Foundation ready — every user story phase below builds only on
`src/wifireveal/models.py`, `src/wifireveal/backends/`, and the `cli.py` skeleton.

---

## Phase 3: User Story 1 - Get the password for the network I'm on right now (Priority: P1) 🎯 MVP

**Goal**: Running `wifireveal` with no arguments copies the current network's
password to the clipboard, with the auto-clear/print/no-clear modifiers from
FR-003–FR-005.

**Independent Test**: On a machine connected to a saved WiFi network, run
`wifireveal` with no arguments and verify the correct password lands on the
clipboard, a non-secret confirmation is printed, and the clipboard clears after
30s (per quickstart.md § US1).

- [ ] T015 [P] [US1] Implement clipboard copy with a 30s delayed auto-clear
      (background thread; re-checks the clipboard still holds the password it
      wrote before clearing it) in `src/wifireveal/clipboard.py`
- [ ] T016 [P] [US1] Unit tests for the clipboard module: copy succeeds,
      auto-clear fires after 30s, auto-clear skips a clipboard the user has
      since overwritten, `--no-clear` disables the timer, in
      `tests/unit/test_clipboard.py`
- [ ] T017 [US1] Implement the no-argument resolution flow in
      `src/wifireveal/cli.py`: call `get_current_ssid()`; `None` → print "not
      connected" message and exit 7; otherwise call `find_profiles(ssid)` and
      handle the `Found`/`NotFound`/`PermissionDenied` outcomes per
      contracts/cli-interface.md (depends on T014, T007)
- [ ] T018 [US1] Implement `--no-clipboard` (print password to stdout instead of
      the clipboard) in `src/wifireveal/cli.py` (depends on T017)
- [ ] T019 [US1] Wire `--no-clear` to disable the clipboard module's auto-clear
      timer in `src/wifireveal/cli.py` (depends on T015, T017)
- [ ] T020 [US1] Implement `Ambiguous`-outcome handling: an interactive `rich`
      picker over the candidate profiles when the session is a TTY, otherwise
      exit 6 with a clear message (FR-009a), in `src/wifireveal/cli.py`
      (depends on T017)
- [ ] T021 [US1] CLI smoke tests for the no-argument flow — success (clipboard
      + confirmation), `--no-clipboard`, `--no-clear`, not-connected (exit 7),
      ambiguous picker vs. non-interactive exit 6 — using
      `typer.testing.CliRunner` in `tests/cli/test_cli.py` (depends on
      T017–T020)

**Checkpoint**: User Story 1 is fully functional and independently testable —
this is the shippable MVP.

---

## Phase 4: User Story 2 - Get the password for a specific saved network by name (Priority: P2)

**Goal**: `wifireveal <ssid>` retrieves a named saved network's password,
independent of the current connection.

**Independent Test**: Run `wifireveal "<known saved SSID>"` and verify the same
clipboard/print behavior as User Story 1, plus correct not-found/permission
error handling (per quickstart.md § US2).

- [ ] T022 [US2] Implement the `<ssid>` positional-argument resolution flow in
      `src/wifireveal/cli.py`: call `find_profiles(ssid)` directly and reuse the
      `Found`/`Ambiguous` handling from User Story 1 (depends on T017, T020)
- [ ] T023 [US2] Wire `NetworkNotFoundError` → exit 1 message and
      `PermissionDeniedError` → exit 2 message with a platform-specific
      next-step hint (e.g., the exact elevated-privilege command) in
      `src/wifireveal/cli.py` (depends on T022)
- [ ] T024 [US2] CLI smoke tests for the named-SSID flow — found, not-found
      (exit 1), permission-denied (exit 2), duplicate-SSID picker vs.
      non-interactive exit 6 — in `tests/cli/test_cli.py` (depends on T022, T023)

**Checkpoint**: User Stories 1 and 2 both work independently.

---

## Phase 5: User Story 3 - See which networks are saved on this machine (Priority: P2)

**Goal**: `wifireveal --list` shows saved network names only, with zero password
exposure.

**Independent Test**: On a machine with 2+ saved networks, run `wifireveal
--list` and verify every name appears and no password value appears anywhere in
the output (per quickstart.md § US3).

- [ ] T025 [US3] Implement `--list` in `src/wifireveal/cli.py`: call
      `backend.list_saved_networks()` and render a `rich` table of names only;
      show a clear "none found" message when the list is empty (depends on
      T014, T007)
- [ ] T026 [US3] CLI smoke tests for `--list` — multiple names displayed, no
      password value present anywhere in captured output, empty-list message —
      in `tests/cli/test_cli.py` (depends on T025)

**Checkpoint**: User Stories 1–3 all work independently.

---

## Phase 6: User Story 4 - Get a scannable QR code for a network (Priority: P3)

**Goal**: `wifireveal <ssid> --qr` renders a terminal QR code a phone can scan
to join the network directly.

**Independent Test**: Run `wifireveal "<ssid>" --qr`, scan the rendered code
with a phone camera, and confirm it offers to join that network (per
quickstart.md § US4).

- [ ] T027 [P] [US4] Implement the `WIFI:S:<ssid>;T:<security>;P:<password>;;`
      encoding (empty `P:` for open networks) in `src/wifireveal/qr.py`
- [ ] T028 [US4] Implement terminal QR rendering via the `qrcode` library (no
      file ever written to disk) in `src/wifireveal/qr.py` (depends on T027)
- [ ] T029 [US4] Wire `--qr` in `src/wifireveal/cli.py`: resolve the network via
      the User Story 2 flow, then render its QR code; enforce mutual exclusion
      with `--list`/`--json` (depends on T022, T028)
- [ ] T030 [P] [US4] Unit tests for the `WIFI:` string encoding — personal,
      enterprise, and open-network cases — in `tests/unit/test_qr.py` (depends
      on T027)
- [ ] T031 [US4] CLI smoke test verifying `--qr` renders a QR code for a known
      network in `tests/cli/test_cli.py` (depends on T029)

**Checkpoint**: User Stories 1–4 all work independently.

---

## Phase 7: User Story 5 - Get structured output for scripting (Priority: P3)

**Goal**: `wifireveal <ssid> --json` prints a single machine-parseable JSON
object for scripting.

**Independent Test**: Run `wifireveal "<ssid>" --json`, confirm stdout is
exactly one well-formed JSON object with `ssid`/`password`/`security_type`, and
confirm a not-found request produces empty stdout with the correct exit code
(per quickstart.md § US5).

- [ ] T032 [US5] Implement `--json` in `src/wifireveal/cli.py`: resolve the
      network via the User Story 2 flow, then print exactly one JSON object
      (`ssid`, `password` — `null` for open networks —, `security_type`) to
      stdout; enforce mutual exclusion with `--list`/`--qr` (depends on T022)
- [ ] T033 [US5] Wire JSON-mode failure behavior: nothing on stdout, the error
      on stderr, the contract's exit code, and no interactive picker even on an
      `Ambiguous` outcome (FR-009a) in `src/wifireveal/cli.py` (depends on
      T032, T020)
- [ ] T034 [US5] CLI smoke tests for `--json` — well-formed single object on
      success, empty stdout plus correct exit code on not-found — in
      `tests/cli/test_cli.py` (depends on T032, T033)

**Checkpoint**: All five user stories are independently functional.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Release-readiness items spanning all user stories (Constitution
Principle VII: Open Source From Day One)

- [ ] T035 [P] Write `README.md`: install via `pipx install wifireveal` /
      `uvx wifireveal`, usage examples for every mode in
      contracts/cli-interface.md, and a pointer to CONTRIBUTING.md
- [ ] T036 [P] Write `CONTRIBUTING.md` covering how to run tests, lint, and
      submit a PR, per Constitution Principle VII
- [ ] T037 [P] Add an MIT `LICENSE` file at the repository root
- [ ] T038 [P] Add `.github/workflows/release.yml`: build and publish to PyPI
      via trusted publishing on tag push
- [ ] T039 [P] Run a full `ruff`/type-check pass across `src/wifireveal/` and
      resolve any findings, confirming complete type-hint coverage (Constitution
      Principle VI)
- [ ] T040 Execute every scenario in quickstart.md end-to-end on at least one
      real platform and record the results

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately
- **Foundational (Phase 2)**: Depends on Setup — BLOCKS all user stories
- **User Stories (Phase 3–7)**: All depend on Foundational completion
  - US1 (P1) has no dependency on other stories
  - US2 (P2) reuses US1's resolution/`Ambiguous`-handling code (T017, T020) — build after US1
  - US3 (P2) depends only on Foundational — can run in parallel with US2 if staffed separately
  - US4 (P3) and US5 (P3) both reuse US2's resolution flow (T022) — build after US2
- **Polish (Phase 8)**: Depends on all desired user stories being complete

### User Story Dependencies

- **US1 (P1)**: Foundational only
- **US2 (P2)**: Foundational + reuses US1's `cli.py` resolution/picker logic (T017, T020)
- **US3 (P2)**: Foundational only — independently buildable in parallel with US2
- **US4 (P3)**: Foundational + reuses US2's resolution flow (T022)
- **US5 (P3)**: Foundational + reuses US2's resolution flow (T022)

### Within Each User Story

- Model/data tasks before service/CLI-wiring tasks
- CLI-wiring tasks before their smoke tests
- Story complete and checkpointed before moving to the next priority

### Parallel Opportunities

- Setup: T003 can run alongside T002
- Foundational: T008, T009, T010 (the three OS backends) are fully parallel once
  T006 exists; T011, T012, T013 (their tests) are parallel once each
  corresponding backend exists
- US1: T015/T016 (clipboard + its tests) can run in parallel with each other
- US3 can be staffed in parallel with US2/US4/US5 once Foundational is done, since
  it doesn't depend on the `<ssid>` resolution flow those stories share
- US4: T027 (encoding) and T030 (its tests) in parallel once T027 exists;
  T027/T028 in `qr.py` are independent of the `cli.py` work happening in US2
- Polish: T035–T039 are all independent files and fully parallel

---

## Parallel Example: Foundational Phase

```bash
# After T006 (WifiBackend Protocol) is done, launch all three backends together:
Task: "Implement the macOS backend in src/wifireveal/backends/macos.py"
Task: "Implement the Windows backend in src/wifireveal/backends/windows.py"
Task: "Implement the Linux backend in src/wifireveal/backends/linux.py"

# Once each backend lands, its tests can start immediately and in parallel with
# the other backends' tests:
Task: "Unit tests for the macOS backend in tests/unit/backends/test_macos.py"
Task: "Unit tests for the Windows backend in tests/unit/backends/test_windows.py"
Task: "Unit tests for the Linux backend in tests/unit/backends/test_linux.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (blocks everything else)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: run quickstart.md § US1 on at least one real platform
5. This is a shippable MVP: a user can already get their current network's
   password onto their clipboard

### Incremental Delivery

1. Setup + Foundational → foundation ready
2. Add US1 → validate independently → MVP
3. Add US2 → validate independently (named lookup, error handling)
4. Add US3 → validate independently (listing) — can be built in parallel with US2
5. Add US4 → validate independently (QR)
6. Add US5 → validate independently (JSON/scripting)
7. Polish → README/CONTRIBUTING/LICENSE/release workflow → tag a release

### Parallel Team Strategy

With multiple contributors, once Foundational is complete:

- Contributor A: US1 → then US2 (US2 depends on US1's resolution code)
- Contributor B: US3 (independent of US1/US2)
- Contributor C: joins for US4/US5 once US2 lands (both depend on US2's
  resolution flow)

---

## Notes

- `[P]` tasks touch different files and have no dependency on an incomplete
  sibling task in the same batch
- `[Story]` labels map each task to its user story for traceability back to
  spec.md
- Every backend task pairs with a mocked-subprocess unit test task, per
  Constitution Principle V — this is not optional for this project
- Commit after each task or logical group
- Stop at any checkpoint to validate a story independently before continuing
- Avoid: vague tasks, two tasks editing the same file marked `[P]`, and
  cross-story dependencies that would break a story's independent testability
