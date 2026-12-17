import time


# Drive the car with the newest CarMsg received over ESP-NOW.
# If no packet arrives for LINK_TIMEOUT_MS, the motors stop.
class ModeHand:
    def __init__(self, left, right, link, lcd):
        self.left = left
        self.right = right
        self.link = link
        self.lcd = lcd
        self.link_ok = False
        self.last_lcd_ms = None

    def start(self):
        self._apply(0, 0)
        self.link_ok = False
        self.last_lcd_ms = None

        # Drop any packet that arrived before the mode was selected.
        while self.link.read() is not None:
            pass

        self.lcd.print(1, "WAITING...")

    def update(self):
        msg = None
        while True:
            newest = self.link.read()
            if newest is None:
                break
            msg = newest

        if msg is not None:
            self._apply(msg[0], msg[1])
            self.link_ok = True

            # Writing the LCD 50 times per second is slow and unnecessary.
            now = time.ticks_ms()
            if (self.last_lcd_ms is None or
                    time.ticks_diff(now, self.last_lcd_ms) >= 200):
                self.last_lcd_ms = now
                self.lcd.print(1, "L%d R%d" % (msg[0], msg[1]))

        # Safety timeout: glove off, out of range, or battery empty.
        if self.link_ok and not self.link.connected():
            self._apply(0, 0)
            self.link_ok = False
            self.lcd.print(1, "NO LINK")

    def name(self):
        return "HAND"

    def _apply(self, left, right):
        self.left.set_speed(left)
        self.right.set_speed(right)
