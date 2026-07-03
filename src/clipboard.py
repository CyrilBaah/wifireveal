"""Clipboard integration: copy with an optional delayed auto-clear (FR-003/FR-004).

The auto-clear timer runs on a background thread so the CLI process can still
exit immediately for `--no-clipboard`/`--no-clear` flows, while the default
flow keeps the process alive long enough for the timer to fire (documented in
quickstart.md — the auto-clear only fires if the process is still running
30s later).
"""

from __future__ import annotations

import threading

import pyperclip

DEFAULT_CLEAR_DELAY_SECONDS = 30.0


def copy(
    value: str,
    *,
    auto_clear: bool = True,
    clear_delay_seconds: float = DEFAULT_CLEAR_DELAY_SECONDS,
) -> None:
    """Copy `value` to the clipboard.

    When `auto_clear` is True (the default), schedules the clipboard to be
    cleared after `clear_delay_seconds` — but only if it still holds exactly
    the value this call wrote, so a clipboard the user has since overwritten
    is left alone.
    """
    pyperclip.copy(value)
    if not auto_clear:
        return
    timer = threading.Timer(clear_delay_seconds, _clear_if_unchanged, args=(value,))
    timer.daemon = True
    timer.start()


def _clear_if_unchanged(value: str) -> None:
    if pyperclip.paste() == value:
        pyperclip.copy("")
