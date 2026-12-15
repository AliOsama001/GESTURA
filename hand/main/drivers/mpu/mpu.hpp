#pragma once

#include <cstdint>

// MPU6050 accelerometer: measures hand tilt.
// Angles come from the accelerometer only (enough for slow hand moves).
//
//   Mpu mpu(PIN_I2C_SDA, PIN_I2C_SCL, MPU6050_ADDR);
//   if (!mpu.init()) { ... }     // hold the hand still during init (~0.5 s)
//
//   every SEND_INTERVAL_MS:
//       if (!mpu.update()) { /* read failed */ }
//       float pitch = mpu.pitch();   // forward/back tilt, degrees
//       float roll  = mpu.roll();    // left/right tilt, degrees
//
// Axis signs depend on how the MPU is mounted in the glove.

class Mpu {
public:
    Mpu(int sda_pin, int scl_pin, int addr);

    // Returns false if the sensor does not answer.
    // Also captures the "flat hand" reference (self-level).
    bool init();

    // Read one sample and update the filtered angles.
    // Returns false if the sensor did not answer; the angles keep
    // their previous values in that case.
    bool update();

    float pitch() const;
    float roll() const;

private:
    bool write_reg(uint8_t reg, uint8_t value);
    bool read_regs(uint8_t reg, uint8_t* out, int len);
    bool read_accel(float* ax, float* ay, float* az);

    int sda_pin_;
    int scl_pin_;
    int addr_;

    float pitch_ = 0.0f;
    float roll_ = 0.0f;
    float pitch_offset_ = 0.0f;
    float roll_offset_ = 0.0f;
};
