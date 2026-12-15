#include "link.hpp"

#include <cstring>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "nvs_flash.h"

namespace {

constexpr char TAG[] = "link";

bool is_broadcast(const uint8_t mac[6]) {
    for (int i = 0; i < 6; ++i) {
        if (mac[i] != 0xFF) return false;
    }
    return true;
}

}  // namespace

bool Link::init(const uint8_t car_mac[6], uint8_t channel) {
    if (car_mac == nullptr) return false;
    if (channel < 1 || channel > 13) return false;

    std::memcpy(car_mac_, car_mac, sizeof(car_mac_));
    channel_ = channel;

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_flash_init failed");
        return false;
    }

    if (esp_netif_init() != ESP_OK) return false;
    esp_event_loop_create_default();   // ok if it already exists

    if (esp_netif_create_default_wifi_sta() == nullptr) return false;

    wifi_init_config_t wifi_cfg = WIFI_INIT_CONFIG_DEFAULT();
    if (esp_wifi_init(&wifi_cfg) != ESP_OK) return false;
    if (esp_wifi_set_mode(WIFI_MODE_STA) != ESP_OK) return false;
    if (esp_wifi_start() != ESP_OK) return false;

    esp_wifi_set_ps(WIFI_PS_NONE);   // no modem sleep: low ESP-NOW latency
    if (esp_wifi_set_channel(channel_, WIFI_SECOND_CHAN_NONE) != ESP_OK) {
        return false;
    }

    if (esp_now_init() != ESP_OK) return false;

    // ESP-NOW requires every destination (including the broadcast address)
    // to be in the peer list. ESP_ERR_ESPNOW_EXIST is fine if it is already
    // there on this IDF version.
    esp_now_peer_info_t peer = {};
    std::memcpy(peer.peer_addr, car_mac_, sizeof(car_mac_));
    peer.channel = channel_;
    peer.ifidx = WIFI_IF_STA;
    peer.encrypt = false;
    esp_err_t peer_err = esp_now_add_peer(&peer);
    if (peer_err != ESP_OK && peer_err != ESP_ERR_ESPNOW_EXIST) {
        ESP_LOGE(TAG, "esp_now_add_peer failed: %s", esp_err_to_name(peer_err));
        return false;
    }

    if (is_broadcast(car_mac_)) {
        ESP_LOGW(TAG, "broadcast mode (set CAR_MAC to the car STA MAC for unicast)");
    }

    ESP_LOGI(TAG, "target " MACSTR " channel %d", MAC2STR(car_mac_), channel_);
    return true;
}

bool Link::send(const CarMsg& msg) {
    return esp_now_send(car_mac_, (const uint8_t*)&msg, sizeof(CarMsg)) == ESP_OK;
}
