import time
from machine import Pin

import config

MAX_RANGE_CM = 400      # HC-SR04 practical limit
ECHO_TIMEOUT_US = 60000  # 60 ms: no echo = no response

# Shared by all Ultrasonic objects: keeps US_READ_GAP_MS between
# triggers so two sensors never hear each other's burst.
_last_trigger_us = None


# HC-SR04 ultrasonic sensor.
# Create one object per sensor and call init() once:
#
#   us_left = Ultrasonic(PIN_US_LEFT_TRIG, PIN_US_LEFT_ECHO)
#   us_right = Ultrasonic(PIN_US_RIGHT_TRIG, PIN_US_RIGHT_ECHO)
#
#   us_left.init()
#   us_right.init()
#
#   cm = us_left.read_cm()
class Ultrasonic:
    def __init__(self, trig_pin, echo_pin):
        self.trig_pin = trig_pin
        self.echo_pin = echo_pin
        self.trig = None
        self.echo = None

    def init(self):
        self.trig = Pin(self.trig_pin, Pin.OUT, value=0)
        self.echo = Pin(self.echo_pin, Pin.IN)

    def read_cm(self):
        """Distance in centimeters (capped at 400 cm), -1 if no response."""
        global _last_trigger_us

        if _last_trigger_us is not None:
            elapsed = time.ticks_diff(time.ticks_us(), _last_trigger_us)
            wait_us = config.US_READ_GAP_MS * 1000 - elapsed
            if wait_us > 0:
                time.sleep_ms((wait_us + 999) // 1000)

        # 10 us trigger pulse.
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        _last_trigger_us = time.ticks_us()

        # Wait for the echo pulse to start.
        start = time.ticks_us()
        while self.echo.value() == 0:
            if time.ticks_diff(time.ticks_us(), start) > ECHO_TIMEOUT_US:
                return -1
        rise = time.ticks_us()

        # Wait for it to end.
        while self.echo.value() == 1:
            if time.ticks_diff(time.ticks_us(), rise) > ECHO_TIMEOUT_US:
                return -1
        fall = time.ticks_us()

        # Sound: 58 us per cm for the round trip.
        cm = time.ticks_diff(fall, rise) // 58
        if cm > MAX_RANGE_CM:
            cm = MAX_RANGE_CM
        if cm < 0:
            cm = 0
        return cm
