# Quickstart: Validating WiFi Password Retrieval CLI

This is a runnable validation guide, not an implementation walkthrough. It proves
each user story from [spec.md](./spec.md) end-to-end. See
[contracts/cli-interface.md](./contracts/cli-interface.md) for the full flag/exit-code
contract and [data-model.md](./data-model.md) for the entities referenced below.

## Prerequisites

- Python 3.10+
- A machine with at least one saved WiFi network (for macOS/Linux, one you have
  Keychain/`nmcli` access to; on Linux, `nmcli` installed and on `PATH`)
- `pipx` (recommended) or `uv`

## Setup

```bash
# from the project root, editable install for local validation
pipx install --editable .
# or: uvx --from . wifireveal --help
```

Run unit tests (mocked — does not require real WiFi credentials or a specific OS):

```bash
pytest tests/unit -v
```

Run the CLI smoke tests:

```bash
pytest tests/cli -v
```

## Validation scenarios

### US1 — Password for the current network (P1)

```bash
wifireveal
```

**Expected**: a confirmation line naming the currently connected network (not the
password) is printed; the password is now on the clipboard. Paste it somewhere to
confirm. Wait 30s and paste again — the clipboard should no longer contain it.

```bash
wifireveal --no-clear
```

**Expected**: same as above, but the clipboard still contains the password after
30s.

```bash
wifireveal --no-clipboard
```

**Expected**: the password is printed directly to stdout; clipboard is untouched.

Disconnect from WiFi, then run `wifireveal` again.

**Expected**: exit code `7` and a clear "not connected" message suggesting
`wifireveal <ssid>` instead.

### US2 — Password for a named network (P2)

```bash
wifireveal "Some Saved Network"
```

**Expected**: same clipboard/confirmation behavior as US1, for the named network
regardless of current connection state.

```bash
wifireveal "Definitely Not Saved"
```

**Expected**: exit code `1`, clear "not found" message, no traceback.

### US3 — List saved networks (P2)

```bash
wifireveal --list
```

**Expected**: a table of saved network names only — visually confirm no password
value appears anywhere in the output.

### US4 — QR code (P3)

```bash
wifireveal "Some Saved Network" --qr
```

**Expected**: a QR code renders in the terminal. Scan it with a phone camera app
and confirm it offers to join that network.

### US5 — JSON output (P3)

```bash
wifireveal "Some Saved Network" --json
```

**Expected**: stdout is exactly one JSON object with `ssid`, `password`, and
`security_type` fields and nothing else (verify with `| jq .` or similar).

```bash
wifireveal "Definitely Not Saved" --json
echo $?
```

**Expected**: nothing on stdout, an error on stderr, exit code `1`.

### Disambiguation (duplicate SSID / ambiguous current network)

If your machine has two saved profiles for the same SSID (or you can create one by
forgetting and re-adding a network), run:

```bash
wifireveal "Duplicate SSID Network"
```

**Expected**: an interactive picker listing the candidate profiles.

Then pipe the same command to simulate a non-interactive session:

```bash
wifireveal "Duplicate SSID Network" | cat
echo $?
```

**Expected**: no picker; exit code `6` and a clear message instead.

## Definition of done for this feature

- All scenarios above produce the expected output on at least macOS, Windows, and
  Linux (via CI matrix — see [research.md](./research.md#packaging--release)).
- `pytest tests/unit -v` passes with no real OS credential access required.
- No scenario above ever prints a raw traceback or writes the password to a file.
