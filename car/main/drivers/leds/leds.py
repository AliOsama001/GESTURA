from machine import Pin


# Three mode-indicator LEDs: OPTICAL, HAND, WEB.
#
# Create the object, then call init() once:
#
#   mode_leds = ModeLeds(
#       (config.PIN_LED_MODE_OPTICAL,
#        config.PIN_LED_MODE_HAND,
#        config.PIN_LED_MODE_WEB),
#       config.LED_ON_LEVEL,
#   )
#   mode_leds.init()
#
#   mode_leds.show(0)   # OPTICAL on, HAND/WEB off
#   mode_leds.show(1)   # HAND on
#   mode_leds.show(2)   # WEB on
class ModeLeds:
    def __init__(self, pins, on_level=1):
        self.pin_nums = pins
        self.on_level = on_level
        self.off_level = 1 - on_level
        self.pins = []

    def init(self):
        self.pins = [Pin(pin, Pin.OUT) for pin in self.pin_nums]
        self.off()

    def show(self, index):
        """Light the LED for mode index: 0=OPTICAL, 1=HAND, 2=WEB."""
        for i, pin in enumerate(self.pins):
            pin.value(self.on_level if i == index else self.off_level)

    def off(self):
        """Turn all mode LEDs off."""
        for pin in self.pins:
            pin.value(self.off_level)


# Board built-in LED, used by HAND mode as the hand-link indicator.
#
#   builtin_led = BuiltinLed(config.PIN_BUILTIN_LED, config.BUILTIN_LED_ON_LEVEL)
#   builtin_led.init()
#   builtin_led.set(True)    # on
#   builtin_led.off()        # off
class BuiltinLed:
    def __init__(self, pin, on_level=1):
        self.pin_num = pin
        self.on_level = on_level
        self.off_level = 1 - on_level
        self.pin = None

    def init(self):
        self.pin = Pin(self.pin_num, Pin.OUT)
        self.off()

    def set(self, on):
        self.pin.value(self.on_level if on else self.off_level)

    def off(self):
        self.pin.value(self.off_level)
