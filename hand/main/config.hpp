#pragma once

#include <cstdint>

// =====================================================
//  Hand board (ESP32 #2) — all pins in one place
// =====================================================

// ---- MPU6050 over I2C ----
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;
constexpr int MPU6050_ADDR = 0x68;

// ---- WiFi / ESP-NOW ----
constexpr int WIFI_CHANNEL = 6;

// Car STA MAC address. Broadcast by default so the link works without
// any configuration; replace with the MAC the car prints at boot for
// a targeted (unicast) link.
constexpr uint8_t CAR_MAC[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

// ---- Behaviour ----
constexpr float ANGLE_DEADZONE_DEG = 8.0f;    // ignore small tilts
constexpr float MAX_TILT_DEG       = 45.0f;   // 45 deg = full speed
constexpr int   SEND_INTERVAL_MS   = 20;      // 50 packets per second

// Direction signs. If the car drives the wrong way, flip one of these:
//   tilt forward but car reverses  -> PITCH_SIGN = -1
//   tilt right but car turns left  -> ROLL_SIGN  = -1
constexpr float PITCH_SIGN = 1.0f;
constexpr float ROLL_SIGN  = 1.0f;
