import time
from machine import I2C, Pin

import config

I2C_FREQ_HZ = 100000

# PCF8574 backpack bit mapping: P0=RS, P1=RW, P2=EN, P3=backlight,
# P4..P7 = D4..D7. RW is never set (write only).
BIT_RS = 0x01
BIT_EN = 0x04
BIT_BL = 0x08


# 16x2 character LCD with a PCF8574 I2C backpack (0x27 or 0x3F).
#
#   lcd = Lcd(PIN_I2C_SDA, PIN_I2C_SCL, LCD_I2C_ADDR)
#   lcd.init()
#   lcd.print(0, "MODE: OPTICAL")
#   lcd.print(1, "L: 23cm R: 45cm")
class Lcd:
    def __init__(self, sda_pin, scl_pin, addr):
        self.sda_pin = sda_pin
        self.scl_pin = scl_pin
        self.addr = addr
        self.i2c = None

    def init(self):
        self.i2c = I2C(
            0,
            sda=Pin(self.sda_pin),
            scl=Pin(self.scl_pin),
            freq=I2C_FREQ_HZ,
        )

        time.sleep_ms(50)   # LCD power-up time

        # Fixed 4-bit init sequence from the HD44780 datasheet.
        self._write4(0x30, False)
        time.sleep_ms(5)
        self._write4(0x30, False)
        time.sleep_ms(5)
        self._write4(0x30, False)
        time.sleep_ms(1)
        self._write4(0x20, False)   # switch to 4-bit mode
        time.sleep_ms(1)

        self._command(0x28)   # 4-bit, 2 lines, 5x8 font
        self._command(0x0C)   # display on, cursor off
        self._command(0x06)   # cursor moves right
        self.clear()

    def print(self, row, text):
        """Write one row (0 or 1), cut to 16 chars and space-padded."""
        if row < 0:
            row = 0
        if row >= config.LCD_ROWS:
            row = config.LCD_ROWS - 1

        # DDRAM: line 1 starts at 0x00, line 2 at 0x40.
        self._command(0x80 if row == 0 else 0xC0)

        length = len(text)
        if length > config.LCD_COLS:
            length = config.LCD_COLS
        for i in range(length):
            self._data(ord(text[i]))
        for _ in range(length, config.LCD_COLS):
            self._data(ord(' '))

    def clear(self):
        self._command(0x01)

    def _i2c_write(self, value):
        try:
            self.i2c.writeto(self.addr, bytes([value]))
        except OSError:
            # Match the original firmware: a missing LCD must not stop the car.
            pass

    def _write4(self, nibble, rs):
        value = (nibble & 0xF0) | BIT_BL
        if rs:
            value |= BIT_RS

        self._i2c_write(value | BIT_EN)   # EN high
        time.sleep_us(50)
        self._i2c_write(value)            # EN low: data latched
        time.sleep_us(50)

    def _send(self, value, rs):
        self._write4(value & 0xF0, rs)            # high nibble first
        self._write4((value << 4) & 0xF0, rs)

    def _command(self, value):
        self._send(value, False)
        time.sleep_ms(2)   # commands need up to ~1.5 ms

    def _data(self, value):
        self._send(value, True)
        time.sleep_us(50)
