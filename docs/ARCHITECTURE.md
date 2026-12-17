# Architecture

How the smart car project is put together: the two boards, the firmware
modules, the data flow, and the design decisions behind them.

Companion documents:

- [`pinout.md`](pinout.md) — wiring and pin map
- [`esp-now-link.md`](esp-now-link.md) — detailed hand ↔ car radio link

## 1. System overview

The project uses **two independent ESP32 MicroPython firmwares**. They are
separate because the glove must be wireless and the boards have very
different jobs.

```
        ┌─────────────────────────────┐        ┌─────────────────────────────┐
        │   HAND BOARD (ESP32 #2)     │        │   CAR BOARD (ESP32 #1)      │
        │                             │        │                             │
        │  MPU6050                    │        │  L298N → 4 motors           │
        │    │ pitch/roll             │        │  HC-SR04 ×2 (front L/R)     │
        │    ▼                        │        │  IR bumper (front center)   │
        │  angle → left/right  ───────┼─ESP-NOW┼─▶ mode logic                │
        │  (50 packets/s)             │ 4 bytes│  LCD 16x2 (status)          │
        │                             │        │  Button (mode select)       │
        │                             │        │  WiFi AP → web page         │
        └─────────────────────────────┘        └─────────────────────────────┘
```

ESP-NOW is a direct board-to-board WiFi link: no router, no IP addresses,
~1–2 ms latency. It coexists with the car's WiFi access point used by web
mode because both share the same radio and channel.

## 2. Hardware responsibilities

| Board | Peripherals |
|---|---|
| Car | 4 motors via one L298N (left pair / right pair), 2× HC-SR04, 1× IR obstacle sensor, 16x2 I2C LCD, mode button, WiFi AP |
| Hand | 1× MPU6050 accelerometer, battery, ESP-NOW sender |

The hand board has **no LCD and no web server** — it only measures tilt and
transmits.

## 3. Firmware layout

Each board is a MicroPython package tree that mirrors the original
C++/ESP-IDF layout (`car/main/...`, `hand/main/...`). The contents of each
`main/` folder are copied to the board's filesystem root, so MicroPython
executes `/main.py` at boot; there is no compile step. Every directory on the
board contains an empty `__init__.py` to mark it as a package (omitted from
the tree below).

```
car/
└── main/
    ├── main.py                    entry point: init, button, mode loop
    ├── config.py                  all pins + behaviour constants
    ├── protocol.py                CarMsg pack/unpack (identical copy in hand/)
    ├── drivers/
    │   ├── ir/ir.py               IrSensor class
    │   ├── lcd/lcd.py             Lcd class (HD44780 over PCF8574)
    │   ├── motors/motors.py       Motor class (one per side)
    │   └── ultrasonic/ultrasonic.py  Ultrasonic class (one per sensor)
    ├── modes/
    │   ├── hand/mode_hand.py      ESP-NOW drive
    │   ├── optical/mode_optical.py  autonomous obstacle avoidance
    │   └── web/mode_web.py        browser drive
    ├── net/
    │   ├── link/link.py           WiFi AP + ESP-NOW receiver
    │   └── web_server/web_server.py  HTTP + WebSocket server
    └── web/
        └── index.html             control page, read from the device filesystem

hand/
└── main/
    ├── main.py                    init, read MPU, map angles, send
    ├── config.py                  pins, deadzone, max tilt, send rate, CAR_MAC
    ├── protocol.py                same CarMsg
    ├── drivers/
    │   └── mpu/mpu.py             Mpu class (accelerometer angles)
    └── net/
        └── link/link.py           ESP-NOW sender
```

**Layering rule:** drivers touch hardware, modes contain behaviour, net
handles radio/HTTP, `main.py` wires everything together. A driver never
imports a mode; a mode never talks to ESP-NOW directly.

## 4. Driver APIs (implemented)

Each hardware unit is a class so it can be instantiated, tested, and reused.

### Car

