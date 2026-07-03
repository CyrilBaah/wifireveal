"""Unit tests for the clipboard module — pyperclip and threading are mocked."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from wifireveal import clipboard


class TestCopy:
    def test_copy_succeeds(self):
        with patch("wifireveal.clipboard.pyperclip") as mock_pyperclip:
            clipboard.copy("hunter2", auto_clear=False)
        mock_pyperclip.copy.assert_called_once_with("hunter2")

    def test_auto_clear_fires_after_delay(self):
        with (
            patch("wifireveal.clipboard.pyperclip") as mock_pyperclip,
            patch("wifireveal.clipboard.threading.Timer") as mock_timer_cls,
        ):
            mock_timer = MagicMock()
            mock_timer_cls.return_value = mock_timer
            mock_pyperclip.paste.return_value = "hunter2"

            clipboard.copy("hunter2", auto_clear=True, clear_delay_seconds=30.0)

            mock_timer_cls.assert_called_once_with(
                30.0, clipboard._clear_if_unchanged, args=("hunter2",)
            )
            assert mock_timer.daemon is True
            mock_timer.start.assert_called_once()

            # Simulate the timer firing.
            clipboard._clear_if_unchanged("hunter2")
            mock_pyperclip.copy.assert_called_with("")

    def test_auto_clear_skips_clipboard_overwritten_by_user(self):
        with patch("wifireveal.clipboard.pyperclip") as mock_pyperclip:
            mock_pyperclip.paste.return_value = "something-else-the-user-copied"
            clipboard._clear_if_unchanged("hunter2")
        mock_pyperclip.copy.assert_not_called()

    def test_no_clear_disables_timer(self):
        with (
            patch("wifireveal.clipboard.pyperclip"),
            patch("wifireveal.clipboard.threading.Timer") as mock_timer_cls,
        ):
            clipboard.copy("hunter2", auto_clear=False)
        mock_timer_cls.assert_not_called()
