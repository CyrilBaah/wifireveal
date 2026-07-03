"""CLI smoke tests: argument parsing, exit codes, output-mode selection.

The backend is mocked at `wifireveal.cli.get_backend` so these tests never
touch a real OS credential store — they only exercise the thin orchestration
layer in cli.py per contracts/cli-interface.md.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from wifireveal.cli import app
from wifireveal.models import (
    BackendUnavailableError,
    MalformedBackendOutputError,
    NetworkProfile,
    PermissionDeniedError,
    SecurityType,
    UnsupportedPlatformError,
)

runner = CliRunner()

HOME = NetworkProfile(
    ssid="Home Network",
    password="hunter2",
    security_type=SecurityType.WPA_PERSONAL,
    profile_id="p1",
)
OPEN_NET = NetworkProfile(
    ssid="Open Cafe", password=None, security_type=SecurityType.OPEN, profile_id="p2"
)
DUP_A = NetworkProfile(
    ssid="Duplicate SSID",
    password="pw-a",
    security_type=SecurityType.WPA_PERSONAL,
    profile_id="dup-a",
)
DUP_B = NetworkProfile(
    ssid="Duplicate SSID",
    password="pw-b",
    security_type=SecurityType.WPA_PERSONAL,
    profile_id="dup-b",
)


def _mock_backend(**overrides) -> MagicMock:
    backend = MagicMock()
    backend.get_current_ssid.return_value = overrides.get("current_ssid", "Home Network")
    backend.find_profiles.return_value = overrides.get("find_profiles", [HOME])
    backend.list_saved_networks.return_value = overrides.get(
        "list_saved_networks", ["Home Network"]
    )
    return backend


def _patched(backend, *, isatty: bool = False):
    return (
        patch("wifireveal.cli.get_backend", return_value=backend),
        patch("wifireveal.cli._is_interactive", return_value=isatty),
    )


class TestNoArgumentFlow:
    def test_success_copies_to_clipboard_and_prints_confirmation(self):
        backend = _mock_backend()
        p1, p2 = _patched(backend)
        with p1, p2, patch("wifireveal.cli.clipboard.copy") as mock_copy:
            result = runner.invoke(app, [])
        assert result.exit_code == 0
        assert "Home Network" in result.stdout
        assert "hunter2" not in result.stdout
        mock_copy.assert_called_once_with("hunter2", auto_clear=True)

    def test_no_clipboard_prints_password_to_stdout(self):
        backend = _mock_backend()
        p1, p2 = _patched(backend)
        with p1, p2, patch("wifireveal.cli.clipboard.copy") as mock_copy:
            result = runner.invoke(app, ["--no-clipboard"])
        assert result.exit_code == 0
        assert result.stdout.strip() == "hunter2"
        mock_copy.assert_not_called()

    def test_no_clear_disables_auto_clear(self):
        backend = _mock_backend()
        p1, p2 = _patched(backend)
        with p1, p2, patch("wifireveal.cli.clipboard.copy") as mock_copy:
            result = runner.invoke(app, ["--no-clear"])
        assert result.exit_code == 0
        mock_copy.assert_called_once_with("hunter2", auto_clear=False)

    def test_not_connected_exits_7(self):
        backend = _mock_backend(current_ssid=None)
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, [])
        assert result.exit_code == 7
        assert (
            "not connected" in result.output.lower()
            or "not currently connected" in result.output.lower()
        )

    def test_ambiguous_current_network_non_interactive_exits_6(self):
        backend = _mock_backend(find_profiles=[DUP_A, DUP_B])
        p1, p2 = _patched(backend, isatty=False)
        with p1, p2:
            result = runner.invoke(app, [])
        assert result.exit_code == 6

    def test_ambiguous_current_network_interactive_shows_picker(self):
        backend = _mock_backend(find_profiles=[DUP_A, DUP_B])
        p1, p2 = _patched(backend, isatty=True)
        with (
            p1,
            p2,
            patch("wifireveal.cli.typer.prompt", return_value=2),
            patch("wifireveal.cli.clipboard.copy") as mock_copy,
        ):
            result = runner.invoke(app, [])
        assert result.exit_code == 0
        mock_copy.assert_called_once_with("pw-b", auto_clear=True)


class TestNamedSsidFlow:
    def test_found(self):
        backend = _mock_backend(find_profiles=[HOME])
        p1, p2 = _patched(backend)
        with p1, p2, patch("wifireveal.cli.clipboard.copy"):
            result = runner.invoke(app, ["Home Network"])
        assert result.exit_code == 0
        backend.get_current_ssid.assert_not_called()

    def test_not_found_exits_1(self):
        backend = _mock_backend(find_profiles=[])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Definitely Not Saved"])
        assert result.exit_code == 1
        assert "no saved network found" in result.output.lower()

    def test_permission_denied_exits_2_with_hint(self):
        backend = _mock_backend()
        backend.find_profiles.side_effect = PermissionDeniedError("Run with sudo.")
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Home Network"])
        assert result.exit_code == 2
        assert "Run with sudo." in result.output

    def test_duplicate_ssid_picker_vs_non_interactive(self):
        backend = _mock_backend(find_profiles=[DUP_A, DUP_B])
        p1, p2 = _patched(backend, isatty=False)
        with p1, p2:
            result = runner.invoke(app, ["Duplicate SSID"])
        assert result.exit_code == 6

    def test_unsupported_platform_exits_3(self):
        with patch("wifireveal.cli.get_backend", side_effect=UnsupportedPlatformError("Plan9")):
            result = runner.invoke(app, ["Home Network"])
        assert result.exit_code == 3

    def test_backend_unavailable_exits_4(self):
        backend = _mock_backend()
        backend.find_profiles.side_effect = BackendUnavailableError("nmcli")
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Home Network"])
        assert result.exit_code == 4

    def test_malformed_output_exits_5(self):
        backend = _mock_backend()
        backend.find_profiles.side_effect = MalformedBackendOutputError("garbage")
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Home Network"])
        assert result.exit_code == 5


class TestListFlow:
    def test_multiple_names_displayed_no_password_present(self):
        backend = _mock_backend(list_saved_networks=["Home Network", "Office WiFi"])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["--list"])
        assert result.exit_code == 0
        assert "Home Network" in result.stdout
        assert "Office WiFi" in result.stdout
        assert "hunter2" not in result.stdout

    def test_empty_list_message(self):
        backend = _mock_backend(list_saved_networks=[])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["--list"])
        assert result.exit_code == 0
        assert "no saved networks" in result.stdout.lower()

    def test_list_with_ssid_is_usage_error(self):
        backend = _mock_backend()
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["--list", "Home Network"])
        assert result.exit_code != 0
        assert result.exit_code == 64


class TestQrFlow:
    def test_renders_qr_for_known_network(self):
        backend = _mock_backend(find_profiles=[HOME])
        p1, p2 = _patched(backend)
        with p1, p2, patch("wifireveal.cli.qr.render_terminal") as mock_render:
            result = runner.invoke(app, ["Home Network", "--qr"])
        assert result.exit_code == 0
        mock_render.assert_called_once()
        assert "WIFI:S:Home Network;T:WPA;P:hunter2;;" == mock_render.call_args[0][0]

    def test_qr_and_json_mutually_exclusive(self):
        backend = _mock_backend()
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Home Network", "--qr", "--json"])
        assert result.exit_code == 64


class TestJsonFlow:
    def test_well_formed_single_object_on_success(self):
        backend = _mock_backend(find_profiles=[HOME])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Home Network", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload == {
            "ssid": "Home Network",
            "password": "hunter2",
            "security_type": "WPA_PERSONAL",
        }

    def test_open_network_password_is_null(self):
        backend = _mock_backend(find_profiles=[OPEN_NET])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Open Cafe", "--json"])
        payload = json.loads(result.stdout)
        assert payload["password"] is None

    def test_not_found_empty_stdout_correct_exit_code(self):
        backend = _mock_backend(find_profiles=[])
        p1, p2 = _patched(backend)
        with p1, p2:
            result = runner.invoke(app, ["Definitely Not Saved", "--json"])
        assert result.exit_code == 1
        assert result.stdout == ""

    def test_ambiguous_json_mode_never_shows_picker(self):
        backend = _mock_backend(find_profiles=[DUP_A, DUP_B])
        # isatty True to prove --json suppresses the picker even in a TTY session.
        p1, p2 = _patched(backend, isatty=True)
        with p1, p2, patch("wifireveal.cli.typer.prompt") as mock_prompt:
            result = runner.invoke(app, ["Duplicate SSID", "--json"])
        assert result.exit_code == 6
        assert result.stdout == ""
        mock_prompt.assert_not_called()