```python
# drivers/motors/motors.py
class Motor:
    def __init__(self, en_pin, in1_pin, in2_pin): ...
    def init(self): ...
    def set_speed(self, percent):   # -100..100, 0 = stop
    def stop(self): ...

# drivers/ultrasonic/ultrasonic.py
class Ultrasonic:
    def __init__(self, trig_pin, echo_pin): ...
    def init(self): ...
    def read_cm(self):              # -1 = no response, capped at 400 cm

# drivers/ir/ir.py
class IrSensor:
    def __init__(self, pin): ...
    def init(self): ...
    def blocked(self):              # True = obstacle very close

# drivers/lcd/lcd.py
class Lcd:
    def __init__(self, sda_pin, scl_pin, addr): ...
    def init(self): ...
    def print(self, row, text):     # pads to 16 chars
    def clear(self): ...
```

Implementation notes:

- **Motor** uses `machine.PWM` (LEDC) at 1 kHz. Duty is scaled with
  `duty_u16()` over 0..65535. MicroPython allocates a separate LEDC channel
  for each `PWM` object automatically.
- **Ultrasonic** busy-waits on the echo pulse with `time.ticks_us()` /
  `time.sleep_us()`. A module-level timestamp enforces 60 ms between
  triggers across *both* sensors, preventing crosstalk.
- **IrSensor** is a one-pin digital `machine.Pin` read, active level from
  `config.py`.
- **Lcd** implements the HD44780 4-bit protocol itself over `machine.I2C`
  (PCF8574 backpack); no external library.

### Hand

```python
# drivers/mpu/mpu.py
class Mpu:
    def __init__(self, sda_pin, scl_pin, addr): ...
    def init(self):       # wake, configure, self-level (~0.5 s)
    def update(self):     # one filtered sample; False if read failed
    def pitch(self):      # forward/back tilt, degrees
    def roll(self):       # left/right tilt, degrees
```

The MPU driver uses the accelerometer only. Angles:

```
roll  = atan2(ay, az)
pitch = atan2(-ax, sqrt(ay² + az²))
```

A low-pass filter (`0.8·old + 0.2·new`) removes jitter. `init()` averages
50 samples to learn the neutral pose, so the glove's natural hold becomes
0°. This avoids gyro drift entirely; the trade-off is that fast wrist
flicks are not tracked precisely (acceptable for this car). I2C errors are
caught and reported as `False`/`None` instead of crashing the firmware.

## 5. Message protocol

One layout, defined identically in both projects using `struct` format
`<BbbB`:

```python
CAR_MSG_MAGIC = 0xC5
_FORMAT = '<BbbB'

def pack_msg(left, right, seq):
    return struct.pack(_FORMAT, CAR_MSG_MAGIC, left, right, seq & 0xFF)
```

| Byte | Field | Meaning |
|---:|---|---|
| 0 | `magic` (uint8) | `0xC5` — reject garbage packets |
| 1 | `left` (int8) | -100..100 |
| 2 | `right` (int8) | -100..100 |
| 3 | `seq` (uint8) | increments every packet (debug only) |

The hand computes **motor speeds**, not angles, and sends them. The car does
no angle math — it just applies `left`/`right`. This keeps the car side
simple and the packet tiny.

## 6. Hand control pipeline

Every `SEND_INTERVAL_MS` (20 ms → 50 Hz):

1. `mpu.update()` — fresh filtered pitch/roll. If the I2C read fails, the
   hand sends `0/0` for that packet instead of reusing stale angles.
2. Convert angle to a speed percentage:

```
angle_to_speed(a):
    if |a| < ANGLE_DEADZONE_DEG (8°)  -> 0
    else scale linearly to ±100 at MAX_TILT_DEG (45°)
```

3. Mix for differential steering, then clamp:

```
left  = clamp(throttle + steer, -100, 100)
right = clamp(throttle - steer, -100, 100)
```

| Hand action | left / right | Result |
|---|---|---|
| flat | 0 / 0 | stopped |
| tilt forward 30° | 59 / 59 | straight |
| forward + slight right | 80 / 40 | right curve |
| tilt right 45° only | 100 / -100 | spin in place |
| tilt back 30° | -59 / -59 | reverse |

4. Pack `magic`, `left`, `right`, `seq` and send it with
   `espnow.send(mac, msg, False)` through `Link.send()` (fire-and-forget, no
   ACK wait).

