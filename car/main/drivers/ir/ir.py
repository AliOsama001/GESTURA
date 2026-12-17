from machine import Pin

import config


# IR obstacle sensor (front center, very short range "bumper").
# Create the object, then call init() once:
#
#   ir_front = IrSensor(PIN_IR_FRONT)
#   ir_front.init()
#
#   if ir_front.blocked(): ...
class IrSensor:
    def __init__(self, pin):
        self.pin_num = pin
        self.pin = None

    def init(self):
        self.pin = Pin(self.pin_num, Pin.IN)

    def blocked(self):
        """True when something is right in front of the sensor."""
        return self.pin.value() == config.IR_DETECTED_LEVEL
