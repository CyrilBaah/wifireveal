"""Unit tests for the Windows backend — every subprocess call is mocked.

NEEDS MANUAL VERIFICATION ON WINDOWS BEFORE v1 RELEASE: these tests pin down
the parsing logic against *documented* `netsh wlan` output (see
src/wifireveal/backends/windows.py docstring), not output captured from a
real Windows machine.
"""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from wifireveal.backends.windows import WindowsBackend
from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    PermissionDeniedError,
    SecurityType,
)

SHOW_INTERFACES_CONNECTED = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Wireless Network Adapter
    GUID                   : 00000000-0000-0000-0000-000000000000
    Physical address       : 00:00:00:00:00:00
    State                  : connected
    SSID                   : Home Network
    BSSID                  : 00:00:00:00:00:00
    Network type           : Infrastructure
    Radio type             : 802.11ac
    Authentication         : WPA2-Personal
    Cipher                 : CCMP
    Connection mode        : Auto Connect
    Channel                : 44
    Profile                : Home Network
"""

SHOW_INTERFACES_DISCONNECTED = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Wireless Network Adapter
    GUID                   : 00000000-0000-0000-0000-000000000000
    Physical address       : 00:00:00:00:00:00
    State                  : disconnected
"""

SHOW_PROFILES = """
Profiles on interface Wi-Fi:

Group policy profiles (read only)
----------------------------------
    <None>

User profiles
--------------
    All User Profile     : Home Network
    All User Profile     : Office WiFi
    All User Profile     : Open Cafe
"""

SHOW_PROFILE_HOME = """
Profile Home Network on interface Wi-Fi:
=======================================================================

Applied: All User Profile

Profile information
--------------------
    Version                : 1
    Type                   : Wireless LAN
    Name                   : Home Network
    Control options        :
        Connection mode    : Connect automatically

Connectivity settings
----------------------
    Number of SSIDs        : 1
    SSID name               : "Home Network"
    Network type            : Infrastructure
    Radio type              : [ Any Radio Type ]

Security settings
-------------------
    Authentication          : WPA2-Personal
    Cipher                   : CCMP
    Security key             : Present
    Key Content              : hunter2
"""

SHOW_PROFILE_OPEN = """
Profile Open Cafe on interface Wi-Fi:
=======================================================================

Connectivity settings
----------------------
    SSID name               : "Open Cafe"

Security settings
-------------------
    Authentication          : Open
    Cipher                   : None
    Security key             : Absent
"""

SHOW_PROFILE_ENTERPRISE = """
Profile Office WiFi on interface Wi-Fi:
=======================================================================

Connectivity settings
----------------------
    SSID name               : "Office WiFi"

Security settings
-------------------
    Authentication          : WPA2-Enterprise
    Cipher                   : CCMP
"""


def _completed(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class TestGetCurrentSsid:
    def test_connected(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(stdout=SHOW_INTERFACES_CONNECTED)
            assert backend.get_current_ssid() == "Home Network"

    def test_disconnected(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(stdout=SHOW_INTERFACES_DISCONNECTED)
            assert backend.get_current_ssid() is None

    def test_no_wireless_interface(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(
                returncode=1, stdout="There is no wireless interface on the system.\n"
            )
            assert backend.get_current_ssid() is None

    def test_tool_missing(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(BackendUnavailableError):
                backend.get_current_ssid()

    def test_hung_subprocess_raises_permission_denied(self):
        backend = WindowsBackend()
        with patch(
            "wifireveal.backends.windows.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="netsh", timeout=15),
        ):
            with pytest.raises(PermissionDeniedError):
                backend.get_current_ssid()


class TestListSavedNetworks:
    def test_success(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(stdout=SHOW_PROFILES)
            names = backend.list_saved_networks()
        assert names == ["Home Network", "Office WiFi", "Open Cafe"]

    def test_permission_denied(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(returncode=1, stderr="Access is denied.\n")
            with pytest.raises(PermissionDeniedError):
                backend.list_saved_networks()

    def test_malformed_output(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run") as run:
            run.return_value = _completed(returncode=1, stderr="Unexpected netsh failure.\n")
            with pytest.raises(MalformedBackendOutputError):
                backend.list_saved_networks()


class TestFindProfiles:
    def test_not_found_returns_empty_list(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[:3] == ["netsh", "wlan", "show"] and args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            if args[3] == "profile":
                name_arg = args[4]
                if name_arg == "name=Home Network":
                    return _completed(stdout=SHOW_PROFILE_HOME)
                if name_arg == "name=Office WiFi":
                    return _completed(stdout=SHOW_PROFILE_ENTERPRISE)
                if name_arg == "name=Open Cafe":
                    return _completed(stdout=SHOW_PROFILE_OPEN)
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Nonexistent Network")
        assert profiles == []

    def test_success_personal_network(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            if args[4] == "name=Home Network":
                return _completed(stdout=SHOW_PROFILE_HOME)
            return _completed(stdout=SHOW_PROFILE_OPEN)

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Home Network")

        assert len(profiles) == 1
        assert profiles[0].password == "hunter2"
        assert profiles[0].security_type == SecurityType.WPA_PERSONAL
        assert profiles[0].profile_id == "Home Network"

    def test_open_network_has_no_password(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            if args[4] == "name=Open Cafe":
                return _completed(stdout=SHOW_PROFILE_OPEN)
            return _completed(stdout=SHOW_PROFILE_HOME)

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Open Cafe")

        assert len(profiles) == 1
        assert profiles[0].password is None
        assert profiles[0].security_type == SecurityType.OPEN

    def test_enterprise_network_has_no_password(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            if args[4] == "name=Office WiFi":
                return _completed(stdout=SHOW_PROFILE_ENTERPRISE)
            return _completed(stdout=SHOW_PROFILE_HOME)

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Office WiFi")

        assert len(profiles) == 1
        assert profiles[0].password is None
        assert profiles[0].security_type == SecurityType.WPA_ENTERPRISE

    def test_permission_denied(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            return _completed(returncode=1, stderr="Access is denied.\n")

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            with pytest.raises(PermissionDeniedError):
                backend.find_profiles("Home Network")

    def test_malformed_output(self):
        backend = WindowsBackend()

        def side_effect(args, **kwargs):
            if args[3] == "profiles":
                return _completed(stdout=SHOW_PROFILES)
            return _completed(stdout="Garbage output with no SSID name field.\n")

        with patch("wifireveal.backends.windows.subprocess.run", side_effect=side_effect):
            with pytest.raises(MalformedBackendOutputError):
                backend.find_profiles("Home Network")

    def test_tool_missing(self):
        backend = WindowsBackend()
        with patch("wifireveal.backends.windows.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(BackendUnavailableError):
                backend.find_profiles("Home Network")