Signs of pitch/roll depend on MPU mounting; they are corrected with
`PITCH_SIGN` / `ROLL_SIGN` in `hand/main/config.py`, not by editing the
mapping math.

## 7. Car runtime design

### Boot

1. Initialize drivers: motors, ultrasonic, IR, LCD.
2. Initialize `Link` (WiFi AP+STA, channel 6, ESP-NOW receiver).
3. Initialize `WebServer` (non-blocking HTTP + WebSocket on port 80, serving
   `/` and `/ws`).
4. Start in **Optical** mode; show it on the LCD.

### Main loop

```
loop every ~20 ms:
    web_server.poll()          # always service HTTP/WebSocket

    if button pressed (debounced, one-shot):
        stop motors
        next mode
        update LCD
        call mode.start()

    if button held:
        stop motors
        sleep 10 ms
        continue

    switch mode:
        optical -> autonomous update
        hand    -> apply newest CarMsg (stop on 500 ms silence)
        web     -> apply newest web command (stop on timeout)

    sleep 20 ms
```

The loop is the **only place** that calls `motor.set_speed()`, through the
active mode class. `Link.read()` and `web_server.read()` only return stored
commands and timestamps; the WebSocket HTTP tasks never touch the motors.

### Mode behaviour

**Optical**

Proportional steering: both distances feed one equation, so the car arcs
around obstacles instead of stop-and-turn.

```
if escaping                                  -> continue reverse/turn phase
if ir_front.blocked()                        -> escape (reverse, then spin right)

left  = us_left.read_cm()                    (~60 ms gap + echo pulse)
right = us_right.read_cm()                   (~60 ms gap + echo pulse)

if either reading == -1                      -> stop ("SENSOR ERR")
if left <= 20 cm and right <= 20 cm          -> escape (reverse, then spin right)

nearest = min(left, right)
base    = DEFAULT_SPEED * (nearest - 20) / (60 - 20)   clamped 0..DEFAULT_SPEED
steer   = 0.8 * (right - left)                         clamped ±50

left_speed  = clamp(round(base + steer), -100, 100)
right_speed = clamp(round(base - steer), -100, 100)
```

| Situation | Result |
|---|---|
| both far | straight at full speed |
| one side closer | base drops, steering curves away |
| one side very close | base 0, steering spins in place |
| both close / IR hit | reverse 300 ms, then spin right 400 ms |

The 20 ms control loop cannot read both ultrasonic sensors quickly (each
read needs 60 ms spacing), so a normal decision takes ~130 ms. Escape
phases are non-blocking: `update()` returns immediately and the motors
keep moving until the phase time is up (tracked with `time.ticks_ms()`).
The LCD line 2 shows `L.. R.. left/right` so the equation can be watched
live.

**Hand**

Apply the newest valid `CarMsg`. If none within `LINK_TIMEOUT_MS` (500 ms),
stop. This protects against glove power loss or out-of-range. The receiver
drains all queued ESP-NOW packets on every `Link.read()` with `irecv(0)`,
keeping the newest one.

**Web**

The page at `web/index.html` opens a WebSocket to `/ws` and sends text commands
`left,right`:

```
"60,60"    forward at 60 %
"-60,60"   spin left
"0,0"      stop
```

`WebServer` is a small non-blocking TCP server polled from the main loop.
It serves `web/index.html` over HTTP, performs the RFC 6455 WebSocket handshake
(`Sec-WebSocket-Accept` via SHA-1 + Base64), unmasks client frames, answers
pings, and parses `left,right` text frames. It stores only the newest
command and its timestamp.

The page sends a heartbeat 10 times per second even when idle, so the same
500 ms safety timeout also works for the browser. If the phone sleeps, the
page closes, or WiFi drops, the car stops.

The page uses hold-to-drive buttons, a speed slider, arrow/WASD keys on a
desktop, and a stop button. It lives in `car/main/web/index.html` on the
device filesystem, so no internet is needed.

### Mode switching

A single button on GPIO 13 cycles **Optical → Hand → Web → Optical**. A short
press is debounced by 200 ms. Switching modes always stops the motors first,
so no stale command survives a switch. Holding the button keeps the motors
stopped until it is released. The LCD shows the mode on line 1 and live
status on line 2 (distance / link state / IP).

