# Smart Car — ESP32 with 3 control modes (MicroPython)

A 4-wheel car built around **two ESP32 DevKit V1** boards, running
**MicroPython**:

| Board | Job |
|---|---|
| **Car** (ESP32 #1) | motors, 2 ultrasonic sensors, IR sensor, WiFi AP, ESP-NOW receiver |
| **Hand** (ESP32 #2) | MPU6050 tilt sensor, ESP-NOW sender |

## Modes

| Mode | How it drives |
|---|---|
| **Optical** | Autonomous obstacle avoidance using the two front ultrasonic sensors (proportional steering); the IR sensor triggers a reverse-and-turn escape on very close objects |
| **Hand** | Tilt the glove; MPU6050 angles are sent to the car over ESP-NOW as left/right motor speeds |
| **Web** | The car creates its own WiFi network; a phone browser controls it at `192.168.4.1` |

One push button on the car cycles Optical → Hand → Web. Three colored LEDs
indicate the active mode (green = Optical, yellow = Hand, blue = Web by
default).

## Hardware

| Qty | Part |
|---|---|
| 2 | ESP32 DevKit V1 (30-pin) |
| 1 | L298N dual motor driver |
| 4 | DC gear motors (2 left in parallel, 2 right in parallel) |
| 2 | HC-SR04 ultrasonic sensors |
| 1 | IR obstacle sensor (TCRT5000 / LM393 type) |
| 1 | MPU6050 (GY-521) accelerometer module |
| 3 | Mode indicator LEDs (green / yellow / blue) + 220–330 Ω resistors |
| 1 | Push button |
| — | Battery pack, switch, wires, chassis |

Pin map and wiring details: [`docs/pinout.md`](docs/pinout.md).

## Repository layout

```
Car/
├── car/
│   └── main/                  ESP32 #1 — car firmware (MicroPython)
│       ├── main.py            entry point, boot, button, mode switching
│       ├── config.py          all pins and constants
│       ├── protocol.py        ESP-NOW message (same as hand/main/protocol.py)
│       ├── drivers/
│       │   ├── ir/ir.py       IR bumper: IrSensor class
│       │   ├── leds/leds.py   Mode LEDs: ModeLeds class
│       │   ├── motors/
│       │   │   └── motors.py  L298N: Motor class (-100..100 %)
│       │   └── ultrasonic/
│       │       └── ultrasonic.py  HC-SR04: Ultrasonic class
│       ├── modes/
│       │   ├── hand/mode_hand.py      ESP-NOW commands -> motors
│       │   ├── optical/mode_optical.py  obstacle avoidance
│       │   └── web/mode_web.py        browser commands -> motors
│       ├── net/
│       │   ├── link/link.py           WiFi AP + ESP-NOW receiver
│       │   └── web_server/web_server.py  HTTP + WebSocket server
│       └── web/
│           └── index.html     control page (loaded from the device filesystem)
│
├── hand/
│   └── main/                  ESP32 #2 — glove firmware (MicroPython)
│       ├── main.py            read MPU, map angles, send ESP-NOW
│       ├── config.py          pins, deadzone, send rate, CAR_MAC
│       ├── protocol.py        same CarMsg as the car
│       ├── drivers/
│       │   └── mpu/mpu.py     MPU6050 angle driver
│       └── net/
│           └── link/link.py   ESP-NOW sender
│
├── docs/
│   ├── pinout.md              wiring tables
│   ├── ARCHITECTURE.md        how the software is built
│   └── esp-now-link.md        detailed hand <-> car communication
│
└── README.md
```

The firmware tree mirrors the original C++ project (`car/main/...`,
`hand/main/...`). Each folder is a MicroPython package (the source includes
empty `__init__.py` files), and the contents of each `main/` folder are copied
to the corresponding board's root so `/main.py` runs at boot.

## Flash MicroPython and upload the firmware

Requirements:

- **MicroPython for ESP32** v1.24.1 or newer on both boards (latest stable
  recommended). `espnow` exists since v1.21, but v1.24.1 fixes ESP32 WLAN
  channel configuration in AP mode, which the ESP-NOW link relies on.
  Download the generic ESP32 firmware from
  <https://micropython.org/download/ESP32_GENERIC/>.
- `esptool` for the initial MicroPython install, and `mpremote` (recent
  version, supporting `cp -r`) to copy the firmware folders onto the boards:
  `pip install esptool mpremote`.

### 1. Install MicroPython (once per board)

Car board on `/dev/ttyUSB0`, hand board on `/dev/ttyUSB1` — adjust ports as
needed. For a 4 MB DevKit V1, write the firmware at offset `0x1000`:

```bash
esptool.py --chip esp32 --port /dev/ttyUSB0 erase_flash
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 460800 \
    write_flash -z 0x1000 ESP32_GENERIC-<version>.bin
```

(On esptool v5 the command is `esptool` instead of `esptool.py`.)

### 2. Copy the project files

No build step is needed: MicroPython runs `main.py` automatically at boot.
Copy the contents of each `main/` folder to the board root, preserving the
package directories (`drivers/`, `modes/`, `net/`, `web/`). If a board still
has the old flat layout, remove the old loose `.py`/`index.html` files or
erase flash first.

Car board:

```bash
mpremote connect /dev/ttyUSB0 cp -r car/main/* :
mpremote connect /dev/ttyUSB0 reset
```

Hand board:

```bash
mpremote connect /dev/ttyUSB1 cp -r hand/main/* :
mpremote connect /dev/ttyUSB1 reset
```

On Linux, your user needs access to the serial ports (usually the `dialout`
group). To edit a file on the board, connect with `mpremote connect
/dev/ttyUSB0`; Ctrl-D soft-resets and runs `main.py`.

### First start

1. Upload the car firmware and watch the serial output (115200 baud) at boot.
   It prints the car's **STA MAC address** and starts a WiFi access point named
   `Car-01`.
2. The hand ships with `CAR_MAC` set to the ESP-NOW **broadcast** address, so
   the radio link works without any configuration. For a targeted (unicast)
   link, copy the car's STA MAC into `hand/main/config.py` and upload the hand
   files again.
3. Upload the hand firmware. **Hold the glove still for about half a second**
   at power-up: the MPU driver learns that pose as "flat".
4. Keep both boards on the same WiFi channel (channel 6, set in both
   `car/main/config.py` and `hand/main/config.py`).

More details: [`docs/esp-now-link.md`](docs/esp-now-link.md).

## How to use

### Optical (default)

Power the car. It starts in **OPTICAL** mode and drives around on its own,
steering between obstacles. The green mode LED is lit.

### Hand

1. Power the hand board and hold it still during boot (~0.5 s).
2. Short-press the car button once: the yellow HAND mode LED lights.
3. Tilt forward/back to drive, tilt left/right to steer. Flat hand = stop.
4. If a direction is inverted, flip `PITCH_SIGN` or `ROLL_SIGN` in
   `hand/main/config.py` and upload the file again.

If no ESP-NOW packet arrives for 500 ms (glove off, out of range, empty
battery), the car stops automatically. The car board's built-in LED stays on
while the hand link is connected and turns off when the link disconnects.

### Web

1. Short-press the car button until the blue WEB mode LED lights.
2. On a phone, connect to WiFi **`Car-01`**, password **`12345678`**.
3. Open **`http://192.168.4.1`**.
4. Hold the arrow buttons to drive; the slider sets the speed.

The page is reachable in every mode, but the car only obeys it in **WEB**
mode. The page sends a heartbeat 10 times per second; if the phone sleeps or
the page is closed, the car stops within 500 ms.

### Mode button

A short press cycles **OPTICAL → HAND → WEB → OPTICAL**. Keep the button held
to stop the motors immediately; release it to resume the selected mode. The
matching mode LED stays lit: green for Optical, yellow for Hand, blue for Web.

## Project status

| Part | Status |
|---|---|
| Pin map / config | done (`car/main/config.py`, `hand/main/config.py`) |
| ESP-NOW message format | done (`car/main/protocol.py`, `hand/main/protocol.py`) |
| Motor driver | done (`car/main/drivers/motors/motors.py`) |
| Ultrasonic driver | done (`car/main/drivers/ultrasonic/ultrasonic.py`) |
| IR driver | done (`car/main/drivers/ir/ir.py`) |
| Mode LEDs | done (`car/main/drivers/leds/leds.py`) |
| MPU6050 driver | done (`hand/main/drivers/mpu/mpu.py`) |
| ESP-NOW link (both boards) | done (`net/link/link.py` on each board) |
| Web server + page | done (`car/main/net/web_server/web_server.py`, `car/main/web/index.html`) |
| Optical mode | done (`car/main/modes/optical/mode_optical.py`) |
| Hand mode | done (`car/main/modes/hand/mode_hand.py`, 500 ms timeout) |
| Web mode | done (`car/main/modes/web/mode_web.py`, 500 ms timeout) |
| `main.py` | done on both boards (`car/main/main.py`, `hand/main/main.py`) |
| Hardware test | not run yet |

## Safety notes

- The car stops automatically if no ESP-NOW packet arrives for 500 ms in hand
  mode.
- The same 500 ms stop applies in web mode when the browser stops sending.
- Always power the motors from the battery, never from the ESP32 3.3 V pin.
- HC-SR04 ECHO outputs 5 V — use a resistor divider before the ESP32.
- All boards must share a common ground.

## Documentation

- [Pinout and wiring](docs/pinout.md)
- [Architecture](docs/ARCHITECTURE.md)
- [ESP-NOW link explained](docs/esp-now-link.md)
