#include "ir.hpp"

#include "config.hpp"

#include "driver/gpio.h"

IrSensor::IrSensor(int pin) : pin_(pin) {}

void IrSensor::init() {
    gpio_config_t cfg = {};
    cfg.mode = GPIO_MODE_INPUT;
    cfg.pin_bit_mask = 1ULL << pin_;
    gpio_config(&cfg);
}

bool IrSensor::blocked() {
    return gpio_get_level((gpio_num_t)pin_) == IR_DETECTED_LEVEL;
}
