import time

import config
import protocol
from drivers.mpu.mpu import Mpu
from net.link.link import Link


# =====================================================
#  Hand / glove entry point
#
#  Every SEND_INTERVAL_MS:
#    1. read the filtered pitch and roll
#    2. convert each angle to a speed (-100..100)
#    3. mix throttle + steer into left/right motor speeds
#    4. send one CarMsg over ESP-NOW
# =====================================================

def _clamp_speed(value):
    if value > 100:
        return 100
    if value < -100:
        return -100
    return value


def _lround(value):
    """Round half away from zero, like C lroundf()."""
    if value >= 0:
        return int(value + 0.5)
    return -int(-value + 0.5)


# 0 inside the deadzone, then linear up to +/-100 at MAX_TILT_DEG.
def _angle_to_speed(angle_deg):
    a = angle_deg
    if a > 90.0:
        a = 90.0
    if a < -90.0:
        a = -90.0

    magnitude = abs(a)
    if magnitude <= config.ANGLE_DEADZONE_DEG:
        return 0

    span = config.MAX_TILT_DEG - config.ANGLE_DEADZONE_DEG
    speed = (magnitude - config.ANGLE_DEADZONE_DEG) * 100.0 / span
    if speed > 100.0:
        speed = 100.0

    return _lround(-speed if a < 0.0 else speed)


def main():
    mpu = Mpu(config.PIN_I2C_SDA, config.PIN_I2C_SCL, config.MPU6050_ADDR)
    link = Link()

    # Hold the glove still while the MPU learns the neutral position
    # (about 0.5 s).
    print("hand: hold the glove still: calibrating MPU6050...")
    mpu_ok = mpu.init()
    if not mpu_ok:
        print("hand: MPU6050 not found at 0x%02X - sending stop commands"
              % config.MPU6050_ADDR)
        print("hand: check SDA=GPIO%d SCL=GPIO%d and the 3.3 V supply"
              % (config.PIN_I2C_SDA, config.PIN_I2C_SCL))
    else:
        print("hand: MPU6050 ready")

    link_ok = link.init(config.CAR_MAC, config.WIFI_CHANNEL)
    if not link_ok:
        print("hand: ESP-NOW init failed - see the error above")

    print("hand: sending every %d ms" % config.SEND_INTERVAL_MS)

    seq = 0
    log_counter = 0
    send_error_logged = False
    mpu_error_logged = False

    while True:
        left = 0
        right = 0

        if mpu_ok:
            # A failed read sends 0/0: never keep driving on stale angles.
            if mpu.update():
                mpu_error_logged = False

                # Flip the sign constants in config.py if the car reacts
                # in the wrong direction.
                throttle = _angle_to_speed(config.PITCH_SIGN * mpu.pitch())
                steer = _angle_to_speed(config.ROLL_SIGN * mpu.roll())

                left = _clamp_speed(throttle + steer)
                right = _clamp_speed(throttle - steer)
            elif not mpu_error_logged:
                print("hand: MPU read failed - sending stop commands")
                mpu_error_logged = True

        msg = protocol.pack_msg(left, right, seq)
        seq = (seq + 1) & 0xFF

        if link_ok:
            if link.send(msg):
                send_error_logged = False
            elif not send_error_logged:
                print("hand: esp_now_send failed - check the channel (%d)"
                      % config.WIFI_CHANNEL)
                send_error_logged = True

        log_counter += 1
        if log_counter >= 50:   # once per second at 50 Hz
            log_counter = 0
            print("hand: pitch %+.1f  roll %+.1f  ->  L%d R%d" % (
                mpu.pitch(), mpu.roll(), left, right))

        time.sleep_ms(config.SEND_INTERVAL_MS)


main()
