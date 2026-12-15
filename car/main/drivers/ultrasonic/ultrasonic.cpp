#include "ultrasonic.hpp"

#include <cstdint>

#include "config.hpp"

#include "driver/gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {

constexpr int MAX_RANGE_CM    = 400;     // HC-SR04 practical limit
constexpr int ECHO_TIMEOUT_US = 60000;   // 60 ms: no echo = no response

// Shared by all Ultrasonic objects: keeps US_READ_GAP_MS between
// triggers so two sensors never hear each other's burst.
int64_t last_trigger_us = 0;

void wait_for_gap() {
    int64_t wait_us = last_trigger_us + US_READ_GAP_MS * 1000LL
                      - esp_timer_get_time();
    if (wait_us > 0) {
        vTaskDelay(pdMS_TO_TICKS((wait_us + 999) / 1000));
    }
}

}  // namespace

Ultrasonic::Ultrasonic(int trig_pin, int echo_pin)
    : trig_pin_(trig_pin), echo_pin_(echo_pin) {}

void Ultrasonic::init() {
    gpio_config_t out_cfg = {};
    out_cfg.mode = GPIO_MODE_OUTPUT;
    out_cfg.pin_bit_mask = 1ULL << trig_pin_;
    gpio_config(&out_cfg);

    gpio_config_t in_cfg = {};
    in_cfg.mode = GPIO_MODE_INPUT;
    in_cfg.pin_bit_mask = 1ULL << echo_pin_;
    gpio_config(&in_cfg);

    gpio_set_level((gpio_num_t)trig_pin_, 0);
}

int Ultrasonic::read_cm() {
    wait_for_gap();

    // 10 us trigger pulse.
    gpio_set_level((gpio_num_t)trig_pin_, 0);
    esp_rom_delay_us(2);
    gpio_set_level((gpio_num_t)trig_pin_, 1);
    esp_rom_delay_us(10);
    gpio_set_level((gpio_num_t)trig_pin_, 0);
    last_trigger_us = esp_timer_get_time();

    // Wait for the echo pulse to start.
    int64_t start = esp_timer_get_time();
    while (gpio_get_level((gpio_num_t)echo_pin_) == 0) {
        if (esp_timer_get_time() - start > ECHO_TIMEOUT_US) {
            return -1;
        }
    }
    int64_t rise = esp_timer_get_time();

    // Wait for it to end.
    while (gpio_get_level((gpio_num_t)echo_pin_) == 1) {
        if (esp_timer_get_time() - rise > ECHO_TIMEOUT_US) {
            return -1;
        }
    }
    int64_t fall = esp_timer_get_time();

    // Sound: 58 us per cm for the round trip.
    int cm = (int)((fall - rise) / 58.0f);
    if (cm > MAX_RANGE_CM) {
        cm = MAX_RANGE_CM;
    }
    return cm;
}
