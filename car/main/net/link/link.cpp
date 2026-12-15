#include "link.hpp"

#include <cstring>

#include "config.hpp"

#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

namespace {

constexpr char TAG[] = "link";

}  // namespace

CarMsg Link::latest_ = {};
volatile bool Link::has_new_ = false;
bool Link::ever_received_ = false;
uint32_t Link::last_packet_ticks_ = 0;

bool Link::init() {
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

    if (esp_netif_create_default_wifi_ap() == nullptr) return false;
    if (esp_netif_create_default_wifi_sta() == nullptr) return false;

    wifi_init_config_t wifi_cfg = WIFI_INIT_CONFIG_DEFAULT();
    if (esp_wifi_init(&wifi_cfg) != ESP_OK) return false;
    if (esp_wifi_set_mode(WIFI_MODE_APSTA) != ESP_OK) return false;

    wifi_config_t ap_cfg = {};
    std::strncpy((char*)ap_cfg.ap.ssid, WIFI_AP_SSID,
                 sizeof(ap_cfg.ap.ssid) - 1);
    ap_cfg.ap.ssid_len = (uint8_t)std::strlen(WIFI_AP_SSID);
    std::strncpy((char*)ap_cfg.ap.password, WIFI_AP_PASSWORD,
                 sizeof(ap_cfg.ap.password) - 1);
    ap_cfg.ap.channel = WIFI_CHANNEL;
    ap_cfg.ap.max_connection = 4;
    ap_cfg.ap.authmode = (std::strlen(WIFI_AP_PASSWORD) >= 8)
                             ? WIFI_AUTH_WPA2_PSK
                             : WIFI_AUTH_OPEN;
    if (esp_wifi_set_config(WIFI_IF_AP, &ap_cfg) != ESP_OK) return false;

    if (esp_wifi_start() != ESP_OK) return false;
    esp_wifi_set_ps(WIFI_PS_NONE);   // no modem sleep: low ESP-NOW latency
    if (esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE) != ESP_OK) {
        ESP_LOGW(TAG, "could not set channel; AP channel is still %d", WIFI_CHANNEL);
    }
    if (esp_wifi_get_mac(WIFI_IF_STA, sta_mac_) != ESP_OK) return false;

    if (esp_now_init() != ESP_OK) return false;
    if (esp_now_register_recv_cb(Link::on_recv) != ESP_OK) return false;

    ESP_LOGI(TAG, "AP \"%s\" channel %d, STA MAC " MACSTR,
             WIFI_AP_SSID, WIFI_CHANNEL, MAC2STR(sta_mac_));
    return true;
}

bool Link::read(CarMsg* out) {
    if (out == nullptr || !has_new_) return false;

    *out = latest_;
    has_new_ = false;
    return true;
}

bool Link::connected() const {
    if (!ever_received_) return false;

    uint32_t age = (uint32_t)(xTaskGetTickCount() - last_packet_ticks_);
    return age < pdMS_TO_TICKS(LINK_TIMEOUT_MS);
}

void Link::on_recv(const esp_now_recv_info_t* info, const uint8_t* data,
                   int len) {
    (void)info;

    if (len != (int)sizeof(CarMsg)) return;

    CarMsg msg;
    std::memcpy(&msg, data, sizeof(msg));
    if (msg.magic != CAR_MSG_MAGIC) return;

    latest_ = msg;
    has_new_ = true;
    ever_received_ = true;
    last_packet_ticks_ = xTaskGetTickCount();
}
