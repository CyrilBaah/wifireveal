"""Linux backend: reads WiFi credentials via `nmcli` (NetworkManager), with a
connection-file parsing fallback when `nmcli` itself is unavailable.

NEEDS MANUAL VERIFICATION ON LINUX BEFORE v1 RELEASE. This module is
implemented against documented `nmcli` terse-output behavior (`man nmcli`,
NetworkManager docs), not exercised against a real Linux/NetworkManager
installation — this development environment is macOS. Unit tests in
tests/unit/backends/test_linux.py mock every subprocess/filesystem call and
pin down the exact output format this module expects; run the
quickstart.md scenarios on Linux (ideally more than one distro/NetworkManager
version) and adjust the parsing here if real output differs (see T040).

Current-SSID detection uses `nmcli -t -f active,ssid dev wifi`. Saved-network
enumeration uses `nmcli -t -f NAME,UUID,TYPE connection show`, filtered to
WiFi connections; each candidate's SSID/security/password is read with
`nmcli -t --show-secrets -f 802-11-wireless.ssid,802-11-wireless-security.key-mgmt,
802-11-wireless-security.psk connection show <uuid>`.
The fallback path (used only when the `nmcli` binary itself is missing)
parses `/etc/NetworkManager/system-connections/*` directly, which requires
root to read the files — per research.md, this converges on the same
permission-error UX as the primary path when access is denied.
"""

from __future__ import annotations

import configparser
import subprocess
from pathlib import Path

from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    NetworkProfile,
    PermissionDeniedError,
    SecurityType,
)

_TIMEOUT_SECONDS = 15
_WIFI_TYPES = {"802-11-wireless", "wifi"}
_CONNECTIONS_DIR = Path("/etc/NetworkManager/system-connections")


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(args=args, returncode=127, stdout="", stderr="")
    except subprocess.TimeoutExpired as exc:
        raise PermissionDeniedError(
            "Timed out waiting for nmcli — a polkit authorization prompt may be pending."
        ) from exc


def _nmcli_missing(proc: subprocess.CompletedProcess[str]) -> bool:
    return proc.returncode == 127 and not proc.stdout and not proc.stderr


def _is_permission_error(combined_output: str) -> bool:
    lowered = combined_output.lower()
    return (
        "insufficient privileges" in lowered
        or "not authorized" in lowered
        or "permission denied" in lowered
    )


def _unescape_field(value: str) -> str:
    return value.replace("\\:", ":").replace("\\\\", "\\")


def _split_terse_line(line: str, field_count: int) -> list[str]:
    """Split one `nmcli -t` line into `field_count` fields, respecting `\\:` escapes."""
    fields: list[str] = []
    current = ""
    i = 0
    while i < len(line):
        char = line[i]
        if char == "\\" and i + 1 < len(line):
            current += line[i : i + 2]
            i += 2
            continue
        if char == ":" and len(fields) < field_count - 1:
            fields.append(_unescape_field(current))
            current = ""
            i += 1
            continue
        current += char
        i += 1
    fields.append(_unescape_field(current))
    return fields


def _security_type_from_key_mgmt(key_mgmt: str) -> SecurityType:
    lowered = key_mgmt.lower()
    if not lowered:
        return SecurityType.OPEN
    if "eap" in lowered:
        return SecurityType.WPA_ENTERPRISE
    if "psk" in lowered or "wep" in lowered:
        return SecurityType.WPA_PERSONAL
    return SecurityType.UNKNOWN


