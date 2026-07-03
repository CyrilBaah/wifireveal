"""Unit tests for the Linux backend — every subprocess/filesystem call is mocked.

NEEDS MANUAL VERIFICATION ON LINUX BEFORE v1 RELEASE: these tests pin down
the parsing logic against *documented* `nmcli` terse output and
NetworkManager connection-file format (see
src/wifireveal/backends/linux.py docstring), not output captured from a
real Linux/NetworkManager installation.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from wifireveal.backends.linux import LinuxBackend
from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    PermissionDeniedError,
    SecurityType,
)

DEV_WIFI_OUTPUT = "yes:Home Network\nno:Office WiFi\nno:Open Cafe\n"
DEV_WIFI_NONE_ACTIVE = "no:Home Network\nno:Office WiFi\n"

CONNECTION_SHOW_OUTPUT = (
    "Home Network:11111111-1111-1111-1111-111111111111:802-11-wireless\n"
    "Office WiFi:22222222-2222-2222-2222-222222222222:802-11-wireless\n"
    "Open Cafe:33333333-3333-3333-3333-333333333333:802-11-wireless\n"
    "Wired connection 1:44444444-4444-4444-4444-444444444444:802-3-ethernet\n"
)

HOME_DETAIL_WITH_SECRETS = (
    "802-11-wireless.ssid:Home Network\n"
    "802-11-wireless-security.key-mgmt:wpa-psk\n"
    "802-11-wireless-security.psk:hunter2\n"
)
HOME_DETAIL_NO_SECRETS = (
    "802-11-wireless.ssid:Home Network\n802-11-wireless-security.key-mgmt:wpa-psk\n"
)
OFFICE_DETAIL_WITH_SECRETS = (
    "802-11-wireless.ssid:Office WiFi\n802-11-wireless-security.key-mgmt:wpa-eap\n"
)
OPEN_DETAIL_WITH_SECRETS = "802-11-wireless.ssid:Open Cafe\n802-11-wireless-security.key-mgmt:\n"


def _completed(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def _uuid_of(args: list[str]) -> str:
    return args[-1]


class TestGetCurrentSsid:
    def test_connected(self):
        backend = LinuxBackend()
        with patch("wifireveal.backends.linux.subprocess.run") as run:
            run.return_value = _completed(stdout=DEV_WIFI_OUTPUT)
            assert backend.get_current_ssid() == "Home Network"

    def test_not_connected(self):
        backend = LinuxBackend()
        with patch("wifireveal.backends.linux.subprocess.run") as run:
            run.return_value = _completed(stdout=DEV_WIFI_NONE_ACTIVE)
            assert backend.get_current_ssid() is None

    def test_nmcli_missing(self):
        backend = LinuxBackend()
        with patch("wifireveal.backends.linux.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(BackendUnavailableError):
                backend.get_current_ssid()

    def test_permission_denied(self):
        backend = LinuxBackend()
        with patch("wifireveal.backends.linux.subprocess.run") as run:
            run.return_value = _completed(returncode=1, stderr="Error: Insufficient privileges.\n")
            with pytest.raises(PermissionDeniedError):
                backend.get_current_ssid()

    def test_hung_subprocess_raises_permission_denied(self):
        backend = LinuxBackend()
        with patch(
            "wifireveal.backends.linux.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="nmcli", timeout=15),
        ):
            with pytest.raises(PermissionDeniedError):
                backend.get_current_ssid()


class TestListSavedNetworks:
    def test_success_filters_to_wifi_only(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            uuid = _uuid_of(args)
            if uuid == "11111111-1111-1111-1111-111111111111":
                return _completed(stdout=HOME_DETAIL_NO_SECRETS)
            if uuid == "22222222-2222-2222-2222-222222222222":
                return _completed(stdout=OFFICE_DETAIL_WITH_SECRETS)
            if uuid == "33333333-3333-3333-3333-333333333333":
                return _completed(stdout=OPEN_DETAIL_WITH_SECRETS)
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            names = backend.list_saved_networks()

        assert names == ["Home Network", "Office WiFi", "Open Cafe"]

    def test_malformed_output(self):
        backend = LinuxBackend()
        with patch("wifireveal.backends.linux.subprocess.run") as run:
            run.return_value = _completed(returncode=1, stderr="Error: unknown internal failure\n")
            with pytest.raises(MalformedBackendOutputError):
                backend.list_saved_networks()


class TestFindProfiles:
    def test_not_found_returns_empty_list(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            return _completed(stdout=HOME_DETAIL_WITH_SECRETS)

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Nonexistent Network")
        assert profiles == []

    def test_success_personal_network(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            uuid = _uuid_of(args)
            assert "--show-secrets" in args
            if uuid == "11111111-1111-1111-1111-111111111111":
                return _completed(stdout=HOME_DETAIL_WITH_SECRETS)
            if uuid == "22222222-2222-2222-2222-222222222222":
                return _completed(stdout=OFFICE_DETAIL_WITH_SECRETS)
            if uuid == "33333333-3333-3333-3333-333333333333":
                return _completed(stdout=OPEN_DETAIL_WITH_SECRETS)
            raise AssertionError(f"unexpected call: {args}")

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Home Network")

        assert len(profiles) == 1
        assert profiles[0].password == "hunter2"
        assert profiles[0].security_type == SecurityType.WPA_PERSONAL
        assert profiles[0].profile_id == "11111111-1111-1111-1111-111111111111"

    def test_enterprise_network_has_no_password(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            uuid = _uuid_of(args)
            if uuid == "22222222-2222-2222-2222-222222222222":
                return _completed(stdout=OFFICE_DETAIL_WITH_SECRETS)
            return _completed(stdout=HOME_DETAIL_WITH_SECRETS)

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Office WiFi")

        assert len(profiles) == 1
        assert profiles[0].password is None
        assert profiles[0].security_type == SecurityType.WPA_ENTERPRISE

    def test_open_network_has_no_password(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            uuid = _uuid_of(args)
            if uuid == "33333333-3333-3333-3333-333333333333":
                return _completed(stdout=OPEN_DETAIL_WITH_SECRETS)
            return _completed(stdout=HOME_DETAIL_WITH_SECRETS)

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            profiles = backend.find_profiles("Open Cafe")

        assert len(profiles) == 1
        assert profiles[0].password is None
        assert profiles[0].security_type == SecurityType.OPEN

    def test_permission_denied(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            return _completed(returncode=1, stderr="Error: Insufficient privileges.\n")

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            with pytest.raises(PermissionDeniedError):
                backend.find_profiles("Home Network")

    def test_malformed_output(self):
        backend = LinuxBackend()

        def side_effect(args, **kwargs):
            if args[-2:] == ["connection", "show"]:
                return _completed(stdout=CONNECTION_SHOW_OUTPUT)
            return _completed(returncode=1, stderr="Error: unknown internal failure\n")

        with patch("wifireveal.backends.linux.subprocess.run", side_effect=side_effect):
            with pytest.raises(MalformedBackendOutputError):
                backend.find_profiles("Home Network")


class TestConnectionFileFallback:
    """Covers the fallback path used when the `nmcli` binary is missing entirely."""

    def _write_connection_file(
        self, directory: Path, name: str, ssid: str, key_mgmt: str, psk: str | None
    ) -> None:
        lines = [
            "[connection]",
            f"id={name}",
            "type=wifi",
            "",
            "[wifi]",
            f"ssid={ssid}",
            "",
            "[wifi-security]",
            f"key-mgmt={key_mgmt}",
        ]
        if psk is not None:
            lines.append(f"psk={psk}")
        directory.joinpath(f"{name}.nmconnection").write_text("\n".join(lines) + "\n")

    def test_falls_back_to_connection_files_when_nmcli_missing(self, tmp_path):
        backend = LinuxBackend()
        self._write_connection_file(tmp_path, "Home Network", "Home Network", "wpa-psk", "hunter2")

        with (
            patch("wifireveal.backends.linux.subprocess.run", side_effect=FileNotFoundError),
            patch("wifireveal.backends.linux._CONNECTIONS_DIR", tmp_path),
        ):
            profiles = backend.find_profiles("Home Network")

        assert len(profiles) == 1
        assert profiles[0].password == "hunter2"
        assert profiles[0].security_type == SecurityType.WPA_PERSONAL

    def test_connection_files_permission_denied(self, tmp_path):
        backend = LinuxBackend()
        self._write_connection_file(tmp_path, "Home Network", "Home Network", "wpa-psk", "hunter2")

        with (
            patch("wifireveal.backends.linux.subprocess.run", side_effect=FileNotFoundError),
            patch("wifireveal.backends.linux._CONNECTIONS_DIR", tmp_path),
            patch.object(Path, "read_text", side_effect=PermissionError),
        ):
            with pytest.raises(PermissionDeniedError):
                backend.find_profiles("Home Network")

    def test_connections_dir_missing_raises_backend_unavailable(self):
        backend = LinuxBackend()
        with (
            patch("wifireveal.backends.linux.subprocess.run", side_effect=FileNotFoundError),
            patch(
                "wifireveal.backends.linux._CONNECTIONS_DIR", Path("/nonexistent/path/for/tests")
            ),
        ):
            with pytest.raises(BackendUnavailableError):
                backend.find_profiles("Home Network")
