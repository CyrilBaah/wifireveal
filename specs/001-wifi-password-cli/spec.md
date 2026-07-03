# Feature Specification: WiFi Password Retrieval CLI

**Feature Branch**: `001-wifi-password-cli`

**Created**: 2026-07-03

**Status**: Draft

**Input**: User description: "Build \"wifireveal\", a cross-platform command-line tool that finds a WiFi network's saved password on the user's own machine and surfaces it conveniently."

## Clarifications

### Session 2026-07-03

- Q: When the OS has multiple saved profiles for the exact same SSID (e.g.,
  re-added after "forget network"), how should the tool resolve which
  password to return? → A: Show an interactive picker of the candidate
  profiles — the same disambiguation pattern already used for an ambiguous
  current-network detection.
- Q: When a picker would normally be needed (ambiguous current network, or
  duplicate SSID) but the session is non-interactive (piped, scripted, no
  TTY) — including `--json`/`--qr` output — what should happen? → A: Fail
  with a clear, actionable message and non-zero exit code instead of
  prompting or guessing.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Get the password for the network I'm on right now (Priority: P1)

A user is connected to a WiFi network on their own machine and a guest asks for the
password. The user runs the tool with no arguments and the password for the network
they're currently connected to is copied to their clipboard, ready to paste.

**Why this priority**: This is the single most common real-world trigger for this
tool — "someone's asking for the WiFi password right now" — and it requires zero
memorized arguments. It is the flagship interaction and the primary reason the tool
exists.

**Independent Test**: On a machine with at least one saved network that matches the
currently active WiFi connection, run the tool with no arguments and verify the
correct password lands on the clipboard and a confirmation message is shown (without
printing the password itself to the terminal by default).

**Acceptance Scenarios**:

1. **Given** the machine is connected to a WiFi network with a saved password,
   **When** the user runs the tool with no arguments, **Then** the password for that
   network is copied to the clipboard and a confirmation message (not the password)
   is printed.
2. **Given** the password was just copied to the clipboard, **When** 30 seconds
   elapse without the user passing a flag to disable clearing, **Then** the
   clipboard no longer contains the password.
3. **Given** the user passes a flag to disable clipboard clearing, **When** 30
   seconds elapse, **Then** the password remains on the clipboard.
4. **Given** the user passes a flag to skip the clipboard, **When** the tool runs
   with no arguments, **Then** the password is printed to the terminal and the
   clipboard is left untouched.
5. **Given** the machine is not currently connected to any WiFi network, **When**
   the user runs the tool with no arguments, **Then** the user sees a clear message
   explaining no active connection was found and how to specify a network by name
   instead.

---

### User Story 2 - Get the password for a specific saved network by name (Priority: P2)

A user knows the name (SSID) of a network saved on their machine — perhaps one
they're not currently connected to — and wants its password directly, without
depending on "what am I connected to right now" detection.

**Why this priority**: Generalizes the tool beyond the currently active connection,
covering cases like retrieving a password for a network the user isn't on right now
(e.g., a shared office machine with several saved networks). It's the second most
common real interaction after the zero-argument case.

**Independent Test**: On a machine with a known saved network name, run the tool
with that name as an argument and verify the correct password is retrieved and
handled the same way as User Story 1 (clipboard by default, with the same
print/clear modifiers).

**Acceptance Scenarios**:

1. **Given** a network with a given name is saved on the machine, **When** the user
   runs the tool with that name as an argument, **Then** the matching password is
   copied to the clipboard (or printed, if the print-only flag is used).
2. **Given** no saved network matches the given name, **When** the user runs the
   tool with that name, **Then** the user sees a clear "network not found" message
   distinct from a permission error, and the process exits with a non-zero, documented
   exit code.
3. **Given** the requested network exists but the OS denies access to its stored
   secret, **When** the user runs the tool, **Then** the user sees a clear permission
   message with an actionable next step appropriate to their platform (e.g.,
   re-running with elevated privileges) and a non-zero exit code — never a raw
   error trace.
4. **Given** more than one saved profile exists for the given network name,
   **When** the user runs the tool interactively, **Then** the user is shown an
   interactive picker listing the candidate profiles instead of the tool
   guessing which one to return.
5. **Given** more than one saved profile exists for the given network name,
   **When** the user runs the tool in a non-interactive session (e.g., piped or
   scripted), **Then** the tool fails with a clear message and a non-zero exit
   code instead of prompting or guessing.

---

### User Story 3 - See which networks are saved on this machine (Priority: P2)

A user isn't sure of the exact saved network name, or wants to know what's
available before requesting a specific password. They run a listing mode that shows
saved network names only, with no secrets exposed.

