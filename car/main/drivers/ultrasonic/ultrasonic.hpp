#pragma once

// HC-SR04 ultrasonic sensor.
// Create one object per sensor and call init() once:
//
//   Ultrasonic us_left(PIN_US_LEFT_TRIG, PIN_US_LEFT_ECHO);
//   Ultrasonic us_right(PIN_US_RIGHT_TRIG, PIN_US_RIGHT_ECHO);
//
//   us_left.init();
//   us_right.init();
//
//   int cm = us_left.read_cm();

class Ultrasonic {
public:
    Ultrasonic(int trig_pin, int echo_pin);

    void init();

    // Distance in centimeters (capped at 400 cm).
    // Returns -1 if the sensor does not respond.
    int read_cm();

private:
    int trig_pin_;
    int echo_pin_;
};
