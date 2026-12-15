#pragma once

#include "drivers/lcd/lcd.hpp"
#include "drivers/motors/motors.hpp"
#include "net/web_server/web_server.hpp"

// Drive the car with the newest command from the browser.
// If no command arrives for LINK_TIMEOUT_MS, the motors stop.

class ModeWeb {
public:
    ModeWeb(Motor& left, Motor& right, WebServer& server, Lcd& lcd);

    void start();
    void update();
    const char* name() const;

private:
    void apply(int left, int right);

    Motor& left_;
    Motor& right_;
    WebServer& server_;
    Lcd& lcd_;

    bool browser_ok_ = false;
};
