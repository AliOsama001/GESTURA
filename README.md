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

Requirements: **ESP-IDF v5.x** and the ESP32 target. Two USB cables (one per
board) are recommended.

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
   **STA MAC address**.
2. Copy that address into `hand/main/config.hpp` as `CAR_MAC`.
3. Flash the hand board.
4. Keep both boards on the same WiFi channel (channel 6, set in config).

More details: [`docs/esp-now-link.md`](docs/esp-now-link.md).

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
| ESP-NOW link (both boards) | not written |
| Web server + page | not written |
| Optical mode | done (proportional + escape) |
| Hand mode | not written |
| Web mode | not written |
| `main.cpp` | car done, hand not written |

## Safety notes

- The car stops automatically if no ESP-NOW packet arrives for 500 ms.
- Always power the motors from the battery, never from the ESP32 3.3 V pin.
- HC-SR04 ECHO outputs 5 V — use a resistor divider before the ESP32.
- All boards must share a common ground.

## Documentation

- [Pinout and wiring](docs/pinout.md)
- [Architecture](docs/ARCHITECTURE.md)
- [ESP-NOW link explained](docs/esp-now-link.md)
