#pragma once

#include <cstdint>

#include "esp_now.h"

#include "protocol.hpp"

// ESP-NOW receiver + WiFi access point (the AP is used by web mode).
// Create one object and call init() once from app_main.

class Link {
public:
    bool init();

    // True if a new valid packet arrived since the previous call.
    bool read(CarMsg* out);

    // True if a packet arrived within LINK_TIMEOUT_MS.
    bool connected() const;

    const uint8_t* sta_mac() const { return sta_mac_; }

private:
    static void on_recv(const esp_now_recv_info_t* info,
                        const uint8_t* data, int len);

    uint8_t sta_mac_[6] = {};

    static CarMsg latest_;
    static volatile bool has_new_;
    static bool ever_received_;
    static uint32_t last_packet_ticks_;
};
