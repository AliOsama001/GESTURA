# How the two ESP32s talk — the ESP-NOW link

This document explains how the hand (glove) board and the car board
communicate, and what the two `link.py` files are responsible for.

## Overview

The two boards talk directly to each other using **ESP-NOW** — a small,
connectionless WiFi protocol from Espressif. There is **no router, no IP
address, no TCP connection**. The hand simply transmits a 4-byte packet 50
times per second; the car receives the latest one and drives the motors.

```
[ Hand ESP32 ]                                [ Car ESP32 ]
  MPU6050  ->  calculate left/right  ->  CarMsg  ->  receive  ->  motors
                  every 20 ms          (ESP-NOW)               mode LEDs
```

- Direction: **hand -> car only**. The car never replies.
- Range: about 20-50 m in open air; latency about 1-2 ms.
- It works at the same time as the car's WiFi access point used by web mode,
  because both use the same radio and the same WiFi channel.

## Roles

| Board | File | Role |
|---|---|---|
| Car (ESP32 #1) | `car/main/net/link/link.py` | ESP-NOW **receiver** + WiFi AP for the web page |
| Hand (ESP32 #2) | `hand/main/net/link/link.py` | ESP-NOW **sender** |

## Boot sequence

### Car (receiver)

1. Create both WLAN interfaces with `network.WLAN` (`STA_IF` and `AP_IF`).
2. Deactivate both first to get a known state (WiFi survives a soft reset).
3. Activate the AP, then configure it (the AP interface must be active before
   `config()` works):
   - SSID `Car-01`, password `12345678`, WPA2, fixed **channel 6**,
     `max_clients=4`.
   - AP interface -> serves the web control page at `192.168.4.1`.
4. Activate the STA interface and set its channel to the same **channel 6**.
   Disable WiFi power management (`pm=PM_NONE`) when the firmware supports it
   so ESP-NOW packets are not delayed.
5. Read and print the STA MAC (`sta.config('mac')`).
6. Create the ESP-NOW object and call `e.active(True)`.
7. No peer entry is needed to receive: ESP-NOW delivers frames from any
   sender on the channel. The main loop drains the receive queue and filters
   by packet length and magic.

### Hand (sender)

1. Create the STA interface, deactivate it, activate it again, and set the
   channel to the car's channel (`6`). Disable modem sleep (`pm=PM_NONE`)
   when the firmware supports it.
2. Create the ESP-NOW object, call `e.active(True)`, then register the target
   with `e.add_peer(CAR_MAC)`. ESP-NOW requires the destination even for the
   **broadcast** address (`FF:FF:FF:FF:FF:FF`).
3. Main loop every `SEND_INTERVAL_MS`:
   - `mpu.update()`
   - map pitch/roll to left/right motor speeds
   - `link.send(protocol.pack_msg(...))` (`e.send(mac, msg, False)`,
     fire-and-forget so it never waits for an ACK)
4. Hold the glove still for ~0.5 s after power-up: the MPU driver uses that
   pose as neutral (flat hand = stop).

## Two gotchas that stop packets

### 1. The WiFi channel must match

The car's SoftAP defines the channel (6). The hand defaults to channel 1
after WiFi init, so the hand **must explicitly set channel 6** with
`sta.config(channel=6)`. If the channels differ, packets are silently lost —
no error is reported.

### 2. ESP-NOW uses the STA MAC, not the AP MAC

The car's AP interface and STA interface have **different MAC addresses**.
ESP-NOW operates on the STA interface, so a **unicast** hand must target the
car's **STA** MAC (not the AP MAC).

The hand defaults to the broadcast address (`b'\xff\xff\xff\xff\xff\xff'`),
so this is optional — the link works without configuring anything. For a
targeted link:

1. Read the car's STA MAC from its serial output at boot.
2. Put it in `hand/main/config.py` as `CAR_MAC` (a 6-byte value), for example:
   `CAR_MAC = bytes([0x24, 0x6F, 0x28, 0xAA, 0xBB, 0xCC])`.
3. Upload `hand/main/config.py` to the board and reset it.

The car prints its MAC with:

```python
sta = network.WLAN(network.STA_IF)
mac = sta.config('mac')   # 6 bytes
```

## Receiving without blocking the control loop

No receive callback or background task is used. The car's `Link.read()`
drains all queued packets using the non-blocking `ESPNow.irecv(0)`, validates
each 4-byte `CarMsg`, and keeps only the newest left/right pair and its
timestamp:

```python
while True:
    mac, data = self.espnow.irecv(0)
    if mac is None:
        break
    if len(data) != protocol.CAR_MSG_SIZE:
        continue
    magic, left, right, seq = protocol.unpack_msg(data)
    if magic != protocol.CAR_MSG_MAGIC:
        continue
    self.latest = (left, right)
    self.last_packet_ms = time.ticks_ms()
```

`read()` returns the newest `(left, right)` tuple once and clears the flag.
The main loop is the only place that writes to the motors; no hardware is
touched inside the receive path.

## The safety timeout

If no valid packet arrives for `LINK_TIMEOUT_MS` (500 ms), the car must stop:

```python
if not link.connected():
    motor_left.stop()
    motor_right.stop()
```

`connected()` compares `time.ticks_diff(time.ticks_ms(), last_packet_ms)`
against `LINK_TIMEOUT_MS`. This covers: glove switched off, battery empty,
out of range, or crashed firmware.

## What the link files contain

### `car/main/net/link/link.py` — receiver

```python
class Link:
    def init(self):                 # WiFi AP+STA, ESP-NOW, prints STA MAC
    def read(self):                 # newest (left, right) or None
    def connected(self):            # packet within LINK_TIMEOUT_MS
```

### `hand/main/net/link/link.py` — sender

```python
class Link:
    def init(self, car_mac, channel):   # STA + channel + peer registration
    def send(self, data):               # 4-byte packet over ESP-NOW
```

`Link.send()` calls `espnow.send(mac, data, False)` (fire-and-forget, so it
does not block waiting for an ACK), catches `OSError` and returns `False`, so
a temporary send failure never crashes the glove firmware. The sender treats
an `ESP_ERR_ESPNOW_EXIST` error from `add_peer()` as success.

## Message format

`car/main/protocol.py` and `hand/main/protocol.py` are identical copies:

```python
CAR_MSG_MAGIC = 0xC5
_FORMAT = '<BbbB'    # magic, int8 left, int8 right, uint8 seq

def pack_msg(left, right, seq):
    return struct.pack(_FORMAT, CAR_MSG_MAGIC, left, right, seq & 0xFF)

def unpack_msg(data):
    return struct.unpack(_FORMAT, data)
```

Four bytes on the wire, same layout as the previous C++ `CarMsg`:

| Byte | Field | Meaning |
|---:|---|---|
| 0 | `magic` | `0xC5` — reject garbage packets |
| 1 | `left` | -100..100, negative = backward |
| 2 | `right` | -100..100, negative = backward |
| 3 | `seq` | increments every packet (debug only) |

## Config constants

| Board | Config file and values |
|---|---|
| car | `car/main/config.py`: `WIFI_AP_SSID = "Car-01"`, `WIFI_AP_PASSWORD = "12345678"`, `WIFI_CHANNEL = 6` |
| hand | `hand/main/config.py`: `CAR_MAC = b'\xff' * 6` (broadcast by default), `WIFI_CHANNEL = 6` |

## How the link fits the three modes

| Mode | Command source |
|---|---|
| Hand | `Link.read()` -> motors (with 500 ms timeout) |
| Web | `web_server` (HTTP/WebSocket) -> motors; link ignored |
| Optical | ultrasonic + IR logic -> motors; link ignored |

ESP-NOW stays initialized all the time. Switching modes does not restart
WiFi; the mode only decides which input is allowed to drive the motors.

The `seq` field in `CarMsg` is not used for control. It exists only to
observe packet loss while debugging.

## Implementation status and test plan

1. ~~Write both `link` classes.~~ **done**
2. ~~Wire the car receiver into `main.py` and log received packets.~~ **done**
3. ~~Write the hand main: read MPU, map angles, send 50 packets/s.~~ **done**
4. ~~Add hand mode on the car (`Link.read()` + 500 ms timeout).~~ **done**
5. Next: upload both boards and hold the glove still at power-up.
6. Verify the serial log shows the hand's pitch/roll and changing `L`/`R`
   values, and that the car's motors follow in **HAND** mode.
7. If a direction is inverted, flip `PITCH_SIGN` or `ROLL_SIGN` in
   `hand/main/config.py` instead of changing the mapping code.

Both mains initialize the link. The car sends nothing back, and the web
server runs on the same radio; only the selected mode is allowed to drive the
motors. Nothing has been tested on real hardware yet.