class LinuxBackend:
    """WifiBackend implementation for Linux, backed by `nmcli` (with a file-parsing fallback)."""

    def get_current_ssid(self) -> str | None:
        proc = _run(["nmcli", "-t", "-f", "active,ssid", "dev", "wifi"])
        if _nmcli_missing(proc):
            raise BackendUnavailableError("nmcli")
        if proc.returncode != 0:
            if _is_permission_error(proc.stdout + proc.stderr):
                raise PermissionDeniedError(
                    "Re-run with sudo, or add your user to the netdev group."
                )
            raise MalformedBackendOutputError(proc.stderr.strip() or "nmcli dev wifi failed")

        for line in proc.stdout.splitlines():
            if not line:
                continue
            active, ssid = _split_terse_line(line, 2)
            if active == "yes":
                return ssid or None
        return None

    def list_saved_networks(self) -> list[str]:
        return [profile.ssid for profile in self._enumerate_wifi_connections(fetch_secrets=False)]

    def find_profiles(self, ssid: str) -> list[NetworkProfile]:
        connections = self._enumerate_wifi_connections(fetch_secrets=True)
        return [profile for profile in connections if profile.ssid == ssid]

    def _enumerate_wifi_connections(self, *, fetch_secrets: bool) -> list[NetworkProfile]:
        proc = _run(["nmcli", "-t", "-f", "NAME,UUID,TYPE", "connection", "show"])
        if _nmcli_missing(proc):
            return self._enumerate_from_connection_files(fetch_secrets=fetch_secrets)
        if proc.returncode != 0:
            if _is_permission_error(proc.stdout + proc.stderr):
                raise PermissionDeniedError(
                    "Re-run with sudo, or add your user to the netdev group."
                )
            raise MalformedBackendOutputError(proc.stderr.strip() or "nmcli connection show failed")

        profiles: list[NetworkProfile] = []
        for line in proc.stdout.splitlines():
            if not line:
                continue
            _name, uuid, conn_type = _split_terse_line(line, 3)
            if conn_type not in _WIFI_TYPES:
                continue
            profile = self._show_connection(uuid, fetch_secrets=fetch_secrets)
            if profile is not None:
                profiles.append(profile)
        return profiles

    def _show_connection(self, uuid: str, *, fetch_secrets: bool) -> NetworkProfile | None:
        fields = "802-11-wireless.ssid,802-11-wireless-security.key-mgmt"
        args = ["nmcli", "-t"]
        if fetch_secrets:
            args.append("--show-secrets")
            fields += ",802-11-wireless-security.psk"
        args += ["-f", fields, "connection", "show", uuid]

        proc = _run(args)
        if proc.returncode != 0:
            combined = proc.stdout + proc.stderr
            if _is_permission_error(combined):
                raise PermissionDeniedError(
                    "Re-run with sudo, or add your user to the netdev group."
                )
            if "unknown connection" in combined.lower():
                return None
            raise MalformedBackendOutputError(
                combined.strip() or f"nmcli connection show {uuid} failed"
            )

        values: dict[str, str] = {}
        for line in proc.stdout.splitlines():
            if not line or ":" not in line:
                continue
            key, _, value = line.partition(":")
            values[key] = _unescape_field(value)

        ssid = values.get("802-11-wireless.ssid")
        if not ssid:
            raise MalformedBackendOutputError(
                f"No SSID field in nmcli output for connection {uuid}"
            )

        key_mgmt = values.get("802-11-wireless-security.key-mgmt", "")
        security_type = _security_type_from_key_mgmt(key_mgmt)
        password = values.get("802-11-wireless-security.psk") or None
        if security_type == SecurityType.WPA_ENTERPRISE:
            password = None

        return NetworkProfile(
            ssid=ssid, password=password, security_type=security_type, profile_id=uuid
        )

    def _enumerate_from_connection_files(self, *, fetch_secrets: bool) -> list[NetworkProfile]:
        if not _CONNECTIONS_DIR.is_dir():
            raise BackendUnavailableError("nmcli")

        profiles: list[NetworkProfile] = []
        for path in sorted(_CONNECTIONS_DIR.iterdir()):
            if not path.is_file():
                continue
            try:
                text = path.read_text()
            except PermissionError as exc:
                raise PermissionDeniedError(
                    "Re-run with sudo to read NetworkManager connection files directly."
                ) from exc

            parser = configparser.ConfigParser(strict=False)
            try:
                parser.read_string(text)
            except configparser.Error as exc:
                raise MalformedBackendOutputError(f"Could not parse {path}: {exc}") from exc

            if not parser.has_section("wifi") or not parser.has_option("wifi", "ssid"):
                continue
            ssid = parser.get("wifi", "ssid")
            key_mgmt = parser.get("wifi-security", "key-mgmt", fallback="")
            security_type = _security_type_from_key_mgmt(key_mgmt)
            password = None
            if fetch_secrets and security_type != SecurityType.WPA_ENTERPRISE:
                password = parser.get("wifi-security", "psk", fallback=None)
            profiles.append(
                NetworkProfile(
                    ssid=ssid,
                    password=password,
                    security_type=security_type,
                    profile_id=str(path),
                )
            )
        return profiles
