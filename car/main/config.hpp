#pragma once

// =====================================================
//  Car board (ESP32 #1) — all pins in one place
// =====================================================

// ---- L298N motor driver (left pair / right pair) ----
// All six motor pins are on the LEFT header of the DevKit V1
// (the EN/VIN side, USB connector at the bottom).
constexpr int PIN_MOTOR_L_EN  = 32;   // ENB  (PWM)
constexpr int PIN_MOTOR_L_IN1 = 33;   // 
constexpr int PIN_MOTOR_L_IN2 = 25;   // 
constexpr int PIN_MOTOR_R_EN  = 14;   // ENA (PWM)
constexpr int PIN_MOTOR_R_IN1 = 27;
constexpr int PIN_MOTOR_R_IN2 = 26;

// ---- Ultrasonic HC-SR04: front-left + front-right, angled outward ----
// All sensor pins are on the RIGHT header (the 3V3/D23 side).
// (ECHO needs 5V -> 3.3V divider)
constexpr int PIN_US_LEFT_TRIG  = 19;
constexpr int PIN_US_LEFT_ECHO  = 16;
constexpr int PIN_US_RIGHT_TRIG = 18;
constexpr int PIN_US_RIGHT_ECHO = 17;

// ---- IR sensor: front center, very short range "bumper" ----
constexpr int PIN_IR_FRONT = 23;
constexpr int IR_DETECTED_LEVEL = 0;   // most modules go LOW on detection

// ---- LCD 16x2 over I2C (0x3F if 0x27 shows nothing) ----
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;
constexpr int LCD_I2C_ADDR = 0x27;
constexpr int LCD_COLS = 16;
constexpr int LCD_ROWS = 2;

// ---- Mode button (to GND, internal pull-up) ----
constexpr int PIN_MODE_BUTTON = 13;

// ---- WiFi AP (web mode) + ESP-NOW ----
constexpr char WIFI_AP_SSID[] = "Car-01";
constexpr char WIFI_AP_PASSWORD[] = "12345678";
constexpr int WIFI_CHANNEL = 6;

// ---- Behaviour ----
constexpr int MOTOR_PWM_FREQ_HZ = 1000;   // L298N is happy at 1 kHz
constexpr int DEFAULT_SPEED     = 60;     // percent, 0..100
constexpr int OBSTACLE_STOP_CM  = 20;     // optical: emergency distance
constexpr int OBSTACLE_SLOW_CM  = 60;     // optical: start slowing here
constexpr float OBSTACLE_STEER_GAIN = 0.8f;  // speed % per cm difference
constexpr int OBSTACLE_STEER_MAX    = 50;    // steering cap
constexpr int ESCAPE_BACK_MS    = 300;    // optical: reverse phase
constexpr int ESCAPE_TURN_MS    = 400;    // optical: spin phase
constexpr int US_READ_GAP_MS    = 60;     // read sensors one at a time (no crosstalk)
constexpr int LINK_TIMEOUT_MS   = 500;    // hand mode: stop if no packet
constexpr int BUTTON_DEBOUNCE_MS = 200;
