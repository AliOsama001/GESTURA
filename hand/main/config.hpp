#pragma once

// =====================================================
//  Hand board (ESP32 #2) — all pins in one place
// =====================================================

// ---- MPU6050 over I2C ----
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;
constexpr int MPU6050_ADDR = 0x68;

// ---- Behaviour ----
constexpr float ANGLE_DEADZONE_DEG = 8.0f;    // ignore small tilts
constexpr float MAX_TILT_DEG       = 45.0f;   // 45 deg = full speed
constexpr int   SEND_INTERVAL_MS   = 20;      // 50 packets per second
