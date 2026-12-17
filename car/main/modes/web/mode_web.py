# Drive the car with the newest command from the browser.
# If no command arrives for LINK_TIMEOUT_MS, the motors stop.
class ModeWeb:
    def __init__(self, left, right, server, lcd):
        self.left = left
        self.right = right
        self.server = server
        self.lcd = lcd
        self.browser_ok = False

    def start(self):
        self._apply(0, 0)
        self.browser_ok = False

        # Drop commands that arrived before the mode was selected.
        while self.server.read() is not None:
            pass

        self.lcd.print(1, "192.168.4.1")

    def update(self):
        cmd = self.server.read()
        if cmd is not None:
            self._apply(cmd[0], cmd[1])
            if not self.browser_ok:
                self.browser_ok = True
                self.lcd.print(1, "192.168.4.1")

        # Safety timeout: browser closed, phone asleep, or WiFi lost.
        if self.browser_ok and not self.server.connected():
            self._apply(0, 0)
            self.browser_ok = False
            self.lcd.print(1, "NO BROWSER")

    def name(self):
        return "WEB"

    def _apply(self, left, right):
        self.left.set_speed(left)
        self.right.set_speed(right)
