import espnow
import network


def _is_broadcast(mac):
    for byte in mac:
        if byte != 0xFF:
            return False
    return True


# ESP-NOW sender (hand/glove board).
# Create one object and call init() once from main().
class Link:
    def __init__(self):
        self.car_mac = None
        self.channel = 6
        self.espnow = None

    def init(self, car_mac, channel):
        if car_mac is None or len(car_mac) != 6:
            return False
        if channel < 1 or channel > 13:
            return False

        self.car_mac = bytes(car_mac)
        self.channel = channel

        try:
            sta = network.WLAN(network.STA_IF)
            ap = network.WLAN(network.AP_IF)

            # Start from a known state (WiFi survives soft resets).
            sta.active(False)
            ap.active(False)
            sta.active(True)
            sta.config(channel=channel)
            pm_none = getattr(sta, 'PM_NONE', None)
            if pm_none is not None:
                try:
                    sta.config(pm=pm_none)
                except (OSError, ValueError, TypeError):
                    pass

            self.espnow = espnow.ESPNow()
            self.espnow.active(True)
            try:
                # ESP-NOW requires the destination (including broadcast)
                # to be in the peer list.
                self.espnow.add_peer(self.car_mac)
            except OSError as exc:
                if 'ESP_ERR_ESPNOW_EXIST' not in str(exc):
                    raise
        except Exception as exc:
            print('link: ESP-NOW init failed:', exc)
            self.espnow = None
            return False

        if _is_broadcast(self.car_mac):
            print('link: broadcast mode '
                  '(set CAR_MAC to the car STA MAC for unicast)')
        mac_text = ':'.join('%02X' % b for b in self.car_mac)
        print('link: target %s channel %d' % (mac_text, channel))
        return True

    def send(self, data):
        if self.espnow is None:
            return False
        try:
            # sync=False: fire and forget, do not wait for an ACK.
            return self.espnow.send(self.car_mac, data, False)
        except OSError as exc:
            print('link: send failed:', exc)
            return False
