# Architecture

How the smart car project is put together: the two boards, the firmware
modules, the data flow, and the design decisions behind them.

Companion documents:

- [`pinout.md`](pinout.md) — wiring and pin map
- [`esp-now-link.md`](esp-now-link.md) — detailed hand ↔ car radio link

## 1. System overview

The project uses **two independent ESP32 firmware projects**. They are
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

Each board is a complete ESP-IDF project with its own `CMakeLists.txt`,
`sdkconfig.defaults`, and `main/` component.

```
car/main/
├── main.cpp              entry point: init, button, mode loop
├── config.hpp            all pins + behaviour constants
├── protocol.hpp          CarMsg (identical copy in hand/)
├── drivers/
│   ├── motors/           Motor class (one per side)
│   ├── ultrasonic/       Ultrasonic class (one per sensor)
│   ├── ir/               IrSensor class
│   └── lcd/              Lcd class (HD44780 over PCF8574)
├── modes/
│   ├── optical/          autonomous obstacle avoidance
│   ├── hand/             ESP-NOW drive
│   └── web/              browser drive
├── net/
│   ├── link/             ESP-NOW receiver
│   └── web_server/       HTTP + WebSocket server
└── web/index.html        control page, embedded into the binary

hand/main/
├── main.cpp              init, read MPU, map angles, send
├── config.hpp            pins, deadzone, max tilt, send rate, CAR_MAC
├── protocol.hpp          same CarMsg
├── drivers/mpu/          Mpu class (accelerometer angles)
└── net/link/             ESP-NOW sender
```

**Layering rule:** drivers touch hardware, modes contain behaviour, net
handles radio/HTTP, `main.cpp` wires everything together. A driver never
includes a mode; a mode never talks to ESP-NOW directly.

## 4. Driver APIs (implemented)

Each hardware unit is a class so it can be instantiated, tested, and reused.

### Car

```cpp
// motors/motors.hpp
class Motor {
    Motor(int en_pin, int in1_pin, int in2_pin);
    void init();
    void set_speed(int percent);   // -100..100, 0 = stop
    void stop();
};

// ultrasonic/ultrasonic.hpp
class Ultrasonic {
    Ultrasonic(int trig_pin, int echo_pin);
    void init();
    int  read_cm();                // -1 = no response, capped at 400 cm
};

// ir/ir.hpp
class IrSensor {
    IrSensor(int pin);
    void init();
    bool blocked();                // true = obstacle very close
};

// lcd/lcd.hpp
class Lcd {
    Lcd(int sda_pin, int scl_pin, int addr);
    void init();
    void print(int row, const char* text);   // pads to 16 chars
    void clear();
};
```

Implementation notes:

- **Motor** uses LEDC PWM at 1 kHz, 10-bit duty. The first object takes LEDC
  channel 0, the second channel 1, automatically. Only one shared timer is
  configured.
- **Ultrasonic** busy-waits on the echo pulse with microsecond timing. A
  file-level timestamp enforces 60 ms between triggers across *both*
  sensors, preventing crosstalk.
- **IrSensor** is a one-pin digital read, active level from config.
- **Lcd** implements the HD44780 4-bit protocol itself over I2C (PCF8574
  backpack); no external library.

### Hand

```cpp
// drivers/mpu/mpu.hpp
class Mpu {
    Mpu(int sda_pin, int scl_pin, int addr);
    bool init();       // wake, configure, self-level (~0.5 s)
    void update();     // one filtered sample
    float pitch() const;   // forward/back tilt, degrees
    float roll() const;    // left/right tilt, degrees
};
```

The MPU driver uses the accelerometer only. Angles:

```
roll  = atan2(ay, az)
pitch = atan2(-ax, sqrt(ay² + az²))
```

A low-pass filter (`0.8·old + 0.2·new`) removes jitter. `init()` averages
50 samples to learn the neutral pose, so the glove's natural hold becomes
0°. This avoids gyro drift entirely; the trade-off is that fast wrist
flicks are not tracked precisely (acceptable for this car).

## 5. Message protocol

One struct, defined identically in both projects:

```cpp
struct CarMsg {
    uint8_t magic;   // 0xC5 — reject garbage packets
    int8_t  left;    // -100..100
    int8_t  right;   // -100..100
    uint8_t seq;     // increments every packet (debug only)
};                   // exactly 4 bytes (static_assert)
```

The hand computes **motor speeds**, not angles, and sends them. The car does
no angle math — it just applies `left`/`right`. This keeps the car side
simple and the packet tiny.

## 6. Hand control pipeline

Every `SEND_INTERVAL_MS` (20 ms → 50 Hz):

1. `mpu.update()` — fresh filtered pitch/roll.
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
| tilt forward 30° | 60 / 60 | straight |
| forward + slight right | 80 / 40 | right curve |
| tilt right 45° only | 100 / -100 | spin in place |
| tilt back 30° | -60 / -60 | reverse |

4. Fill in `magic`, `seq`, and `esp_now_send()`.

Signs of pitch/roll depend on MPU mounting; they are corrected in this
mapping, not in the driver.

## 7. Car runtime design

### Boot