## 8. Network architecture

### Car: AP + STA at the same time

- Both `network.WLAN(AP_IF)` and `network.WLAN(STA_IF)` are active
  (MicroPython keeps ESP32 in AP+STA mode when both are activated).
- **AP** interface: SSID `Car-01`, password `12345678`, serves the web page
  at `192.168.4.1`.
- **STA** interface: used by ESP-NOW (it never joins a router).
- Fixed **channel 6** — set on both the AP config and `sta.config(channel=6)`;
  ESP-NOW inherits it. Power management is set to `PM_NONE` so the radio does
  not sleep between packets.

### Hand: STA only, no connection

- `network.WLAN(STA_IF)` started but never connected; AP interface disabled.
- `sta.config(channel=6)` so it transmits on the car's channel.
- Default target: **broadcast** (`b'\xff\xff\xff\xff\xff\xff'`). The hand
  adds it as a peer (`e.add_peer`) because ESP-NOW requires destination peers
  to be registered, even for broadcast, and sends without knowing the car's
  address, so the link works with zero configuration.
- Optional targeted mode: set `CAR_MAC` in `hand/main/config.py` to the car's
  **STA MAC** (printed at boot). The hand then adds it as a unicast peer
  instead.

### Link API

```python
# car/main/net/link/link.py
class Link:
    def init(self):                  # WiFi AP+STA, ESP-NOW, prints STA MAC
    def read(self):                  # newest (left, right) or None
    def connected(self):             # packet within LINK_TIMEOUT_MS
    # sta_mac attribute holds the 6-byte STA MAC

# hand/main/net/link/link.py
class Link:
    def init(self, car_mac, channel):   # STA + channel + peer registration
    def send(self, data):               # 4-byte packet over ESP-NOW

# car/main/net/web_server/web_server.py
class WebServer:
    def init(self):                     # HTTP :80 + WebSocket /ws
    def poll(self):                     # service connections (main loop)
    def read(self):                     # newest (left, right) or None
    def connected(self):                # command within LINK_TIMEOUT_MS
```

### Receive discipline

In MicroPython the car polls the ESP-NOW receive queue from the main loop
instead of using a callback:

```python
def read(self):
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
    ...
```

`irecv(0)` is non-blocking and reuses internal buffers, so polling every main
loop iteration is cheap and allocates very little. At 50 packets/s a lost
duplicate is harmless — the 500 ms timeout is the real safety net.

Deep dive: [`esp-now-link.md`](esp-now-link.md).

## 9. Configuration

All magic numbers live in each board's `config.py`.

### Car

| Constant | Value | Meaning |
|---|---|---|
| `MOTOR_PWM_FREQ_HZ` | 1000 | L298N PWM frequency |
| `DEFAULT_SPEED` | 60 | percent for optical/web defaults |
| `OBSTACLE_STOP_CM` | 20 | emergency stop distance |
| `OBSTACLE_SLOW_CM` | 60 | start slowing here |
| `OBSTACLE_STEER_GAIN` | 0.8 | speed % per cm difference |
| `OBSTACLE_STEER_MAX` | 50 | steering clamp |
| `ESCAPE_BACK_MS` | 300 | escape reverse phase |
| `ESCAPE_TURN_MS` | 400 | escape spin phase |
| `US_READ_GAP_MS` | 60 | anti-crosstalk gap |
| `LINK_TIMEOUT_MS` | 500 | ESP-NOW/web safety stop |
| `BUTTON_DEBOUNCE_MS` | 200 | mode button |
| `LCD_I2C_ADDR` | 0x27 | try 0x3F if blank |
| `IR_DETECTED_LEVEL` | 0 | active LOW module |
| `WIFI_AP_SSID` | `Car-01` | web-mode access point |
| `WIFI_AP_PASSWORD` | `12345678` | WPA2 (>= 8 chars) |
| `WIFI_CHANNEL` | 6 | must match the hand |

### Hand

