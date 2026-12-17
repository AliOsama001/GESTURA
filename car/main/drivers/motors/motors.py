from machine import Pin, PWM

import config

# PWM duty is expressed as a 16-bit value (0..65535).
PWM_MAX_DUTY = 65535


# One motor side of the L298N (EN + IN1 + IN2).
# Create one object per side and call init() once:
#
#   motor_left = Motor(PIN_MOTOR_L_EN, PIN_MOTOR_L_IN1, PIN_MOTOR_L_IN2)
#   motor_right = Motor(PIN_MOTOR_R_EN, PIN_MOTOR_R_IN1, PIN_MOTOR_R_IN2)
#
#   motor_left.init()
#   motor_right.init()
#
#   motor_left.set_speed(60)    # 60% forward
#   motor_left.set_speed(-40)   # 40% backward
#   motor_left.set_speed(0)     # stop
class Motor:
    def __init__(self, en_pin, in1_pin, in2_pin):
        self.en_pin = en_pin
        self.in1_pin = in1_pin
        self.in2_pin = in2_pin
        self.in1 = None
        self.in2 = None
        self.pwm = None

    def init(self):
        self.in1 = Pin(self.in1_pin, Pin.OUT)
        self.in2 = Pin(self.in2_pin, Pin.OUT)
        # Each PWM() gets its own LEDC channel automatically.
        self.pwm = PWM(Pin(self.en_pin), freq=config.MOTOR_PWM_FREQ_HZ)
        self.pwm.duty_u16(0)
        self.set_speed(0)

    def set_speed(self, percent):
        """percent: -100..100 (negative = backward, 0 = stop)."""
        if percent > 100:
            percent = 100
        elif percent < -100:
            percent = -100

        if percent > 0:
            self.in1.value(1)
            self.in2.value(0)
        elif percent < 0:
            self.in1.value(0)
            self.in2.value(1)
        else:
            self.in1.value(0)
            self.in2.value(0)

        speed = -percent if percent < 0 else percent
        duty = speed * PWM_MAX_DUTY // 100
        self.pwm.duty_u16(duty)

    def stop(self):
        self.set_speed(0)
