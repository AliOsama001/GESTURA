#pragma once

#include <cstdint>

#include "esp_http_server.h"

// HTTP + WebSocket server for the browser control page.
//
//   GET /     -> embedded web/index.html
//   GET /ws   -> WebSocket; the page sends text "left,right"
//                (for example "60,60", "-60,60", "0,0")
//
// The handlers only store the newest command. The main loop asks for it
// with read() and is the only place that touches the motors.

class WebServer {
public:
    bool init();

    // True if a new command arrived since the previous call.
    bool read(int* left, int* right);

    // True if a command arrived within LINK_TIMEOUT_MS.
    bool connected() const;

private:
    static esp_err_t index_handler(httpd_req_t* req);
    static esp_err_t ws_handler(httpd_req_t* req);
    static void store_command(const char* text);

    httpd_handle_t server_ = nullptr;

    static int latest_left_;
    static int latest_right_;
    static volatile bool has_new_;
    static bool ever_received_;
    static uint32_t last_packet_ticks_;
};
