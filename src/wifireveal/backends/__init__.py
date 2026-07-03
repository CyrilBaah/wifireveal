"""Shared backend interface and platform dispatch.

Backend modules (macos.py/windows.py/linux.py) each implement `WifiBackend`
independently and MUST NOT import one another (Constitution Principle I).
This module is the only place that branches on `platform.system()`.
"""

from __future__ import annotations

import platform
from typing import Protocol

from wifireveal.models import NetworkProfile, UnsupportedPlatformError


class WifiBackend(Protocol):
    """The single interface every OS-specific backend implements."""

    def get_current_ssid(self) -> str | None:
        """Return the SSID of the currently connected network, or None."""
        ...

    def list_saved_networks(self) -> list[str]:
        """Return saved network names only — never password data (FR-006)."""
        ...

    def find_profiles(self, ssid: str) -> list[NetworkProfile]:
        """Return every saved profile matching `ssid` (0, 1, or many)."""
        ...


def get_backend() -> WifiBackend:
    """Select the WifiBackend implementation for the current host OS."""
    system = platform.system()
    if system == "Darwin":
        from wifireveal.backends import macos

        return macos.MacOSBackend()
    if system == "Windows":
        from wifireveal.backends import windows

        return windows.WindowsBackend()
    if system == "Linux":
        from wifireveal.backends import linux

        return linux.LinuxBackend()
    raise UnsupportedPlatformError(system)
