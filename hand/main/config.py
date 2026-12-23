# =====================================================
#  Hand board (ESP32 #2) — all pins in one place
# =====================================================

# ---- MPU6050 over I2C ----
PIN_I2C_SDA = 21
PIN_I2C_SCL = 22
MPU6050_ADDR = 0x68

# ---- Reset / re-zero direction button (to GND, internal pull-up) ----
PIN_RESET_BUTTON = 12
BUTTON_DEBOUNCE_MS = 200

# ---- WiFi / ESP-NOW ----
WIFI_CHANNEL = 6

# Car STA MAC address. Broadcast by default so the link works without
# any configuration; replace with the MAC the car prints at boot for
# a targeted (unicast) link, for example:
#   CAR_MAC = bytes([0x24, 0x6F, 0x28, 0xAA, 0xBB, 0xCC])
CAR_MAC = b'\xff\xff\xff\xff\xff\xff'

# ---- Behaviour ----
DEMO_MODE              = False  # True: print MPU directions on serial (no driving)
DEMO_PRINT_INTERVAL_MS = 200    # demo serial log interval
ANGLE_DEADZONE_DEG     = 10.0   # ignore small tilts
MAX_TILT_DEG           = 55.0   # 55 deg = full speed
SEND_INTERVAL_MS       = 20     # 50 packets per second

# Progressive sensitivity & gradual ramping (per SEND_INTERVAL_MS tick).
# Lower curve blend gives gentler sensitivity on small tilts while still
# reaching 100% at MAX_TILT_DEG. Ramp limits prevent sudden full-step jumps.
THROTTLE_CURVE_BLEND   = 0.5    # 1.0 = linear, 0.0 = quadratic
STEER_CURVE_BLEND      = 0.0    # quadratic steering for gentle small turns
THROTTLE_RAMP_UP       = 4      # max %/tick accelerating (~0.5 s 0->100%)
THROTTLE_RAMP_DOWN     = 8      # max %/tick slowing toward 0
STEER_RAMP_UP          = 3      # max %/tick turning deeper (~0.66 s 0->100%)
STEER_RAMP_DOWN        = 6      # max %/tick straightening toward 0

# Axis mapping & direction signs.
# Use DEMO_MODE = True first to see which raw axis moves for each tilt:
#   tilting forward/back changes roll instead of pitch -> SWAP_AXES = True
#   tilt forward but car reverses / shows BACKWARD    -> PITCH_SIGN = -1.0
#   tilt right but car turns left / shows LEFT         -> ROLL_SIGN  = -1.0
SWAP_AXES  = False
PITCH_SIGN = -1.0
ROLL_SIGN  = 1.0