**Why this priority**: Directly supports User Story 2 by letting a user discover the
exact name to request, and gives users confidence about what's on the machine
without any risk of accidentally exposing a password.

**Independent Test**: On a machine with two or more saved networks, run the listing
mode and verify every saved network name appears in the output and no password
value appears anywhere in that output.

**Acceptance Scenarios**:

1. **Given** the machine has one or more saved networks, **When** the user runs the
   tool in listing mode, **Then** every saved network name is displayed and no
   password is shown for any of them.
2. **Given** the machine has no saved networks at all, **When** the user runs the
   tool in listing mode, **Then** the user sees a clear message stating none were
   found, not an empty or confusing output.

---

### User Story 4 - Get a scannable QR code for a network (Priority: P3)

A user wants to let a guest join the WiFi network directly from their phone's camera
instead of typing a password, so they request a QR code rendered in the terminal for
a given network.

**Why this priority**: A high-value convenience for the guest-onboarding scenario,
but it depends on the lookup capability from User Stories 1–2 and is not required
for the tool to deliver its core value.

**Independent Test**: Request the QR code for a known saved network and verify a
scannable QR code is rendered in the terminal that encodes that network's name,
password, and security type, without printing the password as plain text alongside
it (unless already permitted by other flags).

**Acceptance Scenarios**:

1. **Given** a saved network with a password, **When** the user requests the QR
   code for that network, **Then** a QR code is rendered directly in the terminal
   that a phone camera can scan to join the network.
2. **Given** a saved network with no password (open network), **When** the user
   requests its QR code, **Then** a valid QR code for an open network is still
   produced rather than the tool failing.

---

### User Story 5 - Get structured output for scripting (Priority: P3)

A user wants to consume the network's name, password, and security type in a
script or another program, so they request machine-readable output instead of the
default human-facing confirmation.

**Why this priority**: Enables automation and integration use cases; valuable but
secondary to the interactive, human-facing flows that serve the primary user need.

**Independent Test**: Request structured output for a known saved network and
verify the output is well-formed, parseable data containing the network name,
password, and security type, and that no extra human-facing text is mixed into it.

**Acceptance Scenarios**:

1. **Given** a saved network, **When** the user requests structured output for it,
   **Then** the output contains the network name, password, and security type in a
   consistently structured, machine-parseable form and nothing else is written to
   that output stream.
2. **Given** the requested network cannot be found, **When** structured output was
   requested, **Then** the failure is also communicated in a way a script can
   detect programmatically (non-zero exit code), not just as human-readable text.

---

### Edge Cases

- What happens when the user runs the tool with no arguments while connected to
  WiFi, but the currently connected network's name doesn't unambiguously match a
  single saved entry (e.g., detection is uncertain)? The user MUST be shown an
  interactive picker listing saved networks to choose from, rather than the tool
  guessing and returning the wrong password.
- What happens when a requested network name matches more than one saved
  profile (e.g., the network was saved, forgotten, and re-added)? The user
  MUST be shown an interactive picker of the matching profiles, using the same
  disambiguation pattern as an ambiguous current-network detection.
- What happens when an interactive picker would be required (ambiguous current
  network or duplicate saved profiles) but the session is non-interactive (no
  TTY — piped, scripted, or `--json`/`--qr` output)? The tool MUST fail with a
  clear, actionable message and a non-zero exit code instead of prompting or
  silently guessing.
- What happens when the tool is run on an operating system it doesn't support? The
  user MUST see one clear message stating the platform isn't supported, not a
  crash.
- What happens when the OS-level lookup requires elevated permissions the current
  user doesn't have? The user MUST see a message naming the constraint and a
  concrete next step (e.g., the specific command to re-run with elevated rights).
- What happens when a saved network has no password (an open network)? Lookup,
  clipboard, QR, and structured-output modes MUST all handle this without treating
  "no password" as an error.
- What happens when the underlying OS utility the tool depends on is missing or
  its output is in an unexpected format? The user MUST see a clear failure message
  rather than a raw parsing error.
- What happens when there is no clipboard available (e.g., a headless or remote
  terminal session)? The user MUST still be able to get the password via the
  print-only mode, and the default clipboard failure MUST degrade to a clear
  message rather than crashing.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The tool MUST, when run with no arguments, detect the network the
  machine is currently connected to and retrieve its saved password.
- **FR-002**: The tool MUST, when given a network name as an argument, retrieve the
  saved password for that specific network regardless of current connection state.
- **FR-003**: The tool MUST copy the retrieved password to the clipboard by default
  and print a non-secret confirmation instead of the password itself.
- **FR-004**: The tool MUST clear the password from the clipboard automatically 30
  seconds after copying it, unless the user has explicitly disabled clearing for
  that invocation.
