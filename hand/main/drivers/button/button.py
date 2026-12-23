import time
from machine import Pin


# Debounced push button wired between GPIO and GND (internal pull-up).
# Create one object and call init() once:
#
#   reset_btn = Button(config.PIN_RESET_BUTTON, config.BUTTON_DEBOUNCE_MS)
#   reset_btn.init()
#
#   if reset_btn.pressed(): ...   # True once per debounced press
class Button:
    def __init__(self, pin, debounce_ms=200):
        self.pin_num = pin
        self.debounce_ms = debounce_ms
        self.pin = None
        self.was_down = False
        self.last_press_ms = None

    def init(self):
        self.pin = Pin(self.pin_num, Pin.IN, Pin.PULL_UP)
        self.was_down = False
        self.last_press_ms = None

    def is_down(self):
        """True while the button is held down (active LOW)."""
        if self.pin is None:
            return False
        return self.pin.value() == 0

    def pressed(self):
        """One-shot debounced press: True only on the first tick pressed."""
        down = self.is_down()
        now = time.ticks_ms()
        triggered = (
            down and not self.was_down and
            (self.last_press_ms is None or
             time.ticks_diff(now, self.last_press_ms) >= self.debounce_ms)
        )
        if triggered:
            self.last_press_ms = now
        self.was_down = down
        return triggered
