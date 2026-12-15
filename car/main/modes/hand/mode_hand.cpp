#include "mode_hand.hpp"

#include <cstdio>

#include "config.hpp"

ModeHand::ModeHand(Motor& left, Motor& right, Link& link, Lcd& lcd)
    : left_(left), right_(right), link_(link), lcd_(lcd) {}

void ModeHand::start() {
    apply(0, 0);
    link_ok_ = false;
    last_lcd_ticks_ = 0;

    // Drop any packet that arrived before the mode was selected.
    CarMsg stale;
    while (link_.read(&stale)) {
    }

    lcd_.print(1, "WAITING...");
}

void ModeHand::update() {
    CarMsg msg;
    bool got_packet = false;

    while (link_.read(&msg)) {
        got_packet = true;
    }

    if (got_packet) {
        apply(msg.left, msg.right);
        link_ok_ = true;

        // Writing the LCD 50 times per second is slow and unnecessary.
        TickType_t now = xTaskGetTickCount();
        if (now - last_lcd_ticks_ >= pdMS_TO_TICKS(200)) {
            last_lcd_ticks_ = now;
            char buf[17];
            std::snprintf(buf, sizeof(buf), "L%d R%d", msg.left, msg.right);
            lcd_.print(1, buf);
        }
    }

    // Safety timeout: glove off, out of range, or battery empty.
    if (link_ok_ && !link_.connected()) {
        apply(0, 0);
        link_ok_ = false;
        lcd_.print(1, "NO LINK");
    }
}

const char* ModeHand::name() const {
    return "HAND";
}

void ModeHand::apply(int left, int right) {
    left_.set_speed(left);
    right_.set_speed(right);
}
