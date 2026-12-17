# =====================================================
#  Hand board (ESP32 #2) — all pins in one place
# =====================================================

# ---- MPU6050 over I2C ----
PIN_I2C_SDA = 21
PIN_I2C_SCL = 22
MPU6050_ADDR = 0x68

# ---- WiFi / ESP-NOW ----
WIFI_CHANNEL = 6

# Car STA MAC address. Broadcast by default so the link works without
# any configuration; replace with the MAC the car prints at boot for
# a targeted (unicast) link, for example:
#   CAR_MAC = bytes([0x24, 0x6F, 0x28, 0xAA, 0xBB, 0xCC])
CAR_MAC = b'\xff\xff\xff\xff\xff\xff'

# ---- Behaviour ----
ANGLE_DEADZONE_DEG = 8.0    # ignore small tilts
MAX_TILT_DEG       = 45.0   # 45 deg = full speed
SEND_INTERVAL_MS   = 20     # 50 packets per second

# Direction signs. If the car drives the wrong way, flip one of these:
#   tilt forward but car reverses  -> PITCH_SIGN = -1
#   tilt right but car turns left  -> ROLL_SIGN  = -1
PITCH_SIGN = 1.0
ROLL_SIGN  = 1.0
