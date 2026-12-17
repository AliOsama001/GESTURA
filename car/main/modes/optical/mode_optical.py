import time

import config


def _clamp(value, lo, hi):
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def _lround(value):
    """Round half away from zero, like C lroundf()."""
    if value >= 0:
        return int(value + 0.5)
    return -int(-value + 0.5)


# Autonomous obstacle avoidance with proportional steering.
# Left/right motor speeds are computed from the two ultrasonic
# distances; the IR sensor and a "both sides blocked" check trigger
# a reverse + turn escape.
class ModeOptical:
    def __init__(self, left, right, us_left, us_right, ir, lcd):
        self.left = left
        self.right = right
        self.us_left = us_left
        self.us_right = us_right
        self.ir = ir
        self.lcd = lcd

        self.left_cm = 400
        self.right_cm = 400
        self.escape = None   # None, 'back' or 'turn'
        self.escape_start_ms = 0

    def start(self):
        self._apply(0, 0)
        self.escape = None
        self.lcd.print(1, "")

    def update(self):
        # 1. An escape phase is running: let it finish.
        if self.escape is not None:
            self._update_escape()
            return

        # 2. IR bumper: fastest reaction, checked before the slow reads.
        if self.ir.blocked():
            self._start_escape()
            return

        # 3. Distance to each side.
        self.left_cm = self.us_left.read_cm()
        self.right_cm = self.us_right.read_cm()

        if self.left_cm < 0 or self.right_cm < 0:
            self._apply(0, 0)
            self.lcd.print(1, "SENSOR ERR")
            return

        # 4. Both sides blocked: reverse + turn to get unstuck.
        if (self.left_cm <= config.OBSTACLE_STOP_CM and
                self.right_cm <= config.OBSTACLE_STOP_CM):
            self._start_escape()
            return

        # 5. Proportional steering.
        nearest = self.left_cm if self.left_cm < self.right_cm else self.right_cm

        base = 0
        if nearest > config.OBSTACLE_STOP_CM:
            base = (config.DEFAULT_SPEED *
                    (nearest - config.OBSTACLE_STOP_CM) //
                    (config.OBSTACLE_SLOW_CM - config.OBSTACLE_STOP_CM))
            if base > config.DEFAULT_SPEED:
                base = config.DEFAULT_SPEED

        steer = config.OBSTACLE_STEER_GAIN * (self.right_cm - self.left_cm)
        if steer > config.OBSTACLE_STEER_MAX:
            steer = config.OBSTACLE_STEER_MAX
        elif steer < -config.OBSTACLE_STEER_MAX:
            steer = -config.OBSTACLE_STEER_MAX

        left = _clamp(_lround(base + steer), -100, 100)
        right = _clamp(_lround(base - steer), -100, 100)

        self._apply(left, right)
        self._show_status(left, right)

    def name(self):
        return "OPTICAL"

    def _apply(self, left, right):
        self.left.set_speed(left)
        self.right.set_speed(right)

    def _start_escape(self):
        self.escape = 'back'
        self.escape_start_ms = time.ticks_ms()
        self._apply(-config.DEFAULT_SPEED, -config.DEFAULT_SPEED)
        self.lcd.print(1, "ESCAPE BACK")

    def _update_escape(self):
        elapsed_ms = time.ticks_diff(time.ticks_ms(), self.escape_start_ms)

        if self.escape == 'back':
            if elapsed_ms < config.ESCAPE_BACK_MS:
                return
            self.escape = 'turn'
            self.escape_start_ms = time.ticks_ms()
            self._apply(config.DEFAULT_SPEED, -config.DEFAULT_SPEED)
            self.lcd.print(1, "ESCAPE TURN")
            return

        # 'turn'
        if elapsed_ms < config.ESCAPE_TURN_MS:
            return
        self.escape = None
        self._apply(0, 0)

    def _show_status(self, left, right):
        self.lcd.print(1, "L%d R%d %d/%d" % (
            self.left_cm, self.right_cm, left, right))
