import time

import config
import control
import demo
import protocol
from drivers.button.button import Button
from drivers.mpu.mpu import Mpu
from net.link.link import Link


# =====================================================
#  Hand / glove entry point
#
#  When config.DEMO_MODE is True:
#    runs demo.run() to inspect MPU6050 direction on serial
#    without sending drive commands to the car.
#
#  Otherwise, every SEND_INTERVAL_MS:
#    1. check reset button (GPIO12 -> GND) to re-zero neutral pose
#    2. read the filtered pitch and roll
#    3. map axes/signs and mix throttle + steer into left/right speeds
#    4. send one CarMsg over ESP-NOW
# =====================================================

def main():
    mpu = Mpu(config.PIN_I2C_SDA, config.PIN_I2C_SCL, config.MPU6050_ADDR)
    reset_btn = Button(config.PIN_RESET_BUTTON, config.BUTTON_DEBOUNCE_MS)
    reset_btn.init()

    if config.DEMO_MODE:
        demo.run(mpu, reset_btn)
        return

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
        print("hand: MPU6050 ready (gravity=%s)" % mpu.gravity_ref())

    link_ok = link.init(config.CAR_MAC, config.WIFI_CHANNEL)
    if not link_ok:
        print("hand: ESP-NOW init failed - see the error above")

    print("hand: reset button on GPIO%d -> GND (re-zeros direction)"
          % config.PIN_RESET_BUTTON)
    print("hand: sending every %d ms" % config.SEND_INTERVAL_MS)

    seq = 0
    log_counter = 0
    send_error_logged = False
    mpu_error_logged = False
    shaper = control.DriveShaper()

    while True:
        if reset_btn.pressed():
            shaper.reset()
            # Send stop first so the car halts during recalibration (~0.5 s).
            msg = protocol.pack_msg(0, 0, seq)
            seq = (seq + 1) & 0xFF
            if link_ok:
                link.send(msg)

            print("hand: reset button pressed - hold still: recalibrating...")
            mpu_ok = mpu.calibrate() if mpu_ok else mpu.init()
            if mpu_ok:
                pitch_off, roll_off = mpu.offsets()
                print("hand: neutral reset (pitch=%+.1f deg, roll=%+.1f deg)"
                      % (pitch_off, roll_off))
            else:
                print("hand: MPU6050 recalibration failed - sending stop commands")
            time.sleep_ms(config.SEND_INTERVAL_MS)
            continue

        left = 0
        right = 0

        if reset_btn.is_down():
            # Holding the reset button keeps the car stopped until released.
            shaper.reset()
        elif mpu_ok:
            # A failed read sends 0/0: never keep driving on stale angles.
            if mpu.update():
                mpu_error_logged = False
                left, right, _, _ = shaper.update(mpu.pitch(), mpu.roll())
            else:
                shaper.reset()
                if not mpu_error_logged:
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


if __name__ == '__main__':
    main()
