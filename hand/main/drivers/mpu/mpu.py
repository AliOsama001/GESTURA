import math
import time
from machine import I2C, Pin

I2C_FREQ_HZ = 400000

# MPU6050 registers
REG_CONFIG = 0x1A
REG_ACCEL_CONFIG = 0x1C
REG_ACCEL_XOUT_H = 0x3B
REG_PWR_MGMT_1 = 0x6B

ACCEL_SCALE = 16384.0   # LSB per g at +/-2g
RAD_TO_DEG = 57.29578
FILTER_ALPHA = 0.8      # low-pass: 0..1, higher = smoother

CALIBRATION_SAMPLES = 50
CALIBRATION_DELAY_MS = 10


def _raw_pitch_deg(ax, ay, az):
    return math.atan2(-ax, math.sqrt(ay * ay + az * az)) * RAD_TO_DEG


def _raw_roll_deg(ay, az):
    return math.atan2(ay, az) * RAD_TO_DEG


# MPU6050 accelerometer: measures hand tilt.
# Angles come from the accelerometer only (enough for slow hand moves).
#
#   mpu = Mpu(PIN_I2C_SDA, PIN_I2C_SCL, MPU6050_ADDR)
#   if not mpu.init(): ...     # hold the hand still during init (~0.5 s)
#
#   every SEND_INTERVAL_MS:
#       if not mpu.update(): ...   # read failed
#       pitch = mpu.pitch()   # forward/back tilt, degrees
#       roll  = mpu.roll()    # left/right tilt, degrees
#
# Axis signs depend on how the MPU is mounted in the glove.
class Mpu:
    def __init__(self, sda_pin, scl_pin, addr):
        self.sda_pin = sda_pin
        self.scl_pin = scl_pin
        self.addr = addr
        self.i2c = None

        self.pitch_angle = 0.0
        self.roll_angle = 0.0
        self.pitch_offset = 0.0
        self.roll_offset = 0.0

    def init(self):
        """Returns False if the sensor does not answer.

        Also captures the "flat hand" reference (self-level).
        """
        self.i2c = I2C(
            0,
            sda=Pin(self.sda_pin),
            scl=Pin(self.scl_pin),
            freq=I2C_FREQ_HZ,
        )

        time.sleep_ms(50)   # sensor power-up

        if not self._write_reg(REG_PWR_MGMT_1, 0x00):   # wake up
            return False
        time.sleep_ms(50)
        self._write_reg(REG_CONFIG, 0x03)        # 44 Hz filter: less noise
        self._write_reg(REG_ACCEL_CONFIG, 0x00)  # +/-2g

        if self._read_accel() is None:
            return False

        # Self-level: average ~0.5 s of readings and treat that as neutral.
        pitch_sum = 0.0
        roll_sum = 0.0
        count = 0
        for _ in range(CALIBRATION_SAMPLES):
            accel = self._read_accel()
            if accel is not None:
                ax, ay, az = accel
                pitch_sum += _raw_pitch_deg(ax, ay, az)
                roll_sum += _raw_roll_deg(ay, az)
                count += 1
            time.sleep_ms(CALIBRATION_DELAY_MS)
        if count == 0:
            return False

        self.pitch_offset = pitch_sum / count
        self.roll_offset = roll_sum / count
        self.pitch_angle = 0.0
        self.roll_angle = 0.0
        return True

    def update(self):
        """Read one sample and update the filtered angles.

        Returns False if the sensor did not answer; the angles keep
        their previous values in that case.
        """
        accel = self._read_accel()
        if accel is None:
            return False

        ax, ay, az = accel
        pitch = _raw_pitch_deg(ax, ay, az) - self.pitch_offset
        roll = _raw_roll_deg(ay, az) - self.roll_offset

        # Low-pass filter to remove accelerometer jitter.
        self.pitch_angle = (
            FILTER_ALPHA * self.pitch_angle + (1.0 - FILTER_ALPHA) * pitch)
        self.roll_angle = (
            FILTER_ALPHA * self.roll_angle + (1.0 - FILTER_ALPHA) * roll)
        return True

    def pitch(self):
        return self.pitch_angle

    def roll(self):
        return self.roll_angle

    def _write_reg(self, reg, value):
        try:
            self.i2c.writeto_mem(self.addr, reg, bytes([value]))
            return True
        except OSError:
            return False

    def _read_accel(self):
        try:
            buf = self.i2c.readfrom_mem(self.addr, REG_ACCEL_XOUT_H, 6)
        except OSError:
            return None
        if len(buf) != 6:
            return None

        raw_x = (buf[0] << 8) | buf[1]
        raw_y = (buf[2] << 8) | buf[3]
        raw_z = (buf[4] << 8) | buf[5]
        if raw_x >= 0x8000:
            raw_x -= 0x10000
        if raw_y >= 0x8000:
            raw_y -= 0x10000
        if raw_z >= 0x8000:
            raw_z -= 0x10000
        return (raw_x / ACCEL_SCALE, raw_y / ACCEL_SCALE, raw_z / ACCEL_SCALE)