1. Initialize drivers: motors, ultrasonic, IR, LCD.
2. Initialize `Link` (WiFi AP+STA, channel 6, ESP-NOW receiver, callback).
3. Initialize `WebServer` (HTTP + WebSocket, serves `/` and status).
4. Start in **Optical** mode; show it on the LCD.

### Main loop

```
loop every ~20 ms:
    if button pressed (debounced):
        stop motors
        next mode
        update LCD

    switch mode:
        optical -> autonomous update
        hand    -> apply latest CarMsg (stop on 500 ms silence)
        web     -> apply latest web command (stop on timeout)

    update LCD status line
    vTaskDelay(20 ms)
```

The loop is the **only place** that calls `motor.set_speed()`. The ESP-NOW
callback and HTTP handlers only store the latest command and timestamp.

### Mode behaviour

**Optical**

Proportional steering: both distances feed one equation, so the car arcs
around obstacles instead of stop-and-turn.

```
if escaping                                  -> continue reverse/turn phase
if ir_front.blocked()                        -> escape (reverse, then spin right)

left  = us_left.read_cm()                    (~60 ms)
right = us_right.read_cm()                   (~60 ms)

if either reading == -1                      -> stop ("SENSOR ERR")
if left <= 20 cm and right <= 20 cm          -> escape (reverse, then spin right)

nearest = min(left, right)
base    = DEFAULT_SPEED * (nearest - 20) / (60 - 20)   clamped 0..DEFAULT_SPEED
steer   = 0.8 * (right - left)                         clamped +/-50

left_speed  = clamp(base + steer, -100, 100)
right_speed = clamp(base - steer, -100, 100)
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
keep moving until the phase time is up. The LCD line 2 shows
`L.. R.. left/right` so the equation can be watched live.

**Hand**

Apply the newest valid `CarMsg`. If none within `LINK_TIMEOUT_MS` (500 ms),
stop. This protects against glove power loss or out-of-range.

**Web**

Browser sends commands over WebSocket (buttons: forward/back/left/right,
speed slider, stop). Same timeout rule applies if the browser disappears.

### Mode switching

A single button on GPIO 4 cycles **Optical → Hand → Web → Optical**.
Debounce is 200 ms. Switching modes always stops the motors first, so no
stale command survives a switch. The LCD shows the mode on line 1 and live
status on line 2 (distance / link state / IP).

## 8. Network architecture

### Car: AP + STA at the same time

- `WIFI_MODE_APSTA`
- **AP** interface: SSID `Car-01`, serves the web page at `192.168.4.1`.
- **STA** interface: used by ESP-NOW (it never joins a router).
- Fixed **channel 6** — the AP dictates the channel; ESP-NOW inherits it.

### Hand: STA only, no connection

- `WIFI_MODE_STA`, started but never connected.
- Explicit `esp_wifi_set_channel(6)` so it transmits on the car's channel.
- Peer = car's **STA MAC** (not the AP MAC). The car prints its STA MAC at
  boot; it is copied into `hand/main/config.hpp` as `CAR_MAC`.

### Callback discipline

The ESP-NOW receive callback runs in the WiFi task:

```cpp
void on_recv(...) {
    if (len != sizeof(CarMsg)) return;
    if (msg.magic != CAR_MSG_MAGIC) return;
    g_latest = msg;
    g_last_packet_ms = xTaskGetTickCount();
}
```

No hardware calls, no blocking. A file-private `Link*` pointer bridges the
C callback into the C++ class.

Deep dive: [`esp-now-link.md`](esp-now-link.md).

## 9. Configuration

All magic numbers live in each board's `config.hpp`.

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
| `LINK_TIMEOUT_MS` | 500 | ESP-NOW safety stop |
| `BUTTON_DEBOUNCE_MS` | 200 | mode button |
| `LCD_I2C_ADDR` | 0x27 | try 0x3F if blank |
| `IR_DETECTED_LEVEL` | 0 | active LOW module |

### Hand

| Constant | Value | Meaning |
|---|---|---|
| `ANGLE_DEADZONE_DEG` | 8 | ignore small tilts |
| `MAX_TILT_DEG` | 45 | full speed angle |
| `SEND_INTERVAL_MS` | 20 | 50 Hz packets |
| `MPU6050_ADDR` | 0x68 | GY-521 default |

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
| Own LCD driver | No external component dependency; PCF8574 mapping is fixed and understood |
| IR as front bumper | Catches very close objects the ultrasonic sensors can miss; short range by nature |
| Separate IDF projects | Each board builds, flashes, and fails independently |

## 11. Build and deployment

```bash
cd car  && idf.py set-target esp32 && idf.py build flash monitor
cd hand && idf.py set-target esp32 && idf.py build flash monitor
```

Two USB ports, two monitors. Requires ESP-IDF v5.x. See the README for the
first-start MAC address step.

## 12. Status

| Area | State |
|---|---|
| Drivers (car + hand) | implemented, not yet compiled on hardware |
| `protocol.hpp` | implemented |
| `docs/` | pinout, link, architecture |
| `net/link` | empty |
| `net/web_server` | empty |
| `modes/optical` | implemented (proportional + escape) |
| `modes/hand`, `modes/web` | empty |
| `main.cpp` | car done (optical + placeholders), hand empty |
| `web/index.html` | empty |

Next steps: link (both boards) → temporary test mains → hand mode →
web mode → mode button and final LCD integration.
