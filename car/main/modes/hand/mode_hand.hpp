#pragma once

#include "drivers/lcd/lcd.hpp"
#include "drivers/motors/motors.hpp"
#include "net/link/link.hpp"

#include "freertos/FreeRTOS.h"

// Drive the car with the newest CarMsg received over ESP-NOW.
// If no packet arrives for LINK_TIMEOUT_MS, the motors stop.

class ModeHand {
public:
    ModeHand(Motor& left, Motor& right, Link& link, Lcd& lcd);

    void start();
    void update();
    const char* name() const;

private:
    void apply(int left, int right);

    Motor& left_;
    Motor& right_;
    Link& link_;
    Lcd& lcd_;

    bool link_ok_ = false;
    TickType_t last_lcd_ticks_ = 0;
};
