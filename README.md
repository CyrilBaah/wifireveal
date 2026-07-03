# Wifireveal

Retrieve a saved WiFi network's password straight from your operating
system's own credential store. MacOS Keychain, Windows WLAN profile store,
or Linux NetworkManager and get it onto your clipboard, a scannable QR
code.

## Install

```bash
pipx install wifireveal
# or
uvx wifireveal
```

## Usage

Get the password for the network you're on right now (copies to clipboard,
clears after 30s):

```bash
wifireveal
```

Get the password for a specific saved network by name:

```bash
wifireveal "Some Saved Network"
```

Print the password to stdout instead of the clipboard:

```bash
wifireveal --no-clipboard
```

Keep the password on the clipboard indefinitely (skip the 30s auto-clear):

```bash
wifireveal --no-clear
```

List saved network names only (no passwords):

```bash
wifireveal --list
```

Render a scannable WiFi QR code in the terminal:

```bash
wifireveal "Some Saved Network" --qr
```

Get structured JSON for scripting:

```bash
wifireveal "Some Saved Network" --json
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run tests, lint, and
submit a pull request.

## License

MIT — see [LICENSE](LICENSE).
