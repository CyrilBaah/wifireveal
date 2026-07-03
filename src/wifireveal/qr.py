"""WIFI: URI encoding and terminal-only QR rendering (FR-011/FR-012).

No image file is ever written to disk — `qrcode`'s ASCII renderer prints
directly to stdout.
"""

from __future__ import annotations

import qrcode

from wifireveal.models import NetworkProfile, SecurityType

_SECURITY_TOKENS: dict[SecurityType, str] = {
    SecurityType.OPEN: "nopass",
    SecurityType.WPA_PERSONAL: "WPA",
    SecurityType.WPA_ENTERPRISE: "WPA",
    SecurityType.UNKNOWN: "WPA",
}

_ESCAPE_CHARS = (";", ",", ":", '"')


def _escape(value: str) -> str:
    result = value.replace("\\", "\\\\")
    for char in _ESCAPE_CHARS:
        result = result.replace(char, f"\\{char}")
    return result


def encode_wifi_uri(profile: NetworkProfile) -> str:
    """Encode `profile` as a `WIFI:S:...;T:...;P:...;;` string.

    Enterprise (802.1X) networks can't be fully expressed by this URI scheme
    (no field for EAP identity), so they're encoded with the same `T:WPA`
    token as personal networks on a best-effort basis; their `password` is
    always `None` so `P:` comes out empty either way.
    """
    token = _SECURITY_TOKENS[profile.security_type]
    ssid = _escape(profile.ssid)
    if profile.security_type == SecurityType.OPEN or not profile.password:
        password = ""
    else:
        password = _escape(profile.password)
    return f"WIFI:S:{ssid};T:{token};P:{password};;"


def render_terminal(data: str) -> None:
    """Render `data` as a QR code directly to the terminal (stdout only)."""
    qr = qrcode.QRCode(border=2)
    qr.add_data(data)
    qr.make(fit=True)
    qr.print_ascii(invert=True)
