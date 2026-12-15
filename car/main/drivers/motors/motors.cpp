#include "motors.hpp"

#include "config.hpp"

#include "driver/gpio.h"
#include "driver/ledc.h"

namespace {

constexpr int PWM_RESOLUTION = LEDC_TIMER_10_BIT;
constexpr int PWM_MAX_DUTY   = (1 << 10) - 1;   // 0..1023

// Each new Motor gets its own LEDC channel: left = 0, right = 1, ...
int next_channel = 0;

}  // namespace

Motor::Motor(int en_pin, int in1_pin, int in2_pin)
    : en_pin_(en_pin),
      in1_pin_(in1_pin),
      in2_pin_(in2_pin),
      channel_(next_channel++) {}

void Motor::init() {
    // One PWM timer shared by all motors (set up only once).
    static bool timer_ready = false;
    if (!timer_ready) {
        ledc_timer_config_t timer = {};
        timer.speed_mode = LEDC_LOW_SPEED_MODE;
        timer.duty_resolution = (ledc_timer_bit_t)PWM_RESOLUTION;
        timer.timer_num = LEDC_TIMER_0;
        timer.freq_hz = MOTOR_PWM_FREQ_HZ;
        timer.clk_cfg = LEDC_AUTO_CLK;
        ledc_timer_config(&timer);
        timer_ready = true;
    }

    // Direction pins.
    gpio_config_t dir_cfg = {};
    dir_cfg.mode = GPIO_MODE_OUTPUT;
    dir_cfg.pin_bit_mask = (1ULL << in1_pin_) | (1ULL << in2_pin_);
    gpio_config(&dir_cfg);

    // Speed pin (EN) driven by LEDC.
    ledc_channel_config_t ch_cfg = {};
    ch_cfg.gpio_num = en_pin_;
    ch_cfg.speed_mode = LEDC_LOW_SPEED_MODE;
    ch_cfg.channel = (ledc_channel_t)channel_;
    ch_cfg.intr_type = LEDC_INTR_DISABLE;
    ch_cfg.timer_sel = LEDC_TIMER_0;
    ch_cfg.duty = 0;
    ch_cfg.hpoint = 0;
    ledc_channel_config(&ch_cfg);

    set_speed(0);
}

void Motor::set_speed(int percent) {
    if (percent > 100) percent = 100;
    if (percent < -100) percent = -100;

    if (percent > 0) {
        gpio_set_level((gpio_num_t)in1_pin_, 1);
        gpio_set_level((gpio_num_t)in2_pin_, 0);
    } else if (percent < 0) {
        gpio_set_level((gpio_num_t)in1_pin_, 0);
        gpio_set_level((gpio_num_t)in2_pin_, 1);
    } else {
        gpio_set_level((gpio_num_t)in1_pin_, 0);
        gpio_set_level((gpio_num_t)in2_pin_, 0);
    }

    int speed = percent < 0 ? -percent : percent;
    int duty = speed * PWM_MAX_DUTY / 100;

    ledc_set_duty(LEDC_LOW_SPEED_MODE, (ledc_channel_t)channel_, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, (ledc_channel_t)channel_);
}

void Motor::stop() {
    set_speed(0);
}
