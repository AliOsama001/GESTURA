#pragma once

#include <cstdint>

// =====================================================
//  ESP-NOW message: hand -> car
//  This file must be IDENTICAL in both projects.
// =====================================================

constexpr uint8_t CAR_MSG_MAGIC = 0xC5;

struct CarMsg {
    uint8_t magic;   // must equal CAR_MSG_MAGIC
    int8_t  left;    // -100..100 (negative = backward)
    int8_t  right;   // -100..100 (negative = backward)
    uint8_t seq;     // increments every packet
};

static_assert(sizeof(CarMsg) == 4, "CarMsg must stay 4 bytes");
