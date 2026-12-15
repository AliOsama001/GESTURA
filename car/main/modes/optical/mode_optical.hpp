#pragma once

#include <cstdint>

#include "drivers/ir/ir.hpp"
#include "drivers/lcd/lcd.hpp"
#include "drivers/motors/motors.hpp"
#include "drivers/ultrasonic/ultrasonic.hpp"

// Autonomous obstacle avoidance with proportional steering.
// Left/right motor speeds are computed from the two ultrasonic
// distances; the IR sensor and a "both sides blocked" check trigger
// a reverse + turn escape.

class ModeOptical {
public:
    ModeOptical(Motor& left, Motor& right,
                Ultrasonic& us_left, Ultrasonic& us_right,
                IrSensor& ir, Lcd& lcd);

    void start();
    void update();
    const char* name() const;

private:
    enum class Escape : uint8_t { None, Back, Turn };

    void apply(int left, int right);
    void start_escape();
    void update_escape();
    void show_status(int left, int right);

    Motor& left_;
    Motor& right_;
    Ultrasonic& us_left_;
    Ultrasonic& us_right_;
    IrSensor& ir_;
    Lcd& lcd_;

    int left_cm_ = 400;
    int right_cm_ = 400;
    Escape escape_ = Escape::None;
    int64_t escape_start_us_ = 0;
};
