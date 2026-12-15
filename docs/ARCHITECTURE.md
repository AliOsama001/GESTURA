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
    bool update();     // one filtered sample; false if read failed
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
| tilt forward 30° | 60 / 60 | straight |
| forward + slight right | 80 / 40 | right curve |
| tilt right 45° only | 100 / -100 | spin in place |
| tilt back 30° | -60 / -60 | reverse |

4. Fill in `magic`, `seq`, and `esp_now_send()`.

Signs of pitch/roll depend on MPU mounting; they are corrected with
`PITCH_SIGN` / `ROLL_SIGN` in `hand/main/config.hpp`, not by editing the
mapping math.

## 7. Car runtime design

### Boot

1. Initialize drivers: motors, ultrasonic, IR, LCD.
2. Initialize `Link` (WiFi AP+STA, channel 6, ESP-NOW receiver, callback).
3. Initialize `WebServer` (HTTP + WebSocket, serves `/` and `/ws`).
4. Start in **Optical** mode; show it on the LCD.

### Main loop

```
loop every ~20 ms:
    if button pressed (debounced):
        stop motors
        next mode
        update LCD

    if button held:
        stop motors
        continue

    switch mode:
        optical -> autonomous update
        hand    -> apply latest CarMsg (stop on 500 ms silence)
        web     -> apply latest web command (stop on timeout)

    update LCD status line
    vTaskDelay(20 ms)
```

The loop is the **only place** that calls `motor.set_speed()`, through the
active mode class. The ESP-NOW callback and HTTP handlers only store the
latest command and timestamp.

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

The embedded page opens a WebSocket to `/ws` and sends text commands
`left,right`:

```
"60,60"    forward at 60 %
"-60,60"   spin left
"0,0"      stop
```

The page sends a heartbeat 10 times per second even when idle, so the same
500 ms safety timeout also works for the browser. If the phone sleeps, the
page closes, or WiFi drops, the car stops.

The page uses hold-to-drive buttons, a speed slider, arrow/WASD keys on a
desktop, and a stop button. It lives in `web/index.html` and is embedded
into the firmware by `EMBED_FILES`, so no internet or file system is needed.

### Mode switching

A single button on GPIO 4 cycles **Optical → Hand → Web → Optical**. A short
press is debounced by 200 ms. Switching modes always stops the motors first,
so no stale command survives a switch. Holding the button keeps the motors
stopped until it is released. The LCD shows the mode on line 1 and live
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
- Default target: **broadcast** (`FF:FF:FF:FF:FF:FF`). The hand adds it as a
  peer (ESP-NOW requires the broadcast address in the peer list) and sends
  without knowing the car's address, so the link works with zero configuration.
- Optional targeted mode: set `CAR_MAC` to the car's **STA MAC** (printed at
  boot). The hand then adds it as a unicast peer instead.

### Link API

```cpp
// car/main/net/link/link.hpp
class Link {
public:
    bool init();
    bool read(CarMsg* out);       // true if a new valid packet arrived
    bool connected() const;       // packet within LINK_TIMEOUT_MS
    const uint8_t* sta_mac() const;
};

// hand/main/net/link/link.hpp
class Link {
public:
    bool init(const uint8_t car_mac[6], uint8_t channel);
    bool send(const CarMsg& msg);
};

// car/main/net/web_server/web_server.hpp
class WebServer {
public:
    bool init();                     // HTTP :80 + WebSocket /ws
    bool read(int* left, int* right); // newest browser command
    bool connected() const;          // command within LINK_TIMEOUT_MS
};
```

### Callback discipline

The ESP-NOW receive callback runs in the WiFi task:

```cpp
void Link::on_recv(const esp_now_recv_info_t*, const uint8_t* data, int len) {
    if (len != sizeof(CarMsg)) return;

    CarMsg msg;
    std::memcpy(&msg, data, sizeof(msg));
    if (msg.magic != CAR_MSG_MAGIC) return;

    latest_ = msg;
    has_new_ = true;
    last_packet_ticks_ = xTaskGetTickCount();
}
```

No hardware calls, no blocking. The callback has no `this` pointer, so it
stores into static members of the single `Link` object; `read()` copies the
packet and clears the flag. At 50 packets/s a lost duplicate is harmless —
the 500 ms timeout is the real safety net.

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
| `CAR_MAC` | broadcast | unicast MAC optional |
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
| Own LCD driver | No external component dependency; PCF8574 mapping is fixed and understood |
| IR as front bumper | Catches very close objects the ultrasonic sensors can miss; short range by nature |
| Broadcast ESP-NOW by default | Works with zero MAC configuration; switch `CAR_MAC` to the car's STA MAC for a targeted link |
| Separate IDF projects | Each board builds, flashes, and fails independently |

## 11. Build and deployment

```bash
cd car  && idf.py set-target esp32 && idf.py build flash monitor
cd hand && idf.py set-target esp32 && idf.py build flash monitor
```

Two USB ports, two monitors. Requires ESP-IDF **v5.3 or newer** (tested with
v6.1). The link uses `esp_now_recv_info_t`; the car also needs the split
`esp_driver_gpio` / `esp_driver_ledc` components and the legacy I2C driver.
WebSocket support is enabled by `CONFIG_HTTPD_WS_SUPPORT=y` in
`car/sdkconfig.defaults`. See the README for the first-start setup.

## 12. Status

| Area | State |
|---|---|
| Drivers (car + hand) | implemented |
| `protocol.hpp` | implemented |
| `docs/` | pinout, link, architecture |
| `net/link` | implemented and wired into both mains |
| `net/web_server` | implemented (HTTP + WebSocket) |
| `modes/optical` | implemented (proportional + escape) |
| `modes/hand` | implemented (speeds + 500 ms timeout) |
| `modes/web` | implemented (speeds + 500 ms timeout) |
| `main.cpp` | implemented on both boards |
| `web/index.html` | implemented, embedded in the binary |
| Build | car and hand compile for `esp32` |
| Hardware test | not run yet |

Next step: flash both boards and verify motors, sensors, mode button, glove
direction signs, and the WiFi/web link on real hardware. The firmware builds
cleanly, but no motor or sensor has been exercised in this environment.
