"""CLI entry point: argument parsing, output formatting, clipboard, and QR.

This module only parses args, calls one backend method, formats output with
`rich`/`qrcode`, and touches the clipboard — all OS-specific credential
extraction lives in `wifireveal.backends` (Constitution Principle IV). Every
`WifiRevealError` raised by a backend is caught exactly once, here, and
mapped to the exit codes documented in contracts/cli-interface.md.
"""

from __future__ import annotations

import json
import sys
from typing import NoReturn

import typer
from rich.console import Console
from rich.table import Table

from wifireveal import clipboard, qr
from wifireveal.backends import WifiBackend, get_backend
from wifireveal.models import (
    AmbiguousNetworkError,
    BackendUnavailableError,
    MalformedBackendOutputError,
    NetworkNotFoundError,
    NetworkProfile,
    PermissionDeniedError,
    UnsupportedPlatformError,
    WifiRevealError,
)

app = typer.Typer(add_completion=False)
console = Console()
err_console = Console(stderr=True)

# Exit codes are the stable contract documented in contracts/cli-interface.md.
EXIT_SUCCESS = 0
EXIT_NOT_FOUND = 1
EXIT_PERMISSION_DENIED = 2
EXIT_UNSUPPORTED_PLATFORM = 3
EXIT_BACKEND_UNAVAILABLE = 4
EXIT_MALFORMED_OUTPUT = 5
EXIT_AMBIGUOUS = 6
EXIT_NOT_CONNECTED = 7
# Not part of the LookupOutcome contract above: reserved for CLI usage errors
# (invalid flag combinations) so it can never collide with a documented code.
EXIT_USAGE_ERROR = 64


def _is_interactive() -> bool:
    return sys.stdout.isatty()


def _fail(message: str, exit_code: int) -> NoReturn:
    err_console.print(f"[bold red]Error:[/bold red] {message}")
    raise typer.Exit(code=exit_code)


def _handle_wifi_error(error: WifiRevealError) -> NoReturn:
    if isinstance(error, NetworkNotFoundError):
        ssid_part = f' "{error.ssid}"' if error.ssid else ""
        _fail(f"No saved network found{ssid_part}.", EXIT_NOT_FOUND)
    if isinstance(error, AmbiguousNetworkError):
        _fail(f"Ambiguous match: {len(error.candidates)} saved profiles matched.", EXIT_AMBIGUOUS)
    if isinstance(error, PermissionDeniedError):
        hint = f" {error.hint}" if error.hint else ""
        _fail(f"Permission denied by the OS credential store.{hint}", EXIT_PERMISSION_DENIED)
    if isinstance(error, UnsupportedPlatformError):
        _fail(f"Unsupported platform: {error.platform_name}.", EXIT_UNSUPPORTED_PLATFORM)
    if isinstance(error, BackendUnavailableError):
        _fail(f"Required tool not available: {error.tool_name}.", EXIT_BACKEND_UNAVAILABLE)
    if isinstance(error, MalformedBackendOutputError):
        _fail(f"Could not read WiFi credentials: {error.context}", EXIT_MALFORMED_OUTPUT)
    _fail(str(error), EXIT_MALFORMED_OUTPUT)


def _print_list(names: list[str]) -> None:
    if not names:
        console.print("No saved networks found.")
        return
    table = Table(title="Saved networks")
    table.add_column("SSID")
    for name in names:
        table.add_row(name)
    console.print(table)


def _print_json(profile: NetworkProfile) -> None:
    payload = {
        "ssid": profile.ssid,
        "password": profile.password,
        "security_type": profile.security_type.value,
    }
    typer.echo(json.dumps(payload))


def _print_qr(profile: NetworkProfile) -> None:
    qr.render_terminal(qr.encode_wifi_uri(profile))


def _pick_profile(ssid: str, profiles: list[NetworkProfile]) -> NetworkProfile:
    console.print(f'Multiple saved profiles match "{ssid}":')
    for index, profile in enumerate(profiles, start=1):
        console.print(f"  {index}. {profile.profile_id}")
    choice = int(typer.prompt("Select a profile", type=int))
    while not (1 <= choice <= len(profiles)):
        choice = int(typer.prompt(f"Enter a number between 1 and {len(profiles)}", type=int))
    return profiles[choice - 1]


def _resolve_profile(backend: WifiBackend, ssid: str, *, interactive: bool) -> NetworkProfile:
    profiles = backend.find_profiles(ssid)
    if not profiles:
        _fail(f'No saved network found for "{ssid}".', EXIT_NOT_FOUND)
    if len(profiles) == 1:
        return profiles[0]
    if interactive:
        return _pick_profile(ssid, profiles)
    _fail(
        f'Ambiguous match: {len(profiles)} saved profiles found for "{ssid}". '
        "Re-run in an interactive terminal to choose one.",
        EXIT_AMBIGUOUS,
    )


@app.command()
def main(
    ssid: str | None = typer.Argument(
        None, help="Saved network name. Omit to use the currently connected network."
    ),
    list_networks: bool = typer.Option(False, "--list", help="List saved network names only."),
    qr_code: bool = typer.Option(
        False, "--qr", help="Render a scannable WiFi QR code instead of the default output."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Print a single JSON object instead of the default output."
    ),
    no_clipboard: bool = typer.Option(
        False, "--no-clipboard", help="Print the password to stdout instead of the clipboard."
    ),
    no_clear: bool = typer.Option(
        False, "--no-clear", help="Disable the 30s clipboard auto-clear."
    ),
) -> None:
    """Retrieve a saved WiFi network's password."""
    if list_networks and (ssid is not None or qr_code or json_output):
        _fail("--list cannot be combined with SSID, --qr, or --json.", EXIT_USAGE_ERROR)
    if qr_code and json_output:
        _fail("--qr and --json are mutually exclusive.", EXIT_USAGE_ERROR)

    try:
        backend = get_backend()

        if list_networks:
            _print_list(backend.list_saved_networks())
            return

        if ssid is None:
            current_ssid = backend.get_current_ssid()
            if current_ssid is None:
                _fail(
                    "Not currently connected to any WiFi network. Try `wifireveal <ssid>` instead.",
                    EXIT_NOT_CONNECTED,
                )
            resolved_ssid = current_ssid
        else:
            resolved_ssid = ssid

        interactive = _is_interactive() and not json_output and not qr_code
        profile = _resolve_profile(backend, resolved_ssid, interactive=interactive)

        if json_output:
            _print_json(profile)
        elif qr_code:
            _print_qr(profile)
            if no_clipboard:
                typer.echo(profile.password or "")
        elif no_clipboard:
            typer.echo(profile.password or "")
        else:
            clipboard.copy(profile.password or "", auto_clear=not no_clear)
            clear_note = "" if no_clear else " (clearing in 30s)"
            console.print(f'Copied password for "{profile.ssid}" to clipboard{clear_note}.')
    except WifiRevealError as error:
        _handle_wifi_error(error)
