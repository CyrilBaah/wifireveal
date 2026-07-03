"""Unit tests for the macOS backend — every subprocess call is mocked."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from wifireveal.backends.macos import MacOSBackend
from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    PermissionDeniedError,
    SecurityType,
)

DUMP_KEYCHAIN_OUTPUT = """\
keychain: "/Users/user/Library/Keychains/login.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>="AirPort network password"
    "acct"<blob>="Home Network"
    "svce"<blob>="AirPort network password"
keychain: "/Users/user/Library/Keychains/login.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>="AirPort network password"
    "acct"<blob>="Office WiFi"
    "svce"<blob>="AirPort network password"
keychain: "/Users/user/Library/Keychains/login.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>="Some Other Service"
    "acct"<blob>="not-a-wifi-network"
    "svce"<blob>="Some Other Service"
"""

DUMP_KEYCHAIN_DUPLICATE_SSID = """\
keychain: "/Users/user/Library/Keychains/login.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>="AirPort network password"
    "acct"<blob>="Duplicate SSID"
    "svce"<blob>="AirPort network password"
keychain: "/Users/user/Library/Keychains/other.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>="AirPort network password"
    "acct"<blob>="Duplicate SSID"
    "svce"<blob>="AirPort network password"
"""


def _completed(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class TestGetCurrentSsid:
    def test_connected(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(stdout="Current Wi-Fi Network: Home Network\n")
            assert backend.get_current_ssid() == "Home Network"

    def test_not_connected(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(
                stdout="You are not associated with an AirPort network.\n"
            )
            assert backend.get_current_ssid() is None

    def test_tool_missing(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(BackendUnavailableError):
                backend.get_current_ssid()

    def test_hung_subprocess_raises_permission_denied(self):
        backend = MacOSBackend()
        with patch(
            "wifireveal.backends.macos.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="networksetup", timeout=15),
        ):
            with pytest.raises(PermissionDeniedError):
                backend.get_current_ssid()


class TestListSavedNetworks:
    def test_success_lists_names_only_and_dedupes(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            names = backend.list_saved_networks()
        assert names == ["Home Network", "Office WiFi"]
        assert "not-a-wifi-network" not in names

    def test_permission_denied(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(
                returncode=45,
                stderr="security: SecKeychainSearchCopyNext: User interaction is not allowed.",
            )
            with pytest.raises(PermissionDeniedError):
                backend.list_saved_networks()

    def test_malformed_output(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(
                returncode=1, stderr="security: unexpected internal error"
            )
            with pytest.raises(MalformedBackendOutputError):
                backend.list_saved_networks()


class TestFindProfiles:
    def test_not_found_returns_empty_list(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run") as run:
            run.return_value = _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            profiles = backend.find_profiles("Nonexistent Network")
        assert profiles == []

    def test_success_single_match(self):
        backend = MacOSBackend()

        def side_effect(args, **kwargs):
            if args[:2] == ["security", "dump-keychain"]:
                return _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            if args[:2] == ["security", "find-generic-password"]:
                return _completed(stdout="hunter2\n")
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.macos.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Home Network")

        assert len(profiles) == 1
        assert profiles[0].ssid == "Home Network"
        assert profiles[0].password == "hunter2"
        assert profiles[0].security_type == SecurityType.WPA_PERSONAL

    def test_open_network_has_no_password(self):
        backend = MacOSBackend()

        def side_effect(args, **kwargs):
            if args[:2] == ["security", "dump-keychain"]:
                return _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            if args[:2] == ["security", "find-generic-password"]:
                return _completed(stdout="\n")
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.macos.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Home Network")

        assert len(profiles) == 1
        assert profiles[0].password is None
        assert profiles[0].security_type == SecurityType.OPEN

    def test_ambiguous_duplicate_ssid_returns_multiple_profiles(self):
        backend = MacOSBackend()

        def side_effect(args, **kwargs):
            if args[:2] == ["security", "dump-keychain"]:
                return _completed(stdout=DUMP_KEYCHAIN_DUPLICATE_SSID)
            if args[:2] == ["security", "find-generic-password"]:
                return _completed(stdout="password-for-duplicate\n")
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.macos.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Duplicate SSID")

        assert len(profiles) == 2
        assert {p.profile_id for p in profiles} == {
            "/Users/user/Library/Keychains/login.keychain-db",
            "/Users/user/Library/Keychains/other.keychain-db",
        }

    def test_permission_denied_on_password_fetch(self):
        backend = MacOSBackend()

        def side_effect(args, **kwargs):
            if args[:2] == ["security", "dump-keychain"]:
                return _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            if args[:2] == ["security", "find-generic-password"]:
                return _completed(returncode=128, stderr="security: User canceled.")
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.macos.subprocess.run", side_effect=side_effect):
            with pytest.raises(PermissionDeniedError):
                backend.find_profiles("Home Network")

    def test_malformed_output_on_password_fetch(self):
        backend = MacOSBackend()

        def side_effect(args, **kwargs):
            if args[:2] == ["security", "dump-keychain"]:
                return _completed(stdout=DUMP_KEYCHAIN_OUTPUT)
            if args[:2] == ["security", "find-generic-password"]:
                return _completed(returncode=1, stderr="security: unexpected internal error")
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.macos.subprocess.run", side_effect=side_effect):
            with pytest.raises(MalformedBackendOutputError):
                backend.find_profiles("Home Network")

    def test_tool_missing(self):
        backend = MacOSBackend()
        with patch("wifireveal.backends.macos.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(BackendUnavailableError):
                backend.find_profiles("Home Network")