| Constant | Value | Meaning |
|---|---|---|
| `ANGLE_DEADZONE_DEG` | 8 | ignore small tilts |
| `MAX_TILT_DEG` | 45 | full speed angle |
| `SEND_INTERVAL_MS` | 20 | 50 Hz packets |
| `MPU6050_ADDR` | 0x68 | GY-521 default |
| `WIFI_CHANNEL` | 6 | must match the car |
| `CAR_MAC` | broadcast bytes | unicast MAC optional |
| `PITCH_SIGN` | 1.0 | flip if forward/back is inverted |
| `ROLL_SIGN` | 1.0 | flip if left/right is inverted |

## 10. Design decisions

| Decision | Why |
|---|---|
| Two ESP32 boards | Glove must be untethered; separates motion sensing from motor noise and network load |
| ESP-NOW instead of WiFi UDP | No router, ~1–2 ms latency, works alongside the car's AP, no connection management |
| Speeds in the packet, not angles | Car stays dumb and simple; no duplicated calibration/mapping logic |
| Accelerometer-only angles | No gyro drift, enough for slow tilts; MPU6050 has no magnetometer for stable yaw anyway |
| 15–20° outward ultrasonic mounting | Wider field than parallel sensors, no blind center hole (30° would create one) |
| 60 ms trigger gap | Two HC-SR04 facing forward would otherwise hear each other |
| Class per driver | Each sensor is reusable/testable; two motors/sensors are just two objects |
| Own LCD driver | No external library dependency; PCF8574 mapping is fixed and understood |
| IR as front bumper | Catches very close objects the ultrasonic sensors can miss; short range by nature |
| Broadcast ESP-NOW by default | Works with zero MAC configuration; set `CAR_MAC` to the car's STA MAC for a targeted link |
| MicroPython instead of C++/ESP-IDF | No build toolchain; edit `.py` files directly on the board, easy to read and change |
| Polling instead of callbacks/tasks | Single-threaded cooperative design: the main loop owns the motors, ESP-NOW and HTTP are drained non-blockingly |
| Mirrored source layout | `car/main/` and `hand/main/` match the original C++ project structure; each board directory is a MicroPython package via `__init__.py` |

## 11. Build and deployment

No build step — just flash MicroPython once and upload the files:

```bash
# one-time firmware install
esptool.py --chip esp32 --port /dev/ttyUSB0 erase_flash
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 460800 \
    write_flash -z 0x1000 ESP32_GENERIC-<version>.bin

# car (contents of car/main/ -> board root, keeping package folders)
mpremote connect /dev/ttyUSB0 cp -r car/main/* :
mpremote connect /dev/ttyUSB0 reset

# hand (contents of hand/main/ -> board root, keeping package folders)
mpremote connect /dev/ttyUSB1 cp -r hand/main/* :
mpremote connect /dev/ttyUSB1 reset
```

Two USB ports, two serial monitors (115200 baud). Requires MicroPython
v1.24.1 or newer (fixes ESP32 AP channel config; `espnow` itself is available
since v1.21) with the ESP32 `machine`, `network`, `espnow`, `hashlib` and
`binascii` modules — all included in the standard ESP32 firmware. See the
README for the first-start setup.

## 12. Status

| Area | State |
|---|---|
| Drivers (car + hand) | implemented in MicroPython (`drivers/`) |
| `protocol.py` | implemented (`car/main/protocol.py`, `hand/main/protocol.py`) |
| `docs/` | pinout, link, architecture updated for MicroPython |
| `link.py` | implemented on both boards (`net/link/link.py`) |
| `web_server.py` | implemented (`net/web_server/web_server.py`, HTTP + WebSocket) |
| `mode_optical.py` | implemented (`modes/optical/mode_optical.py`, proportional + escape) |
| `mode_hand.py` | implemented (`modes/hand/mode_hand.py`, speeds + 500 ms timeout) |
| `mode_web.py` | implemented (`modes/web/mode_web.py`, speeds + 500 ms timeout) |
| `main.py` | implemented on both boards (`main/main.py`) |
| `index.html` | served from the device filesystem (`web/index.html`) |
| Hardware test | not run yet |

Next step: flash MicroPython, upload both boards, and verify motors, sensors,
mode button, glove direction signs, and the WiFi/web link on real hardware.
The Python sources pass syntax checks, but no motor or sensor has been
exercised in this environment.
