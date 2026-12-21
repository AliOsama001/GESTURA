import time
from machine import Pin

import config
from drivers.ir.ir import IrSensor
from drivers.leds.leds import BuiltinLed, ModeLeds
from drivers.motors.motors import Motor
from drivers.ultrasonic.ultrasonic import Ultrasonic
from modes.hand.mode_hand import ModeHand
from modes.optical.mode_optical import ModeOptical
from modes.web.mode_web import ModeWeb
from net.link.link import Link
from net.web_server.web_server import WebServer


# =====================================================
#  Car entry point
#
#  Boot:  drivers -> ESP-NOW + WiFi AP -> web server -> optical mode
#  Button cycles:  OPTICAL -> HAND -> WEB -> OPTICAL
#
#  The ESP-NOW link and the web server always run. The selected mode
#  decides which input is allowed to drive the motors.
# =====================================================
def main():
    # ---- Hardware objects ----
    motor_left = Motor(
        config.PIN_MOTOR_L_EN, config.PIN_MOTOR_L_IN1, config.PIN_MOTOR_L_IN2)
    motor_right = Motor(
        config.PIN_MOTOR_R_EN, config.PIN_MOTOR_R_IN1, config.PIN_MOTOR_R_IN2)

    us_left = Ultrasonic(config.PIN_US_LEFT_TRIG, config.PIN_US_LEFT_ECHO)
    us_right = Ultrasonic(config.PIN_US_RIGHT_TRIG, config.PIN_US_RIGHT_ECHO)

    ir_front = IrSensor(config.PIN_IR_FRONT)

    mode_leds = ModeLeds(
        (config.PIN_LED_MODE_OPTICAL,
         config.PIN_LED_MODE_HAND,
         config.PIN_LED_MODE_WEB),
        config.LED_ON_LEVEL,
    )
    builtin_led = BuiltinLed(
        config.PIN_BUILTIN_LED, config.BUILTIN_LED_ON_LEVEL)

    motor_left.init()
    motor_right.init()
    us_left.init()
    us_right.init()
    ir_front.init()
    mode_leds.init()
    builtin_led.init()

    # ---- Network objects ----
    radio_link = Link()
    if not radio_link.init():
        print("car: ESP-NOW/WiFi init failed - HAND and WEB modes will not work")

    web_server = WebServer()
    if not web_server.init():
        print("car: web server init failed - http://192.168.4.1 will not open")

    # Mode button to GND, internal pull-up.
    button = Pin(config.PIN_MODE_BUTTON, Pin.IN, Pin.PULL_UP)

    # ---- Modes ----
    optical = ModeOptical(
        motor_left, motor_right, us_left, us_right, ir_front)
    hand_mode = ModeHand(motor_left, motor_right, radio_link, builtin_led)
    web_mode = ModeWeb(motor_left, motor_right, web_server)

    modes = (
        ("OPTICAL", optical),
        ("HAND", hand_mode),
        ("WEB", web_mode),
    )
    current = 0

    def enter_mode(index):
        _, mode = modes[index]
        motor_left.stop()
        motor_right.stop()
        builtin_led.off()
        mode_leds.show(index)
        mode.start()

    print("car: ready - button cycles OPTICAL -> HAND -> WEB")
    enter_mode(current)

    was_down = False
    last_press_ms = None

    while True:
        web_server.poll()

        down = button.value() == 0
        now = time.ticks_ms()

        # One-shot debounced press: only on the first loop where the
        # button is seen down. Holding it down does not repeat.
        if (down and not was_down and
                (last_press_ms is None or
                 time.ticks_diff(now, last_press_ms) >= config.BUTTON_DEBOUNCE_MS)):
            last_press_ms = now
            current = (current + 1) % len(modes)
            enter_mode(current)
        was_down = down

        # Holding the button keeps the car stopped, including while
        # an optical-mode sensor read is in progress.
        if down:
            motor_left.stop()
            motor_right.stop()
            time.sleep_ms(10)
            continue

        modes[current][1].update()
        time.sleep_ms(20)


main()
