# Drive the car with the newest CarMsg received over ESP-NOW.
# If no packet arrives for LINK_TIMEOUT_MS, the motors stop.
class ModeHand:
    def __init__(self, left, right, link):
        self.left = left
        self.right = right
        self.link = link
        self.link_ok = False

    def start(self):
        self._apply(0, 0)
        self.link_ok = False

        # Drop any packet that arrived before the mode was selected.
        while self.link.read() is not None:
            pass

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

        # Safety timeout: glove off, out of range, or battery empty.
        if self.link_ok and not self.link.connected():
            self._apply(0, 0)
            self.link_ok = False

    def name(self):
        return "HAND"

    def _apply(self, left, right):
        self.left.set_speed(left)
        self.right.set_speed(right)
