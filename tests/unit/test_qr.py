"""Unit tests for the WIFI: URI encoding — personal, enterprise, and open cases."""

from __future__ import annotations

from wifireveal.models import NetworkProfile, SecurityType
from wifireveal.qr import encode_wifi_uri


class TestEncodeWifiUri:
    def test_personal_network(self):
        profile = NetworkProfile(
            ssid="Home Network",
            password="hunter2",
            security_type=SecurityType.WPA_PERSONAL,
            profile_id="p1",
        )
        assert encode_wifi_uri(profile) == "WIFI:S:Home Network;T:WPA;P:hunter2;;"

    def test_enterprise_network_has_no_password(self):
        profile = NetworkProfile(
            ssid="Office WiFi",
            password=None,
            security_type=SecurityType.WPA_ENTERPRISE,
            profile_id="p2",
        )
        assert encode_wifi_uri(profile) == "WIFI:S:Office WiFi;T:WPA;P:;;"

    def test_open_network(self):
        profile = NetworkProfile(
            ssid="Open Cafe",
            password=None,
            security_type=SecurityType.OPEN,
            profile_id="p3",
        )
        assert encode_wifi_uri(profile) == "WIFI:S:Open Cafe;T:nopass;P:;;"

    def test_open_network_ignores_stray_password(self):
        profile = NetworkProfile(
            ssid="Open Cafe",
            password="should-not-appear",
            security_type=SecurityType.OPEN,
            profile_id="p4",
        )
        assert encode_wifi_uri(profile) == "WIFI:S:Open Cafe;T:nopass;P:;;"

    def test_special_characters_are_escaped(self):
        profile = NetworkProfile(
            ssid='Weird;SSID,"With\\Chars:Here',
            password="pa;ss,word",
            security_type=SecurityType.WPA_PERSONAL,
            profile_id="p5",
        )
        encoded = encode_wifi_uri(profile)
        assert encoded == 'WIFI:S:Weird\\;SSID\\,\\"With\\\\Chars\\:Here;T:WPA;P:pa\\;ss\\,word;;'
