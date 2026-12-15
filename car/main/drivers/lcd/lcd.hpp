#pragma once

#include <cstdint>

// 16x2 character LCD with a PCF8574 I2C backpack (0x27 or 0x3F).
//
//   Lcd lcd(PIN_I2C_SDA, PIN_I2C_SCL, LCD_I2C_ADDR);
//   lcd.init();
//   lcd.print(0, "MODE: OPTICAL");
//   lcd.print(1, "L: 23cm R: 45cm");

class Lcd {
public:
    Lcd(int sda_pin, int scl_pin, int addr);

    void init();

    // row: 0 or 1. Text longer than the line is cut;
    // the rest of the line is padded with spaces.
    void print(int row, const char* text);

    void clear();

private:
    void i2c_write(uint8_t value);
    void write4(uint8_t nibble, bool rs);
    void send(uint8_t value, bool rs);
    void command(uint8_t value);
    void data(uint8_t value);

    int sda_pin_;
    int scl_pin_;
    int addr_;
};
