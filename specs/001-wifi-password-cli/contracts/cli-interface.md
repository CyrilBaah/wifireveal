# CLI Interface Contract: wifireveal

This is the external contract the CLI exposes to users and to scripts consuming
`--json` output. It is the "public API" of this project (per Phase 1 guidance:
document the contract format appropriate to the project type — for a CLI, that's
its command/flag/exit-code/output-schema surface).

## Invocation

```text
wifireveal [SSID] [OPTIONS]
```

`SSID` is an optional positional argument. When omitted, the tool resolves the
currently connected network (US1). When provided, it looks up that specific saved
network by name (US2).

## Options

| Flag | Applies to | Effect |
|---|---|---|
| *(none)* | any | Retrieve the password and copy it to the clipboard; print a confirmation (not the password) to stdout. |
| `--list` | no `SSID` | List saved network names only (US3). No password is ever included. Mutually exclusive with `SSID`, `--qr`, `--json`. |
| `--qr` | requires resolvable `SSID` | Render a scannable WiFi QR code in the terminal instead of the default clipboard/print behavior (US4). |
| `--json` | requires resolvable `SSID` | Print structured JSON (schema below) to stdout instead of the default human-facing output (US5). |
| `--no-clipboard` | default/`--qr` flows | Print the password to stdout instead of touching the clipboard. |
| `--no-clear` | default clipboard flow | Disable the 30s clipboard auto-clear; the password remains on the clipboard until otherwise overwritten. |

`--list` cannot be combined with `SSID`, `--qr`, or `--json`. `--qr` and `--json`
are mutually exclusive with each other (each replaces the default output mode).

## Exit codes

| Code | Meaning | `LookupOutcome` |
|---|---|---|
| `0` | Success | `Found` (password delivered via the requested mode) |
| `1` | Requested network not found among saved networks | `NotFound` |
| `2` | Permission denied by the OS credential store | `PermissionDenied` |
| `3` | Unsupported/unrecognized operating system | `UnsupportedPlatform` |
| `4` | Required OS utility unavailable | `BackendUnavailable` |
| `5` | OS utility output could not be parsed | `MalformedOutput` |
| `6` | Ambiguous match in a non-interactive session (no TTY, or `--json`/`--qr` requested) | `Ambiguous` (non-interactive path, FR-009a) |
| `7` | Not currently connected to any WiFi network (no-argument invocation) | N/A — `get_current_ssid()` returned `None` |

Exit codes are part of the stable contract (Constitution Principle II: "Exit codes
MUST be stable and documented so scripts can depend on them") and MUST NOT change
meaning across a MINOR/PATCH release.

## Output modes

### Default (human, clipboard)

- stdout: one confirmation line naming the network (not the password), e.g.
  `Copied password for "Home Network" to clipboard (clearing in 30s).`
- stderr: nothing on success.
- Password is written only to the OS clipboard.

### `--no-clipboard` (human, print)

- stdout: the password itself, alone, with no wrapping formatting that would make
  it awkward to pipe (`rich` styling applies only to the confirmation text
  variant, not this raw-print variant).

### `--list`

- stdout: a `rich` table of saved network names, one per row. No password column.

### `--qr`

- stdout: a terminal-rendered QR code (ASCII/ANSI block characters) encoding
  `WIFI:S:<ssid>;T:<security>;P:<password>;;` (empty `P:` segment for open
  networks). No separate plaintext password line unless `--no-clipboard` is also
  effectively implied by the output mode.

### `--json`

- stdout: a single JSON object, nothing else on that stream:

```json
{
  "ssid": "Home Network",
  "password": "correct-horse-battery-staple",
  "security_type": "WPA_PERSONAL"
}
```

  - `password` is `null` for an open network.
  - `security_type` is one of `"OPEN"`, `"WPA_PERSONAL"`, `"WPA_ENTERPRISE"`,
    `"UNKNOWN"`.
  - On failure, nothing is printed to stdout; the human-readable error goes to
    stderr and the exit code (table above) is the machine-readable signal —
    scripts MUST branch on exit code, not on stdout content, to detect failure.

### Errors (any mode)

- stderr: exactly one `rich`-formatted message describing the failure category and,
  where applicable, a concrete next step (e.g., the exact command to re-run with
  elevated privileges on the current platform).
- stdout: nothing.
- Never: a raw Python traceback (Constitution Principle II).

## Interactive picker (ambiguous match, interactive session only)

When `LookupOutcome.Ambiguous` occurs in an interactive TTY session with neither
`--json` nor `--qr` requested: stdout presents a numbered list of candidate
profiles (distinguished by `profile_id`-derived display text, e.g. "profile added
2024-01" where the backend can surface such context) and prompts for a selection.
Once selected, behavior proceeds identically to a `Found` outcome for that profile.
