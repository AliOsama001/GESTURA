#pragma once

// One motor side of the L298N (EN + IN1 + IN2).
// Create one object per side and call init() once:
//
//   Motor motor_left(PIN_MOTOR_L_EN, PIN_MOTOR_L_IN1, PIN_MOTOR_L_IN2);
//   Motor motor_right(PIN_MOTOR_R_EN, PIN_MOTOR_R_IN1, PIN_MOTOR_R_IN2);
//
//   motor_left.init();
//   motor_right.init();
//
//   motor_left.set_speed(60);    // 60% forward
//   motor_left.set_speed(-40);   // 40% backward
//   motor_left.set_speed(0);     // stop

class Motor {
public:
    Motor(int en_pin, int in1_pin, int in2_pin);

    void init();

    // percent: -100..100 (negative = backward, 0 = stop)
    void set_speed(int percent);

    void stop();

private:
    int en_pin_;
    int in1_pin_;
    int in2_pin_;
    int channel_;   // LEDC channel, assigned automatically
};