- **FR-005**: The tool MUST support an explicit mode that prints the password
  instead of using the clipboard, for users who opt out of clipboard use.
- **FR-006**: The tool MUST support a listing mode that shows all saved network
  names on the machine without displaying any password value.
- **FR-007**: The tool MUST support producing a scannable QR code, rendered in the
  terminal, that encodes a specific network's name, password, and security type so
  a phone can join the network directly.
- **FR-008**: The tool MUST support producing structured, machine-parseable output
  containing a specific network's name, password, and security type, for use in
  scripts.
- **FR-009**: When the current network cannot be unambiguously determined from a
  no-argument invocation, or when a requested network name matches more than one
  saved profile, the tool MUST present an interactive selection of the candidate
  saved networks instead of guessing.
- **FR-009a**: When an interactive selection would otherwise be required (per
  FR-009) but the session is non-interactive (no TTY, or structured/QR output was
  requested), the tool MUST fail with a clear, actionable message and a non-zero
  exit code instead of prompting or silently picking a candidate.
- **FR-010**: The tool MUST, for every failure category (network not found,
  permission denied, unsupported platform, missing/unexpected OS utility output),
  present exactly one clear, human-readable explanation and a concrete next step
  where one exists, and MUST exit with a non-zero, documented exit code.
- **FR-011**: The tool MUST NOT expose an unhandled internal error or stack trace
  to the user under any anticipated failure condition.
- **FR-012**: The tool MUST NOT write the plaintext password to any file, log, or
  persistent shell history under any invocation mode.
- **FR-013**: The tool MUST perform all lookups using only local, on-machine
  information and MUST NOT make any network or internet call.
- **FR-014**: The tool MUST function against saved WiFi networks on macOS, Windows,
  and Linux hosts.
- **FR-015**: The tool MUST be installable as a standalone command-line tool via
  common Python packaging install/run flows without requiring the user to write
  any code.
- **FR-016**: The project MUST be published under the MIT license as a public,
  open-source repository with documentation covering installation, usage, and how
  to contribute.

### Key Entities

- **Saved Network**: A WiFi network credential already stored by the operating
  system for this user/machine. Key attributes: network name (SSID), password
  (may be absent for open networks), and security type (e.g., personal/enterprise
  encryption or open). Passwords are never exposed except as the direct, explicit
  result of a user-initiated lookup. Network name (SSID) is NOT guaranteed unique
  — more than one saved profile may share the same name, in which case lookup is
  disambiguated per FR-009/FR-009a.
- **Lookup Result**: The outcome of one retrieval attempt. Either a successful
  result carrying a Saved Network's details, or a failure carrying one specific
  reason (not found, permission denied, unsupported platform, or unexpected
  underlying data) used to select the corresponding user-facing message.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user with a saved network for their current connection can get that
  password onto their clipboard in under 5 seconds from starting the command.
- **SC-002**: 100% of anticipated failure conditions (not found, permission denied,
  unsupported platform, unexpected data) result in a single clear message and a
  clean exit, with zero raw error traces observed in testing.
- **SC-003**: The plaintext password never appears in any file, log, or persisted
  history across all invocation modes, verified across the full test suite.
- **SC-004**: A first-time user can install the tool and successfully retrieve a
  password within 2 minutes of reading the project's documentation, without prior
  exposure to the tool.
- **SC-005**: The listing mode returns saved network names in under 2 seconds for
  a machine with up to 50 saved networks.
- **SC-006**: A generated QR code successfully joins a phone to the target network
  on the first scan attempt in manual verification.
- **SC-007**: In 100% of default-mode runs observed in testing, a password copied
  to the clipboard is no longer present on the clipboard within 30–35 seconds.

## Assumptions

- The user is retrieving credentials only for their own machine's saved networks,
  under whatever access their own OS user account already legitimately has (e.g.,
  an OS password prompt or `sudo` where the platform requires it) — this tool does
  not attempt to bypass or escalate OS-level protections.
- "Currently connected network" is determined from the operating system's own
  report of the active WiFi connection at the moment the tool runs.
- The default clipboard-clear delay is 30 seconds, matching common practice in
  similar credential-handling CLI tools; v1 offers only enable/disable of this
  behavior, not a configurable custom duration.
- The generated QR code follows the widely-supported WiFi QR encoding convention
  already recognized by modern phone camera apps.
- Environments without an available clipboard (e.g., headless sessions) are
  expected to fall back to the explicit print-only mode; the tool detects this
  condition and communicates it clearly rather than failing silently.
- Distribution and installation happen through standard Python packaging tooling;
  no custom installer is in scope.

## Out of Scope

- Adding, editing, or removing WiFi network configurations on the machine.
- Any graphical user interface.
- Mobile platform support.
