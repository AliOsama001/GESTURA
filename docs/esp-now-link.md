# How the two ESP32s talk — the ESP-NOW link

This document explains how the hand (glove) board and the car board
communicate, and what the two `net/link` files are responsible for.

## Overview

The two boards talk directly to each other using **ESP-NOW** — a small,
connectionless WiFi protocol from Espressif. There is **no router, no IP
address, no TCP connection**. The hand simply transmits a 4-byte packet 50
times per second; the car receives the latest one and drives the motors.

```
[ Hand ESP32 ]                                [ Car ESP32 ]
  MPU6050  ->  calculate left/right  ->  CarMsg  ->  receive  ->  motors
                  every 20 ms          (ESP-NOW)               LCD
```

- Direction: **hand -> car only**. The car never replies.
- Range: about 20-50 m in open air; latency about 1-2 ms.
- It works at the same time as the car's WiFi access point used by web mode,
  because both use the same radio and the same WiFi channel.

## Roles

| Board | File | Role |
|---|---|---|
| Car (ESP32 #1) | `car/main/net/link/link.*` | ESP-NOW **receiver** + WiFi AP for the web page |
| Hand (ESP32 #2) | `hand/main/net/link/link.*` | ESP-NOW **sender** |

## Boot sequence

### Car (receiver)

1. Initialize NVS and the network stack (WiFi requires NVS).
2. Set WiFi mode to **AP+STA** (`WIFI_MODE_APSTA`):
   - AP interface -> serves the web control page at `192.168.4.1`.
   - STA interface -> the interface ESP-NOW uses.
3. Start the SoftAP on a **fixed channel** (for example channel 6).
4. Call `esp_now_init()` and register the receive callback.
5. Optionally add the glove's MAC address as a peer.

### Hand (sender)

1. Initialize NVS and the network stack.
2. Start WiFi in **STA mode**. It never connects to any router.
3. Call `esp_wifi_set_channel(6, ...)` — this **must equal** the car's channel.
4. Call `esp_now_init()` and add the car as a peer
   (`esp_now_add_peer(car_mac, channel 6)`).
5. Main loop:
   - `mpu.update()`
   - map pitch/roll to `left` / `right` speeds
   - `esp_now_send(car_mac, &msg, sizeof(CarMsg))` every 20 ms.

## Two gotchas that stop packets

### 1. The WiFi channel must match

The car's SoftAP defines the channel (for example 6). The hand defaults to
channel 1 after WiFi init, so the hand **must explicitly set channel 6**.
If the channels differ, packets are silently lost — no error is reported.

### 2. ESP-NOW uses the STA MAC, not the AP MAC

The car's AP interface and STA interface have **different MAC addresses**.
ESP-NOW operates on the STA interface, so the hand must target the car's
**STA** MAC.

Get it on the car with:

```cpp
uint8_t mac[6];
esp_wifi_get_mac(WIFI_IF_STA, mac);
// print it at boot, then copy into hand/main/config.hpp as CAR_MAC
```

## The receive callback rule

On the car, the ESP-NOW callback runs in the **WiFi task**, not in the main
loop. It must be fast and must not touch hardware:

```cpp
void on_recv(const esp_now_recv_info_t* info, const uint8_t* data, int len) {
    if (len != sizeof(CarMsg)) return;

    CarMsg m;
    memcpy(&m, data, sizeof(m));
    if (m.magic != CAR_MSG_MAGIC) return;

    latest_cmd = m;                        // just store it
    last_packet_ms = xTaskGetTickCount();  // just timestamp it
}
```

Do **not** call `motor.set_speed()`, LCD functions, or anything else that
blocks inside the callback. The main loop reads `latest_cmd` and applies it.

## The safety timeout

If no valid packet arrives for `LINK_TIMEOUT_MS` (500 ms), the car must stop:

```
if (now - last_packet_ms > LINK_TIMEOUT_MS) {
    motor_left.stop();
    motor_right.stop();
}
```

This covers: glove switched off, battery empty, out of range, or crashed
firmware.

## What the link files contain

### `car/main/net/link/link.hpp` — receiver

```cpp
class Link {
public:
    bool init();                 // NVS, WiFi AP+STA, ESP-NOW, callback
    bool read(CarMsg* out);      // true if a new packet arrived
    bool connected();            // packet within LINK_TIMEOUT_MS
    const uint8_t* sta_mac();    // print the MAC at boot
private:
    ...
};
```

### `hand/main/net/link/link.hpp` — sender

```cpp
class Link {
public:
    bool init(const uint8_t car_mac[6], uint8_t channel);
    bool send(const CarMsg& msg);
};
```

Both `.cpp` files keep one file-private pointer to the class instance so
the C-style ESP-NOW callback can forward into the C++ class:

```cpp
static Link* g_link = nullptr;   // set in init()
```

## New config constants

| Board | `config.hpp` additions |
|---|---|
| car | `WIFI_AP_SSID`, `WIFI_AP_PASSWORD`, `WIFI_CHANNEL = 6` |
| hand | `CAR_MAC = { 0x.., 0x.., 0x.., 0x.., 0x.., 0x.. }`, `WIFI_CHANNEL = 6` |

## How the link fits the three modes

| Mode | Command source |
|---|---|
| Hand | `Link::read()` -> motors (with 500 ms timeout) |
| Web | `web_server` (HTTP/WebSocket) -> motors; link ignored |
| Optical | ultrasonic + IR logic -> motors; link ignored |

ESP-NOW stays initialized all the time. Switching modes does not restart
WiFi; the mode only decides which input is allowed to drive the motors.

The `seq` field in `CarMsg` is not used for control. It exists only to
observe packet loss while debugging.

## Suggested implementation order

1. Write both `link` classes.
2. Car: temporary `main.cpp` that prints the STA MAC and logs received packets.
3. Hand: temporary `main.cpp` that sends dummy `left`/`right` values every 20 ms.
4. Prove packets arrive (LCD or serial log) before connecting motors.
5. Then connect MPU angles -> speeds -> motors.
