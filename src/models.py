"""Shared data types and exception hierarchy for wifireveal.

These are in-memory value types that flow from a backend module, through the
CLI layer, to output formatting for a single invocation. Nothing here is ever
persisted to disk (see data-model.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class SecurityType(str, Enum):
    """WiFi security type as reported by the host OS."""

    OPEN = "OPEN"
    WPA_PERSONAL = "WPA_PERSONAL"
    WPA_ENTERPRISE = "WPA_ENTERPRISE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class NetworkProfile:
    """One saved WiFi credential entry as reported by the host OS."""

    ssid: str
    password: str | None
    security_type: SecurityType
    profile_id: str


class WifiRevealError(Exception):
    """Base class for every predictable failure mode this tool raises."""


class NetworkNotFoundError(WifiRevealError):
    """Zero saved profiles matched the requested SSID."""

    def __init__(self, ssid: str | None = None) -> None:
        self.ssid = ssid
        super().__init__(
            f"No saved network found for SSID {ssid!r}" if ssid else "No saved network found"
        )


class AmbiguousNetworkError(WifiRevealError):
    """More than one saved profile matched the requested SSID."""

    def __init__(self, candidates: list[NetworkProfile]) -> None:
        self.candidates = candidates
        super().__init__(f"{len(candidates)} saved profiles matched the request")


class PermissionDeniedError(WifiRevealError):
    """The OS denied access to the credential store for this user."""

    def __init__(self, hint: str | None = None) -> None:
        self.hint = hint
        super().__init__(hint or "Permission denied by the OS credential store")


class UnsupportedPlatformError(WifiRevealError):
    """`platform.system()` didn't match macOS/Windows/Linux."""

    def __init__(self, platform_name: str) -> None:
        self.platform_name = platform_name
        super().__init__(f"Unsupported platform: {platform_name}")


class BackendUnavailableError(WifiRevealError):
    """The underlying OS utility (security/netsh/nmcli) is not available."""

    def __init__(self, tool_name: str) -> None:
        self.tool_name = tool_name
        super().__init__(f"Required tool not available: {tool_name}")


class MalformedBackendOutputError(WifiRevealError):
    """The OS utility's output didn't parse as expected."""

    def __init__(self, context: str) -> None:
        self.context = context
        super().__init__(f"Could not parse backend output: {context}")
