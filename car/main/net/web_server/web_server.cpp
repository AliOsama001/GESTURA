#include "web_server.hpp"

#include <cstdio>

#include "config.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// Generated from web/index.html by EMBED_FILES in main/CMakeLists.txt.
extern const char index_html_start[] asm("_binary_index_html_start");
extern const char index_html_end[] asm("_binary_index_html_end");

namespace {

constexpr char TAG[] = "web";

int clamp_speed(int value) {
    if (value > 100) return 100;
    if (value < -100) return -100;
    return value;
}

}  // namespace

int WebServer::latest_left_ = 0;
int WebServer::latest_right_ = 0;
volatile bool WebServer::has_new_ = false;
bool WebServer::ever_received_ = false;
uint32_t WebServer::last_packet_ticks_ = 0;

bool WebServer::init() {
    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.server_port = 80;

    esp_err_t err = httpd_start(&server_, &config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "httpd_start failed: %s", esp_err_to_name(err));
        return false;
    }

    httpd_uri_t index = {};
    index.uri = "/";
    index.method = HTTP_GET;
    index.handler = WebServer::index_handler;
    err = httpd_register_uri_handler(server_, &index);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "could not register /: %s", esp_err_to_name(err));
        return false;
    }

    httpd_uri_t ws = {};
    ws.uri = "/ws";
    ws.method = HTTP_GET;
    ws.handler = WebServer::ws_handler;
    ws.is_websocket = true;
    err = httpd_register_uri_handler(server_, &ws);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "could not register /ws: %s", esp_err_to_name(err));
        return false;
    }

    ESP_LOGI(TAG, "page: http://192.168.4.1");
    return true;
}

bool WebServer::read(int* left, int* right) {
    if (left == nullptr || right == nullptr || !has_new_) {
        return false;
    }

    *left = latest_left_;
    *right = latest_right_;
    has_new_ = false;
    return true;
}

bool WebServer::connected() const {
    if (!ever_received_) return false;

    uint32_t age = (uint32_t)(xTaskGetTickCount() - last_packet_ticks_);
    return age < pdMS_TO_TICKS(LINK_TIMEOUT_MS);
}

esp_err_t WebServer::index_handler(httpd_req_t* req) {
    httpd_resp_set_type(req, "text/html");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, index_html_start,
                           index_html_end - index_html_start);
}

esp_err_t WebServer::ws_handler(httpd_req_t* req) {
    // The first call is the handshake: nothing to read yet.
    if (req->method == HTTP_GET) {
        ESP_LOGI(TAG, "browser connected");
        return ESP_OK;
    }

    httpd_ws_frame_t frame = {};
    frame.type = HTTPD_WS_TYPE_TEXT;

    // First ask for the payload length, then for the payload itself.
    esp_err_t err = httpd_ws_recv_frame(req, &frame, 0);
    if (err != ESP_OK) return err;
    if (frame.len == 0) return ESP_OK;
    if (frame.len > 31) return ESP_ERR_INVALID_SIZE;

    char text[32] = {};
    frame.payload = (uint8_t*)text;
    err = httpd_ws_recv_frame(req, &frame, frame.len);
    if (err != ESP_OK) return err;

    text[frame.len] = '\0';
    store_command(text);
    return ESP_OK;
}

void WebServer::store_command(const char* text) {
    int left = 0;
    int right = 0;
    if (std::sscanf(text, "%d,%d", &left, &right) != 2) {
        return;
    }

    latest_left_ = clamp_speed(left);
    latest_right_ = clamp_speed(right);
    has_new_ = true;
    ever_received_ = true;
    last_packet_ticks_ = xTaskGetTickCount();
}
