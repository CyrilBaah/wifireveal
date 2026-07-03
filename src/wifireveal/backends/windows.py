"""Windows backend: reads WiFi credentials from the WLAN profile store via `netsh wlan`.

NEEDS MANUAL VERIFICATION ON WINDOWS BEFORE v1 RELEASE. This module is
implemented against documented `netsh wlan` command behavior (Microsoft
docs and community references), not exercised against a real Windows
machine — this development environment is macOS. Unit tests in
tests/unit/backends/test_windows.py mock every subprocess call and pin down
the exact output format this module expects; if real `netsh` output differs
in wording/spacing on a given Windows build, run the quickstart.md scenarios
on Windows and adjust the parsing regexes here accordingly (see T040).

Current-SSID detection uses `netsh wlan show interfaces`. Saved-network
enumeration uses `netsh wlan show profiles`, and each candidate profile is
inspected individually with `netsh wlan show profile name="<name>" key=clear`
to read its SSID, authentication type, and (if present) cleartext key.
"""

from __future__ import annotations

import re
import subprocess

from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    NetworkProfile,
    PermissionDeniedError,
    SecurityType,
)

_TIMEOUT_SECONDS = 15

_PROFILE_NAME_RE = re.compile(r"^\s*All User Profile\s*:\s*(.+?)\s*$", re.MULTILINE)
_INTERFACE_SSID_RE = re.compile(r"^\s*SSID\s*:\s*(.+?)\s*$", re.MULTILINE)
_STATE_RE = re.compile(r"^\s*State\s*:\s*(.+?)\s*$", re.MULTILINE)
_PROFILE_SSID_NAME_RE = re.compile(r'^\s*SSID name\s*:\s*"?(.+?)"?\s*$', re.MULTILINE)
_AUTHENTICATION_RE = re.compile(r"^\s*Authentication\s*:\s*(.+?)\s*$", re.MULTILINE)
_KEY_CONTENT_RE = re.compile(r"^\s*Key Content\s*:\s*(.+?)\s*$", re.MULTILINE)


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        raise BackendUnavailableError(args[0]) from exc
    except subprocess.TimeoutExpired as exc:
        raise PermissionDeniedError(
            "Timed out waiting for netsh — an elevation prompt may be pending."
        ) from exc


def _is_permission_error(combined_output: str) -> bool:
    lowered = combined_output.lower()
    return (
        "access is denied" in lowered
        or "requires elevation" in lowered
        or "administrator" in lowered
    )


def _security_type_from_authentication(authentication: str) -> SecurityType:
    lowered = authentication.lower()
    if "open" in lowered:
        return SecurityType.OPEN
    if "enterprise" in lowered:
        return SecurityType.WPA_ENTERPRISE
    if "wpa" in lowered or "wep" in lowered or "personal" in lowered:
        return SecurityType.WPA_PERSONAL
    return SecurityType.UNKNOWN


class WindowsBackend:
    """WifiBackend implementation for Windows, backed by `netsh wlan`."""

    def get_current_ssid(self) -> str | None:
        proc = _run(["netsh", "wlan", "show", "interfaces"])
        combined = proc.stdout + proc.stderr
        if proc.returncode != 0:
            if _is_permission_error(combined):
                raise PermissionDeniedError(
                    "Re-run from an elevated (Administrator) command prompt."
                )
            if "no wireless interface" in combined.lower():
                return None
            raise MalformedBackendOutputError(
                combined.strip() or "netsh wlan show interfaces failed"
            )

        state_match = _STATE_RE.search(proc.stdout)
        if state_match and state_match.group(1).strip().lower() != "connected":
            return None
        ssid_match = _INTERFACE_SSID_RE.search(proc.stdout)
        if ssid_match:
            return ssid_match.group(1)
        return None

    def list_saved_networks(self) -> list[str]:
        proc = _run(["netsh", "wlan", "show", "profiles"])
        combined = proc.stdout + proc.stderr
        if proc.returncode != 0:
            if _is_permission_error(combined):
                raise PermissionDeniedError(
                    "Re-run from an elevated (Administrator) command prompt."
                )
            raise MalformedBackendOutputError(combined.strip() or "netsh wlan show profiles failed")
        return _PROFILE_NAME_RE.findall(proc.stdout)

    def find_profiles(self, ssid: str) -> list[NetworkProfile]:
        profile_names = self.list_saved_networks()
        profiles: list[NetworkProfile] = []
        for profile_name in profile_names:
            detail = self._show_profile(profile_name)
            if detail is None:
                continue
            profile_ssid, security_type, password = detail
            if profile_ssid == ssid:
                profiles.append(
                    NetworkProfile(
                        ssid=ssid,
                        password=password,
                        security_type=security_type,
                        profile_id=profile_name,
                    )
                )
        return profiles

    def _show_profile(self, profile_name: str) -> tuple[str, SecurityType, str | None] | None:
        proc = _run(["netsh", "wlan", "show", "profile", f"name={profile_name}", "key=clear"])
        combined = proc.stdout + proc.stderr
        if proc.returncode != 0:
            if _is_permission_error(combined):
                raise PermissionDeniedError(
                    "Re-run from an elevated (Administrator) command prompt."
                )
            if "is not found" in combined.lower():
                return None
            raise MalformedBackendOutputError(
                combined.strip() or f"netsh wlan show profile {profile_name!r} failed"
            )

        ssid_match = _PROFILE_SSID_NAME_RE.search(proc.stdout)
        if not ssid_match:
            raise MalformedBackendOutputError(
                f"Could not find SSID name in profile output for {profile_name!r}"
            )
        profile_ssid = ssid_match.group(1)

        auth_match = _AUTHENTICATION_RE.search(proc.stdout)
        security_type = (
            _security_type_from_authentication(auth_match.group(1))
            if auth_match
            else SecurityType.UNKNOWN
        )

        key_match = _KEY_CONTENT_RE.search(proc.stdout)
        password = key_match.group(1) if key_match else None

        return profile_ssid, security_type, password
