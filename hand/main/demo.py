import time

import config
import control
from drivers.button.button import Button
from drivers.mpu.mpu import Mpu


def _axis_hint(pitch, roll, deadzone):
    """Describe which raw MPU axis is currently tilted past deadzone."""
    hints = []
    if abs(pitch) > deadzone:
        hints.append("pitch+" if pitch > 0 else "pitch-")
    if abs(roll) > deadzone:
        hints.append("roll+" if roll > 0 else "roll-")
    return ",".join(hints) if hints else "flat"


def _orientation_note(ax, ay, az):
    if az >= 0.7:
        return "chip facing UP"
    if az <= -0.7:
        return "chip facing DOWN (upside-down)"
    if ax >= 0.7 or ax <= -0.7:
        return "chip vertical (X-axis along gravity)"
    if ay >= 0.7 or ay <= -0.7:
        return "chip vertical (Y-axis along gravity)"
    return "chip angled at rest"


def _init_mpu_with_diagnostics(mpu):
    while True:
        print("demo: hold the glove still (flat): calibrating MPU6050...")
        if mpu.init():
            return
        print("demo: MPU6050 NOT found at 0x%02X (SDA=GPIO%d, SCL=GPIO%d)" % (
            config.MPU6050_ADDR, config.PIN_I2C_SDA, config.PIN_I2C_SCL))
        addrs = mpu.scan()
        if addrs:
            hex_list = ", ".join("0x%02X" % a for a in addrs)
            print("demo: I2C scan found: %s" % hex_list)
            if 0x69 in addrs and config.MPU6050_ADDR != 0x69:
                print("demo: tip -> set MPU6050_ADDR = 0x69 in config.py")
        else:
            print("demo: I2C scan found no devices - check wiring & 3.3 V")
        print("demo: retrying in 2 s...")
        time.sleep_ms(2000)


def run(mpu=None, reset_btn=None):
    """Print live MPU6050 angles, raw accel, and mapped direction without driving."""
    print("========================================")
    print("  HAND DEMO MODE (MPU6050 direction)")
    print("  ESP-NOW motor driving is DISABLED.")
    print("========================================")

    if mpu is None:
        mpu = Mpu(config.PIN_I2C_SDA, config.PIN_I2C_SCL, config.MPU6050_ADDR)
    if reset_btn is None:
        reset_btn = Button(config.PIN_RESET_BUTTON, config.BUTTON_DEBOUNCE_MS)
        reset_btn.init()

    _init_mpu_with_diagnostics(mpu)

    ax, ay, az = mpu.raw_accel()
    pitch_off, roll_off = mpu.offsets()
    print("demo: MPU6050 ready (%s, gravity=%s)" % (
        _orientation_note(ax, ay, az), mpu.gravity_ref()))
    print("demo: rest accel (g): ax=%+.2f ay=%+.2f az=%+.2f" % (ax, ay, az))
    print("demo: neutral offsets: pitch=%+.1f deg, roll=%+.1f deg" % (
        pitch_off, roll_off))
    print("demo: config -> SWAP_AXES=%s, PITCH_SIGN=%+.1f, ROLL_SIGN=%+.1f" % (
        config.SWAP_AXES, config.PITCH_SIGN, config.ROLL_SIGN))
    print("demo: press button (GPIO%d -> GND) anytime to reset zero pose." % (
        config.PIN_RESET_BUTTON))
    print("demo: tilt FORWARD / BACK / LEFT / RIGHT and watch the output.")
    print("demo: set DEMO_MODE = False in config.py when ready to drive.")

    print_every = config.DEMO_PRINT_INTERVAL_MS // config.SEND_INTERVAL_MS
    if print_every < 1:
        print_every = 1

    tick = 0
    read_err_logged = False
    shaper = control.DriveShaper()

    while True:
        if reset_btn.pressed():
            shaper.reset()
            print("demo: reset button pressed - hold still: recalibrating...")
            if mpu.calibrate():
                ax, ay, az = mpu.raw_accel()
                pitch_off, roll_off = mpu.offsets()
                print("demo: neutral reset (%s, gravity=%s): pitch=%+.1f deg, roll=%+.1f deg" % (
                    _orientation_note(ax, ay, az), mpu.gravity_ref(),
                    pitch_off, roll_off))
            else:
                print("demo: recalibration failed - check MPU6050 wiring")
            tick = print_every
            time.sleep_ms(config.SEND_INTERVAL_MS)
            continue

        ok = mpu.update()
        if not ok:
            shaper.reset()
            if not read_err_logged:
                print("demo: MPU read failed - check I2C wiring")
                read_err_logged = True
        else:
            read_err_logged = False
            left, right, throttle, steer = shaper.update(
                mpu.pitch(), mpu.roll())

        tick += 1
        if tick >= print_every:
            tick = 0
            if ok:
                pitch = mpu.pitch()
                roll = mpu.roll()
                ax, ay, az = mpu.raw_accel()
                direction = control.direction_label(throttle, steer)
                hint = _axis_hint(pitch, roll, config.ANGLE_DEADZONE_DEG)
                print(
                    "raw[pitch:%+5.1f roll:%+5.1f] (%-13s) "
                    "acc(%+.2f,%+.2f,%+.2f) -> %-14s (L%+4d R%+4d)"
                    % (pitch, roll, hint, ax, ay, az, direction, left, right)
                )

        time.sleep_ms(config.SEND_INTERVAL_MS)
