import time
from machine import Pin

import config
from drivers.ir.ir import IrSensor
from drivers.lcd.lcd import Lcd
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

    lcd = Lcd(config.PIN_I2C_SDA, config.PIN_I2C_SCL, config.LCD_I2C_ADDR)

    motor_left.init()
    motor_right.init()
    us_left.init()
    us_right.init()
    ir_front.init()
    lcd.init()

    lcd.print(0, "ESP32 CAR")
    lcd.print(1, "starting...")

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
        motor_left, motor_right, us_left, us_right, ir_front, lcd)
    hand_mode = ModeHand(motor_left, motor_right, radio_link, lcd)
    web_mode = ModeWeb(motor_left, motor_right, web_server, lcd)

    modes = (
        ("OPTICAL", optical),
        ("HAND", hand_mode),
        ("WEB", web_mode),
    )
    current = 0

    def enter_mode(index):
        name, mode = modes[index]
        motor_left.stop()
        motor_right.stop()
        lcd.print(0, "MODE: " + name)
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
