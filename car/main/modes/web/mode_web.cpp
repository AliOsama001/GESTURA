#include "mode_web.hpp"

#include "config.hpp"

ModeWeb::ModeWeb(Motor& left, Motor& right, WebServer& server, Lcd& lcd)
    : left_(left), right_(right), server_(server), lcd_(lcd) {}

void ModeWeb::start() {
    apply(0, 0);
    browser_ok_ = false;

    // Drop commands that arrived before the mode was selected.
    int stale_left;
    int stale_right;
    while (server_.read(&stale_left, &stale_right)) {
    }

    lcd_.print(1, "192.168.4.1");
}

void ModeWeb::update() {
    int left = 0;
    int right = 0;

    if (server_.read(&left, &right)) {
        apply(left, right);

        if (!browser_ok_) {
            browser_ok_ = true;
            lcd_.print(1, "192.168.4.1");
        }
    }

    // Safety timeout: browser closed, phone asleep, or WiFi lost.
    if (browser_ok_ && !server_.connected()) {
        apply(0, 0);
        browser_ok_ = false;
        lcd_.print(1, "NO BROWSER");
    }
}

const char* ModeWeb::name() const {
    return "WEB";
}

void ModeWeb::apply(int left, int right) {
    left_.set_speed(left);
    right_.set_speed(right);
}
