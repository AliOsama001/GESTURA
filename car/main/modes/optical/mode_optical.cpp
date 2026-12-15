#include "mode_optical.hpp"

#include <cmath>
#include <cstdio>

#include "config.hpp"

#include "esp_timer.h"

namespace {

int clamp_int(int value, int lo, int hi) {
    if (value < lo) return lo;
    if (value > hi) return hi;
    return value;
}

}  // namespace

ModeOptical::ModeOptical(Motor& left, Motor& right,
                         Ultrasonic& us_left, Ultrasonic& us_right,
                         IrSensor& ir, Lcd& lcd)
    : left_(left),
      right_(right),
      us_left_(us_left),
      us_right_(us_right),
      ir_(ir),
      lcd_(lcd) {}

void ModeOptical::start() {
    apply(0, 0);
    escape_ = Escape::None;
    lcd_.print(1, "");
}

void ModeOptical::update() {
    // 1. An escape phase is running: let it finish.
    if (escape_ != Escape::None) {
        update_escape();
        return;
    }

    // 2. IR bumper: fastest reaction, checked before the slow reads.
    if (ir_.blocked()) {
        start_escape();
        return;
    }

    // 3. Distance to each side.
    left_cm_ = us_left_.read_cm();
    right_cm_ = us_right_.read_cm();

    if (left_cm_ < 0 || right_cm_ < 0) {
        apply(0, 0);
        lcd_.print(1, "SENSOR ERR");
        return;
    }

    // 4. Both sides blocked: reverse + turn to get unstuck.
    if (left_cm_ <= OBSTACLE_STOP_CM && right_cm_ <= OBSTACLE_STOP_CM) {
        start_escape();
        return;
    }

    // 5. Proportional steering.
    int nearest = left_cm_ < right_cm_ ? left_cm_ : right_cm_;

    int base = 0;
    if (nearest > OBSTACLE_STOP_CM) {
        base = DEFAULT_SPEED * (nearest - OBSTACLE_STOP_CM)
                              / (OBSTACLE_SLOW_CM - OBSTACLE_STOP_CM);
        if (base > DEFAULT_SPEED) {
            base = DEFAULT_SPEED;
        }
    }

    float steer = OBSTACLE_STEER_GAIN * (right_cm_ - left_cm_);
    if (steer > OBSTACLE_STEER_MAX) {
        steer = OBSTACLE_STEER_MAX;
    } else if (steer < -OBSTACLE_STEER_MAX) {
        steer = -OBSTACLE_STEER_MAX;
    }

    int left = clamp_int((int)std::lroundf(base + steer), -100, 100);
    int right = clamp_int((int)std::lroundf(base - steer), -100, 100);

    apply(left, right);
    show_status(left, right);
}

const char* ModeOptical::name() const {
    return "OPTICAL";
}

void ModeOptical::apply(int left, int right) {
    left_.set_speed(left);
    right_.set_speed(right);
}

void ModeOptical::start_escape() {
    escape_ = Escape::Back;
    escape_start_us_ = esp_timer_get_time();
    apply(-DEFAULT_SPEED, -DEFAULT_SPEED);
    lcd_.print(1, "ESCAPE BACK");
}

void ModeOptical::update_escape() {
    int64_t elapsed_ms = (esp_timer_get_time() - escape_start_us_) / 1000;

    if (escape_ == Escape::Back) {
        if (elapsed_ms < ESCAPE_BACK_MS) {
            return;
        }
        escape_ = Escape::Turn;
        escape_start_us_ = esp_timer_get_time();
        apply(DEFAULT_SPEED, -DEFAULT_SPEED);
        lcd_.print(1, "ESCAPE TURN");
        return;
    }

    // Escape::Turn
    if (elapsed_ms < ESCAPE_TURN_MS) {
        return;
    }
    escape_ = Escape::None;
    apply(0, 0);
}

void ModeOptical::show_status(int left, int right) {
    char buf[17];
    std::snprintf(buf, sizeof(buf), "L%d R%d %d/%d",
                  left_cm_, right_cm_, left, right);
    lcd_.print(1, buf);
}
