import time

import espnow
import network

import config
import protocol


def _wpa2_security():
    """Return the WPA2-PSK security constant across MicroPython versions."""
    for obj in (network, getattr(network, 'WLAN', None)):
        if obj is None:
            continue
        for name in ('SEC_WPA2', 'AUTH_WPA2_PSK'):
            value = getattr(obj, name, None)
            if value is not None:
                return value
    return 3   # WIFI_AUTH_WPA2_PSK


# ESP-NOW receiver + WiFi access point (the AP is used by web mode).
# Create one object and call init() once from main().
class Link:
    def __init__(self):
        self.espnow = None
        self.sta_mac = None
        self.latest = None
        self.has_new = False
        self.ever_received = False
        self.last_packet_ms = 0

    def init(self):
        try:
            sta = network.WLAN(network.STA_IF)
            ap = network.WLAN(network.AP_IF)

            # WiFi survives a soft reset: start from a known state.
            sta.active(False)
            ap.active(False)

            # The AP interface must be enabled before it can be configured.
            ap.active(True)
            security = _wpa2_security() if len(config.WIFI_AP_PASSWORD) >= 8 else 0
            ap.config(
                ssid=config.WIFI_AP_SSID,
                key=config.WIFI_AP_PASSWORD,
                security=security,
                channel=config.WIFI_CHANNEL,
                max_clients=4,
            )

            sta.active(True)
            sta.config(channel=config.WIFI_CHANNEL)
            pm_none = getattr(sta, 'PM_NONE', None)
            if pm_none is not None:
                try:
                    sta.config(pm=pm_none)
                except (OSError, ValueError, TypeError):
                    pass

            self.sta_mac = sta.config('mac')

            self.espnow = espnow.ESPNow()
            self.espnow.active(True)
        except Exception as exc:
            print('link: ESP-NOW/WiFi init failed:', exc)
            self.espnow = None
            return False

        mac_text = ':'.join('%02X' % b for b in self.sta_mac)
        print('link: AP "%s" channel %d, STA MAC %s' % (
            config.WIFI_AP_SSID, config.WIFI_CHANNEL, mac_text))
        return True

    def read(self):
        """Return the newest (left, right) packet, or None."""
        if self.espnow is None:
            return None

        try:
            while True:
                mac, data = self.espnow.irecv(0)
                if mac is None:
                    break
                if len(data) != protocol.CAR_MSG_SIZE:
                    continue
                magic, left, right, _seq = protocol.unpack_msg(data)
                if magic != protocol.CAR_MSG_MAGIC:
                    continue
                self.latest = (left, right)
                self.has_new = True
                self.ever_received = True
                self.last_packet_ms = time.ticks_ms()
        except OSError as exc:
            print('link: recv failed:', exc)

        if not self.has_new:
            return None
        self.has_new = False
        return self.latest

    def connected(self):
        """True if a packet arrived within LINK_TIMEOUT_MS."""
        if not self.ever_received:
            return False
        age = time.ticks_diff(time.ticks_ms(), self.last_packet_ms)
        return age < config.LINK_TIMEOUT_MS
