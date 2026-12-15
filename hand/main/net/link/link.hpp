#pragma once

#include <cstdint>

#include "protocol.hpp"

// ESP-NOW sender (hand/glove board).
// Create one object and call init() once from app_main.

class Link {
public:
    bool init(const uint8_t car_mac[6], uint8_t channel);
    bool send(const CarMsg& msg);

private:
    uint8_t car_mac_[6] = {};
    uint8_t channel_ = 6;
};
