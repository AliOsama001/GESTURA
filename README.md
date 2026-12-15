# Smart Car — ESP32 with 3 control modes

A 4-wheel car built around **two ESP32 DevKit V1** boards:

| Board | Job |
|---|---|
| **Car** (ESP32 #1) | motors, 2 ultrasonic sensors, IR sensor, 16x2 LCD, WiFi AP, ESP-NOW receiver |
| **Hand** (ESP32 #2) | MPU6050 tilt sensor, ESP-NOW sender |

## Modes

| Mode | How it drives |
|---|---|
| **Optical** | Autonomous obstacle avoidance using the two front ultrasonic sensors (proportional steering); the IR sensor triggers a reverse-and-turn escape on very close objects |
| **Hand** | Tilt the glove; MPU6050 angles are sent to the car over ESP-NOW as left/right motor speeds |
| **Web** | The car creates its own WiFi network; a phone browser controls it at `192.168.4.1` |

One push button on the car cycles Optical → Hand → Web. The LCD shows the
current mode and live status.

## Hardware

| Qty | Part |
|---|---|
| 2 | ESP32 DevKit V1 (30-pin) |
| 1 | L298N dual motor driver |
| 4 | DC gear motors (2 left in parallel, 2 right in parallel) |
| 2 | HC-SR04 ultrasonic sensors |
| 1 | IR obstacle sensor (TCRT5000 / LM393 type) |
| 1 | 16x2 character LCD with PCF8574 I2C backpack |
| 1 | MPU6050 (GY-521) accelerometer module |
| 1 | Push button |
| — | Battery pack, switch, wires, chassis |

Pin map and wiring details: [`docs/pinout.md`](docs/pinout.md).

## Repository layout

```
Car/
├── car/                       ESP32 #1 — car firmware (ESP-IDF project)
│   └── main/
│       ├── main.cpp           entry point, mode switching
│       ├── config.hpp         all pins and constants
│       ├── protocol.hpp       ESP-NOW message (same file in hand/)
│       ├── drivers/
│       │   ├── motors/        L298N: Motor class (-100..100 %)
│       │   ├── ultrasonic/    HC-SR04: Ultrasonic class
│       │   ├── ir/            IR bumper: IrSensor class
│       │   └── lcd/           16x2 I2C: Lcd class
│       ├── modes/
│       │   ├── optical/       obstacle avoidance
│       │   ├── hand/          ESP-NOW commands -> motors
│       │   └── web/           WiFi AP + web control
│       ├── net/
│       │   ├── link/          ESP-NOW receiver
│       │   └── web_server/    HTTP + WebSocket server
│       └── web/index.html     control page (embedded in firmware)
│
├── hand/                      ESP32 #2 — glove firmware (ESP-IDF project)
│   └── main/
│       ├── main.cpp           read MPU, map angles, send ESP-NOW
│       ├── config.hpp         pins, deadzone, send rate, CAR_MAC
│       ├── protocol.hpp       same CarMsg as the car
│       ├── drivers/mpu/       MPU6050 angle driver
│       └── net/link/          ESP-NOW sender
│
├── docs/
│   ├── pinout.md              wiring tables
│   ├── ARCHITECTURE.md        how the software is built
│   └── esp-now-link.md        detailed hand <-> car communication
│
└── README.md
```

## Build and flash

Requirements: **ESP-IDF v5.3 or newer** (tested with v6.1) and the `esp32`
target. The car uses the legacy I2C driver, which is still shipped with
ESP-IDF.

### Car board

```bash
cd car
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

### Hand board

```bash
cd hand
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB1 flash monitor
```

On Linux, your user needs access to the serial ports (usually the `dialout`
group).

### First start

1. Flash the car and watch the serial monitor at boot. It prints the car's
   **STA MAC address** and starts a WiFi access point named `Car-01`.
2. The hand ships with `CAR_MAC` set to the ESP-NOW **broadcast** address, so
   the radio link works without any configuration. For a targeted (unicast)
   link, copy the car's STA MAC into `hand/main/config.hpp` and flash the hand.
3. Flash the hand board. **Hold the glove still for about half a second** at
   power-up: the MPU driver learns that pose as "flat".
4. Keep both boards on the same WiFi channel (channel 6, set in config).

More details: [`docs/esp-now-link.md`](docs/esp-now-link.md).

## How to use

### Optical (default)

Power the car. It starts in **OPTICAL** mode and drives around on its own,
steering between obstacles. The LCD shows `MODE: OPTICAL`.

### Hand

1. Power the hand board and hold it still during boot (~0.5 s).
2. Short-press the car button once: the LCD shows `MODE: HAND`.
3. Tilt forward/back to drive, tilt left/right to steer. Flat hand = stop.
4. If a direction is inverted, flip `PITCH_SIGN` or `ROLL_SIGN` in
   `hand/main/config.hpp` and re-flash the hand.

If no ESP-NOW packet arrives for 500 ms (glove off, out of range, empty
battery), the car stops automatically.

### Web

1. Short-press the car button until the LCD shows `MODE: WEB`.
2. On a phone, connect to WiFi **`Car-01`**, password **`12345678`**.
3. Open **`http://192.168.4.1`**.
4. Hold the arrow buttons to drive; the slider sets the speed.

The page is reachable in every mode, but the car only obeys it in **WEB**
mode. The page sends a heartbeat 10 times per second; if the phone sleeps or
the page is closed, the car stops within 500 ms.

### Mode button

A short press cycles **OPTICAL → HAND → WEB → OPTICAL**. Keep the button held
to stop the motors immediately; release it to resume the selected mode.

## Project status

| Part | Status |
|---|---|
| Pin map / config | done |
| ESP-NOW message format | done |
| Motor driver | done |
| Ultrasonic driver | done |
| IR driver | done |
| LCD driver | done |
| MPU6050 driver | done |
| ESP-NOW link (both boards) | done, wired into both mains |
| Web server + page | done (WebSocket + embedded page) |
| Optical mode | done (proportional + escape) |
| Hand mode | done (50 Hz speeds + 500 ms timeout) |
| Web mode | done (WebSocket + 500 ms timeout) |
| `main.cpp` | done on both boards |
| Build | car and hand compile for `esp32` (ESP-IDF v6.1) |
| Hardware test | not run yet |

## Safety notes

- The car stops automatically if no ESP-NOW packet arrives for 500 ms in hand mode.
- The same 500 ms stop applies in web mode when the browser stops sending.
- Always power the motors from the battery, never from the ESP32 3.3 V pin.
- HC-SR04 ECHO outputs 5 V — use a resistor divider before the ESP32.
- All boards must share a common ground.

## Documentation

- [Pinout and wiring](docs/pinout.md)
- [Architecture](docs/ARCHITECTURE.md)
- [ESP-NOW link explained](docs/esp-now-link.md)
