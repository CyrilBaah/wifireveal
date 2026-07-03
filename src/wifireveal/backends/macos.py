"""macOS backend: reads WiFi credentials from the login Keychain via `security`.

Current-SSID detection uses `networksetup -getairportnetwork`. Saved-network
enumeration and password retrieval use `security dump-keychain` (attributes
only, never decrypts) to find candidate "AirPort network password" items,
followed by one `security find-generic-password -w` call per candidate to
fetch its password. This two-step design is what lets a single SSID resolve
to more than one profile (data-model.md Identity/uniqueness) when the
keychain holds duplicate entries across keychains.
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

_AIRPORT_SERVICE = "AirPort network password"
_TIMEOUT_SECONDS = 15
_PERMISSION_HINT = (
    "Grant Keychain Access in System Settings, or re-run after unlocking your login keychain."
)

_KEYCHAIN_RE = re.compile(r'^keychain:\s*"(?P<path>.*)"\s*$')
_ACCT_RE = re.compile(r'^\s*"acct"<blob>=(?:"(?P<value>.*)"|0x[0-9A-Fa-f]+\s*"(?P<value2>.*)")\s*$')
_SVCE_RE = re.compile(r'^\s*"svce"<blob>=(?:"(?P<value>.*)"|0x[0-9A-Fa-f]+\s*"(?P<value2>.*)")\s*$')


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
            "Timed out waiting for Keychain access — a permission prompt may be pending."
        ) from exc


def _is_permission_error(stderr: str, returncode: int) -> bool:
    lowered = stderr.lower()
    return (
        returncode in (-128, 128, 45)
        or "user interaction is not allowed" in lowered
        or "the user name or passphrase you entered is not correct" in lowered
        or "auth" in lowered
        and "fail" in lowered
    )


def _is_not_found_error(stderr: str) -> bool:
    lowered = stderr.lower()
    return "could not be found" in lowered or "the specified item could not be found" in lowered


class MacOSBackend:
    """WifiBackend implementation for macOS, backed by `security`/`networksetup`."""

    def get_current_ssid(self) -> str | None:
        proc = _run(["networksetup", "-getairportnetwork", "en0"])
        output = proc.stdout.strip()
        if not output:
            return None
        if "you are not associated with an airport network" in output.lower():
            return None
        match = re.match(r"^Current Wi-Fi Network:\s*(.+)$", output)
        if match:
            return match.group(1)
        return None

    def list_saved_networks(self) -> list[str]:
        entries = self._enumerate_airport_items()
        seen: set[str] = set()
        names: list[str] = []
        for _keychain_path, ssid in entries:
            if ssid not in seen:
                seen.add(ssid)
                names.append(ssid)
        return names

    def find_profiles(self, ssid: str) -> list[NetworkProfile]:
        entries = self._enumerate_airport_items()
        matches = [keychain_path for keychain_path, entry_ssid in entries if entry_ssid == ssid]
        profiles: list[NetworkProfile] = []
        for keychain_path in matches:
            password = self._fetch_password(ssid, keychain_path)
            security_type = SecurityType.WPA_PERSONAL if password else SecurityType.OPEN
            profiles.append(
                NetworkProfile(
                    ssid=ssid,
                    password=password or None,
                    security_type=security_type,
                    profile_id=keychain_path,
                )
            )
        return profiles

    def _enumerate_airport_items(self) -> list[tuple[str, str]]:
        proc = _run(["security", "dump-keychain"])
        if proc.returncode != 0:
            if _is_permission_error(proc.stderr, proc.returncode):
                raise PermissionDeniedError(_PERMISSION_HINT)
            raise MalformedBackendOutputError(
                proc.stderr.strip() or "security dump-keychain failed"
            )

        entries: list[tuple[str, str]] = []
        current_keychain: str | None = None
        current_acct: str | None = None
        current_svce: str | None = None

        def _flush() -> None:
            if (
                current_keychain is not None
                and current_svce == _AIRPORT_SERVICE
                and current_acct is not None
            ):
                entries.append((current_keychain, current_acct))

        for line in proc.stdout.splitlines():
            keychain_match = _KEYCHAIN_RE.match(line)
            if keychain_match:
                _flush()
                current_keychain = keychain_match.group("path")
                current_acct = None
                current_svce = None
                continue
            acct_match = _ACCT_RE.match(line)
            if acct_match:
                current_acct = acct_match.group("value") or acct_match.group("value2")
                continue
            svce_match = _SVCE_RE.match(line)
            if svce_match:
                current_svce = svce_match.group("value") or svce_match.group("value2")
                continue
        _flush()
        return entries

    def _fetch_password(self, ssid: str, keychain_path: str) -> str:
        proc = _run(
            [
                "security",
                "find-generic-password",
                "-D",
                _AIRPORT_SERVICE,
                "-a",
                ssid,
                "-w",
                keychain_path,
            ]
        )
        if proc.returncode != 0:
            if _is_not_found_error(proc.stderr):
                return ""
            if _is_permission_error(proc.stderr, proc.returncode):
                raise PermissionDeniedError(_PERMISSION_HINT)
            raise MalformedBackendOutputError(
                proc.stderr.strip() or "security find-generic-password failed"
            )
        return proc.stdout.strip()
