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


def _detect_gravity_axis(ax, ay, az):
    """Return (axis, sign) for the axis closest to gravity at rest."""
    abs_x = abs(ax)
    abs_y = abs(ay)
    abs_z = abs(az)
    if abs_x >= abs_y and abs_x >= abs_z:
        return ('x', 1 if ax >= 0.0 else -1)
    if abs_y >= abs_x and abs_y >= abs_z:
        return ('y', 1 if ay >= 0.0 else -1)
    return ('z', 1 if az >= 0.0 else -1)


def _raw_angles_deg(ax, ay, az, gravity_axis, gravity_sign):
    """Compute (pitch_deg, roll_deg) relative to the detected gravity axis.

    Choosing the two axes perpendicular to gravity avoids atan2(0, 0)
    gimbal lock and 100-degree sensitivity spikes when the MPU is mounted
    vertically or upside-down.
    """
    if gravity_axis == 'x':
        gx = ax if gravity_sign > 0 else -ax
        pitch = math.atan2(-az, gx) * RAD_TO_DEG
        roll = math.atan2(ay, gx) * RAD_TO_DEG
        return (pitch, roll)

    if gravity_axis == 'y':
        gy = ay if gravity_sign > 0 else -ay
        pitch = math.atan2(-ax, gy) * RAD_TO_DEG
        roll = math.atan2(az, gy) * RAD_TO_DEG
        return (pitch, roll)

    gz = az if gravity_sign > 0 else -az
    pitch = math.atan2(-ax, math.sqrt(ay * ay + az * az)) * RAD_TO_DEG
    roll = math.atan2(ay, gz) * RAD_TO_DEG
    return (pitch, roll)


def _wrap_deg(angle):
    """Wrap angle difference into [-180, 180] degrees."""
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle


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
        self.gravity_axis = 'z'
        self.gravity_sign = 1
        self.last_accel = (0.0, 0.0, 0.0)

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

        return self.calibrate()

    def calibrate(self):
        """Capture the current hand pose as neutral (0 deg pitch/roll)."""
        if self.i2c is None:
            return False

        ax_sum = 0.0
        ay_sum = 0.0
        az_sum = 0.0
        count = 0
        for _ in range(CALIBRATION_SAMPLES):
            accel = self._read_accel()
            if accel is not None:
                ax, ay, az = accel
                ax_sum += ax
                ay_sum += ay
                az_sum += az
                count += 1
            time.sleep_ms(CALIBRATION_DELAY_MS)
        if count == 0:
            return False

        ax_avg = ax_sum / count
        ay_avg = ay_sum / count
        az_avg = az_sum / count
        self.last_accel = (ax_avg, ay_avg, az_avg)
        self.gravity_axis, self.gravity_sign = _detect_gravity_axis(
            ax_avg, ay_avg, az_avg)
        self.pitch_offset, self.roll_offset = _raw_angles_deg(
            ax_avg, ay_avg, az_avg, self.gravity_axis, self.gravity_sign)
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

        self.last_accel = accel
        ax, ay, az = accel
        raw_pitch, raw_roll = _raw_angles_deg(
            ax, ay, az, self.gravity_axis, self.gravity_sign)
        pitch = _wrap_deg(raw_pitch - self.pitch_offset)
        roll = _wrap_deg(raw_roll - self.roll_offset)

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

    def raw_accel(self):
        return self.last_accel

    def offsets(self):
        return (self.pitch_offset, self.roll_offset)

    def gravity_ref(self):
        sign = '+' if self.gravity_sign > 0 else '-'
        return self.gravity_axis.upper() + sign

    def scan(self):
        """Return detected I2C device addresses on the configured pins."""
        if self.i2c is None:
            self.i2c = I2C(
                0,
                sda=Pin(self.sda_pin),
                scl=Pin(self.scl_pin),
                freq=I2C_FREQ_HZ,
            )
        try:
            return self.i2c.scan()
        except OSError:
            return []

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
