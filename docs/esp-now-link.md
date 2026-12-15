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
5. No peer entry is needed to receive: ESP-NOW delivers frames from any
   sender on the channel. The callback filters by packet length and magic.

### Hand (sender)

1. Initialize NVS and the network stack.
2. Start WiFi in **STA mode**. It never connects to any router.
3. Call `esp_wifi_set_channel(6, ...)` — this **must equal** the car's channel.
4. Call `esp_now_init()`, then add the target as a peer with
   `esp_now_add_peer`. ESP-NOW requires this even for the **broadcast**
   address (`FF:FF:FF:FF:FF:FF`); it is not added automatically.
5. Main loop:
   - `mpu.update()`
   - map pitch/roll to `left` / `right` speeds
   - `esp_now_send(car_mac, &msg, sizeof(CarMsg))` every 20 ms.
6. Hold the glove still for ~0.5 s after power-up: the MPU driver uses that
   pose as neutral (flat hand = stop).

## Two gotchas that stop packets

### 1. The WiFi channel must match

The car's SoftAP defines the channel (for example 6). The hand defaults to
channel 1 after WiFi init, so the hand **must explicitly set channel 6**.
If the channels differ, packets are silently lost — no error is reported.

### 2. ESP-NOW uses the STA MAC, not the AP MAC

The car's AP interface and STA interface have **different MAC addresses**.
ESP-NOW operates on the STA interface, so a **unicast** hand must target the
car's **STA** MAC (not the AP MAC).

The hand defaults to the broadcast address (`FF:FF:FF:FF:FF:FF`), so this is
optional — the link works without configuring anything. For a targeted link:

1. Read the car's STA MAC from its serial log at boot.
2. Put it in `hand/main/config.hpp` as `CAR_MAC`.
3. Flash the hand.

The car prints its MAC with:

```cpp
uint8_t mac[6];
esp_wifi_get_mac(WIFI_IF_STA, mac);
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
    bool init();                    // NVS, WiFi AP+STA, ESP-NOW, callback
    bool read(CarMsg* out);         // true if a new packet arrived
    bool connected() const;         // packet within LINK_TIMEOUT_MS
    const uint8_t* sta_mac() const; // print the MAC at boot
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

The receive callback is a `static` member function, so it has no `this`
pointer. The receiver keeps the newest packet and timestamp in static members
of the single `Link` object:

```cpp
static CarMsg latest_;
static volatile bool has_new_;
static bool ever_received_;
static uint32_t last_packet_ticks_;
```

`read()` copies `latest_` and clears the flag. The callback never touches
motors, the LCD, or anything that can block.

The sender checks its target: it always adds `CAR_MAC` with
`esp_now_add_peer` (a broadcast address must be added explicitly), but treats
`ESP_ERR_ESPNOW_EXIST` as success. Both boards use `esp_now_recv_info_t`,
which requires **ESP-IDF v5.3 or newer**.

## Config constants

| Board | `config.hpp` values |
|---|---|
| car | `WIFI_AP_SSID = "Car-01"`, `WIFI_AP_PASSWORD = "12345678"`, `WIFI_CHANNEL = 6` |
| hand | `CAR_MAC = { 0xFF, ... }` (broadcast by default), `WIFI_CHANNEL = 6` |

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

## Implementation status and test plan

1. ~~Write both `link` classes.~~ **done**
2. ~~Wire the car receiver into `main.cpp` and log received packets.~~ **done**
3. ~~Write the hand main: read MPU, map angles, send 50 packets/s.~~ **done**
4. ~~Add hand mode on the car (`Link::read()` + 500 ms timeout).~~ **done**
5. Next: flash both boards and hold the glove still at power-up.
6. Verify the serial log shows the hand's pitch/roll and changing `L`/`R`
   values, and that the car's motors follow in **HAND** mode.
7. If a direction is inverted, flip `PITCH_SIGN` or `ROLL_SIGN` in
   `hand/main/config.hpp` instead of changing the mapping code.

Both mains now initialize the link. The car sends nothing back, and the web
server runs all the time on the same radio; only the selected mode is allowed
to drive the motors. Nothing has been tested on real hardware yet.
