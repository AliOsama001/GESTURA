#include "mpu.hpp"

#include <cmath>

#include "driver/i2c.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {

constexpr uint32_t I2C_FREQ_HZ = 400000;

// MPU6050 registers
constexpr uint8_t REG_CONFIG       = 0x1A;
constexpr uint8_t REG_ACCEL_CONFIG = 0x1C;
constexpr uint8_t REG_ACCEL_XOUT_H = 0x3B;
constexpr uint8_t REG_PWR_MGMT_1   = 0x6B;

constexpr float ACCEL_SCALE  = 16384.0f;  // LSB per g at +/-2g
constexpr float RAD_TO_DEG   = 57.29578f;
constexpr float FILTER_ALPHA = 0.8f;      // low-pass: 0..1, higher = smoother

constexpr int CALIBRATION_SAMPLES    = 50;
constexpr int CALIBRATION_DELAY_MS   = 10;

float raw_pitch_deg(float ax, float ay, float az) {
    return atan2f(-ax, sqrtf(ay * ay + az * az)) * RAD_TO_DEG;
}

float raw_roll_deg(float ay, float az) {
    return atan2f(ay, az) * RAD_TO_DEG;
}

}  // namespace

Mpu::Mpu(int sda_pin, int scl_pin, int addr)
    : sda_pin_(sda_pin), scl_pin_(scl_pin), addr_(addr) {}

bool Mpu::init() {
    i2c_config_t cfg = {};
    cfg.mode = I2C_MODE_MASTER;
    cfg.sda_io_num = (gpio_num_t)sda_pin_;
    cfg.scl_io_num = (gpio_num_t)scl_pin_;
    cfg.sda_pullup_en = GPIO_PULLUP_ENABLE;
    cfg.scl_pullup_en = GPIO_PULLUP_ENABLE;
    cfg.master.clk_speed = I2C_FREQ_HZ;
    i2c_param_config(I2C_NUM_0, &cfg);
    i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0);

    vTaskDelay(pdMS_TO_TICKS(50));   // sensor power-up

    if (!write_reg(REG_PWR_MGMT_1, 0x00)) return false;   // wake up
    vTaskDelay(pdMS_TO_TICKS(50));
    write_reg(REG_CONFIG, 0x03);        // 44 Hz filter: less noise
    write_reg(REG_ACCEL_CONFIG, 0x00);  // +/-2g

    float ax, ay, az;
    if (!read_accel(&ax, &ay, &az)) return false;

    // Self-level: average ~0.5 s of readings and treat that as neutral.
    float pitch_sum = 0.0f;
    float roll_sum = 0.0f;
    int count = 0;
    for (int i = 0; i < CALIBRATION_SAMPLES; i++) {
        if (read_accel(&ax, &ay, &az)) {
            pitch_sum += raw_pitch_deg(ax, ay, az);
            roll_sum += raw_roll_deg(ay, az);
            count++;
        }
        vTaskDelay(pdMS_TO_TICKS(CALIBRATION_DELAY_MS));
    }
    if (count == 0) return false;

    pitch_offset_ = pitch_sum / count;
    roll_offset_ = roll_sum / count;
    pitch_ = 0.0f;
    roll_ = 0.0f;
    return true;
}

bool Mpu::update() {
    float ax, ay, az;
    if (!read_accel(&ax, &ay, &az)) return false;

    float pitch = raw_pitch_deg(ax, ay, az) - pitch_offset_;
    float roll = raw_roll_deg(ay, az) - roll_offset_;

    // Low-pass filter to remove accelerometer jitter.
    pitch_ = FILTER_ALPHA * pitch_ + (1.0f - FILTER_ALPHA) * pitch;
    roll_ = FILTER_ALPHA * roll_ + (1.0f - FILTER_ALPHA) * roll;
    return true;
}

float Mpu::pitch() const {
    return pitch_;
}

float Mpu::roll() const {
    return roll_;
}

bool Mpu::write_reg(uint8_t reg, uint8_t value) {
    uint8_t buf[2] = {reg, value};
    esp_err_t err = i2c_master_write_to_device(I2C_NUM_0, (uint16_t)addr_,
                                               buf, 2, pdMS_TO_TICKS(50));
    return err == ESP_OK;
}

bool Mpu::read_regs(uint8_t reg, uint8_t* out, int len) {
    esp_err_t err = i2c_master_write_read_device(I2C_NUM_0, (uint16_t)addr_,
                                                 &reg, 1, out, len,
                                                 pdMS_TO_TICKS(50));
    return err == ESP_OK;
}

bool Mpu::read_accel(float* ax, float* ay, float* az) {
    uint8_t buf[6];
    if (!read_regs(REG_ACCEL_XOUT_H, buf, 6)) {
        return false;
    }

    int16_t raw_x = (int16_t)((buf[0] << 8) | buf[1]);
    int16_t raw_y = (int16_t)((buf[2] << 8) | buf[3]);
    int16_t raw_z = (int16_t)((buf[4] << 8) | buf[5]);

    *ax = raw_x / ACCEL_SCALE;
    *ay = raw_y / ACCEL_SCALE;
    *az = raw_z / ACCEL_SCALE;
    return true;
}
