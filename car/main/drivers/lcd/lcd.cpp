#include "lcd.hpp"

#include "config.hpp"

#include "driver/i2c.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {

constexpr uint32_t I2C_FREQ_HZ = 100000;

// PCF8574 backpack bit mapping: P0=RS, P1=RW, P2=EN, P3=backlight,
// P4..P7 = D4..D7. RW is never set (write only).
constexpr uint8_t BIT_RS = 0x01;
constexpr uint8_t BIT_EN = 0x04;
constexpr uint8_t BIT_BL = 0x08;

}  // namespace

Lcd::Lcd(int sda_pin, int scl_pin, int addr)
    : sda_pin_(sda_pin), scl_pin_(scl_pin), addr_(addr) {}

void Lcd::init() {
    i2c_config_t cfg = {};
    cfg.mode = I2C_MODE_MASTER;
    cfg.sda_io_num = (gpio_num_t)sda_pin_;
    cfg.scl_io_num = (gpio_num_t)scl_pin_;
    cfg.sda_pullup_en = GPIO_PULLUP_ENABLE;
    cfg.scl_pullup_en = GPIO_PULLUP_ENABLE;
    cfg.master.clk_speed = I2C_FREQ_HZ;
    i2c_param_config(I2C_NUM_0, &cfg);
    i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0);

    vTaskDelay(pdMS_TO_TICKS(50));   // LCD power-up time

    // Fixed 4-bit init sequence from the HD44780 datasheet.
    write4(0x30, false);
    vTaskDelay(pdMS_TO_TICKS(5));
    write4(0x30, false);
    vTaskDelay(pdMS_TO_TICKS(5));
    write4(0x30, false);
    vTaskDelay(pdMS_TO_TICKS(1));
    write4(0x20, false);             // switch to 4-bit mode
    vTaskDelay(pdMS_TO_TICKS(1));

    command(0x28);   // 4-bit, 2 lines, 5x8 font
    command(0x0C);   // display on, cursor off
    command(0x06);   // cursor moves right
    clear();
}

void Lcd::print(int row, const char* text) {
    if (row < 0) row = 0;
    if (row >= LCD_ROWS) row = LCD_ROWS - 1;

    // DDRAM: line 1 starts at 0x00, line 2 at 0x40.
    command(row == 0 ? 0x80 : 0xC0);

    int len = 0;
    while (text[len] != '\0' && len < LCD_COLS) {
        data((uint8_t)text[len]);
        len++;
    }
    while (len < LCD_COLS) {         // wipe old characters
        data(' ');
        len++;
    }
}

void Lcd::clear() {
    command(0x01);
}

void Lcd::i2c_write(uint8_t value) {
    i2c_master_write_to_device(I2C_NUM_0, (uint16_t)addr_, &value, 1,
                               pdMS_TO_TICKS(50));
}

void Lcd::write4(uint8_t nibble, bool rs) {
    uint8_t value = (nibble & 0xF0) | BIT_BL;
    if (rs) value |= BIT_RS;

    i2c_write(value | BIT_EN);   // EN high
    esp_rom_delay_us(50);
    i2c_write(value);            // EN low: data latched
    esp_rom_delay_us(50);
}

void Lcd::send(uint8_t value, bool rs) {
    write4(value & 0xF0, rs);            // high nibble first
    write4((uint8_t)(value << 4) & 0xF0, rs);
}

void Lcd::command(uint8_t value) {
    send(value, false);
    vTaskDelay(pdMS_TO_TICKS(2));   // commands need up to ~1.5 ms
}

void Lcd::data(uint8_t value) {
    send(value, true);
    esp_rom_delay_us(50);
}
