# Pinout and wiring

Boards: **ESP32 DevKit V1 (30-pin)**.

Rules that always apply:

- GPIO **6–11** are connected to the flash chip — never use them.
- GPIO **34–39** are **input-only** (no output, no internal pull-up).
- All grounds (ESP32, L298N, sensors, battery) must be connected together.
- Never feed 5 V into an ESP32 GPIO. Use a divider on HC-SR04 ECHO.

## Car board (ESP32 #1)

Header sides are as seen from the top with the USB connector at the bottom:
**left** is the `EN`/`VIN` header, **right** is the `3V3`/`D23` header.
The motor driver and mode button use the left header; the ultrasonic and IR
sensors and the LCD use the right header.

| GPIO | Header | Function | Notes |
|---:|---|---|---|
| 32 | left | L298N **ENB** (left PWM) | remove the ENB jumper |
| 33 | left | L298N **left IN1** | |
| 25 | left | L298N **left IN2** | |
| 14 | left | L298N **ENA** (right PWM) | remove the ENA jumper |
| 27 | left | L298N **right IN1** | |
| 26 | left | L298N **right IN2** | |
| 19 | right | Ultrasonic **left TRIG** | |
| 16 | right | Ultrasonic **left ECHO** | needs divider |
| 18 | right | Ultrasonic **right TRIG** | |
| 17 | right | Ultrasonic **right ECHO** | needs divider |
| 23 | right | IR sensor **OUT** | front bumper |
| 21 | right | LCD **SDA** | I2C |
| 22 | right | LCD **SCL** | I2C |
| 13 | left | Mode button | to GND, internal pull-up |
| GND | — | common ground | L298N, sensors, LCD, battery |

Firmware constants: `car/main/config.py`.

### L298N

- Battery goes to the screw terminal `+12V` / `GND` (7.4–12 V for 4 motors).
- L298N GND must be connected to ESP32 GND.
- The 5 V output of the L298N can power the ESP32 **only** if the battery is
  at least ~7.4 V. Otherwise power the ESP32 separately.
- Remove the **ENA and ENB jumpers**: the ESP32 drives those pins with PWM.
- Signal names follow `config.py`: the left side uses **ENB** with `L_IN1` /
  `L_IN2`, the right side uses **ENA** with `R_IN1` / `R_IN2`. On the L298N,
  ENB pairs with **IN3/IN4** and ENA pairs with **IN1/IN2**.
- Left channel: both left motors wired in parallel. Right channel: both right
  motors in parallel.
- If one side spins the wrong way, swap that side's two motor wires (or swap
  its IN1/IN2 pins in `config.py`).

### Ultrasonic HC-SR04 (x2)

- VCC to **5 V**, GND to GND.
- TRIG connects directly to the ESP32.
- ECHO is a **5 V output**. Use a divider before the ESP32:

```
HC-SR04 ECHO ──[ 1 kΩ ]──┬── ESP32 GPIO 16 / 17
                          │
                       [ 2 kΩ ]
                          │
                         GND
```

That gives `5 V × 2 / (1 + 2) ≈ 3.3 V`.

- Mount at **10–15 cm height**, front-left and front-right.
- Angle each sensor **15–20° outward** (not more — 30° leaves a blind spot
  straight ahead). Both sensors must point roughly forward.

### IR sensor

- VCC 3.3 V (or 5 V if the module requires it), GND, OUT to GPIO 23.
- If you power the module from 5 V, its OUT can also be 5 V: add a divider
  like the ultrasonic ECHO one before GPIO 23.
- The default config expects **active LOW** (`IR_DETECTED_LEVEL = 0`).
  If your module does the opposite, change that constant.
- Mounted at the **front center**, a few cm above the floor.
- Turn the potentiometer so the LED lights only for objects within a few cm.
  This sensor is a **last-resort bumper**, not a range finder.

### LCD 16x2 with I2C backpack

- VCC **5 V**, GND, SDA → GPIO 21, SCL → GPIO 22.
- Address is usually `0x27`; some modules use `0x3F`. Change `LCD_I2C_ADDR`
  in `config.py` if the screen stays blank.
- If the screen is blank but powered, turn the **contrast potentiometer** on
  the back of the backpack.
- Keep SDA/SCL wires short.

### Mode button

- One side to **GPIO 13**, the other to **GND**.
- Internal pull-up is enabled in firmware; a short press cycles the mode.

## Hand board (ESP32 #2)

| GPIO | Function | Notes |
|---:|---|---|
| 21 | MPU6050 **SDA** | I2C |
| 22 | MPU6050 **SCL** | I2C |
| 3.3 V | MPU6050 **VCC** | do not use 5 V |
| GND | MPU6050 **GND** | |

- Address `0x68` (AD0 tied low, default on GY-521 boards).
- Most GY-521 modules already have I2C pull-ups.
- Mount the MPU rigidly to the glove. Its axis signs depend on orientation;
  if a direction is inverted, flip `PITCH_SIGN` or `ROLL_SIGN` in
  `hand/main/config.py` (no need to edit the mapping code).
- Power the hand board from a small battery/power bank (USB) — it is wireless.
- Hold the glove still during boot: the driver captures the neutral pose.

## Network settings

| Setting | Value | Where |
|---|---|---|
| Car WiFi AP SSID | `Car-01` | `car/main/config.py` |
| Car WiFi AP password | `12345678` | `car/main/config.py` |
| WiFi channel | `6` | both configs |
| ESP-NOW rate | 50 packets/s | `SEND_INTERVAL_MS = 20` |
| Link safety timeout | 500 ms | `LINK_TIMEOUT_MS` |
| Hand target MAC | broadcast by default | `CAR_MAC` in `hand/main/config.py` |

The hand defaults to the broadcast address so the link works without copying
anything. For a targeted link, set `CAR_MAC` in `hand/main/config.py` to the car's
**STA MAC** as a 6-byte value (the car prints it at boot). See
[`esp-now-link.md`](esp-now-link.md).
