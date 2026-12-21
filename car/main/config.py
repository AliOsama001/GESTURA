# =====================================================
#  Car board (ESP32 #1) — all pins in one place
# =====================================================

# ---- L298N motor driver (left pair / right pair) ----
# All six motor pins are on the LEFT header of the DevKit V1
# (the EN/VIN side, USB connector at the bottom).
PIN_MOTOR_L_EN  = 32   # ENB  (PWM)
PIN_MOTOR_L_IN1 = 33
PIN_MOTOR_L_IN2 = 25
PIN_MOTOR_R_EN  = 14   # ENA (PWM)
PIN_MOTOR_R_IN1 = 27
PIN_MOTOR_R_IN2 = 26

# ---- Ultrasonic HC-SR04: front-left + front-right, angled outward ----
# All sensor pins are on the RIGHT header (the 3V3/D23 side).
# (ECHO needs 5V -> 3.3V divider)
PIN_US_LEFT_TRIG  = 19
PIN_US_LEFT_ECHO  = 16
PIN_US_RIGHT_TRIG = 18
PIN_US_RIGHT_ECHO = 17

# ---- IR sensor: front center, very short range "bumper" ----
PIN_IR_FRONT = 23
IR_DETECTED_LEVEL = 0   # most modules go LOW on detection

# ---- Mode button (to GND, internal pull-up) ----
PIN_MODE_BUTTON = 13

# ---- Mode indicator LEDs (one per mode) ----
# Recommended colors: green = OPTICAL, yellow = HAND, blue = WEB.
# Default wiring is active low: 3.3 V -> resistor -> LED -> GPIO.
# For active-high LEDs (GPIO -> resistor -> LED -> GND) set LED_ON_LEVEL = 1.
PIN_LED_MODE_OPTICAL = 4
PIN_LED_MODE_HAND    = 5
PIN_LED_MODE_WEB     = 15
LED_ON_LEVEL = 0

# ---- Board built-in LED (HAND mode link indicator) ----
# Most ESP32 DevKit V1 boards have the built-in LED on GPIO 2, active high.
# It is on while the hand link is connected in HAND mode, off otherwise.
PIN_BUILTIN_LED = 2
BUILTIN_LED_ON_LEVEL = 1

# ---- WiFi AP (web mode) + ESP-NOW ----
WIFI_AP_SSID = "Car-01"
WIFI_AP_PASSWORD = "12345678"
WIFI_CHANNEL = 6

# ---- Behaviour ----
MOTOR_PWM_FREQ_HZ = 1000   # L298N is happy at 1 kHz
DEFAULT_SPEED     = 60     # percent, 0..100
OBSTACLE_STOP_CM  = 20     # optical: emergency distance
OBSTACLE_SLOW_CM  = 60     # optical: start slowing here
OBSTACLE_STEER_GAIN = 0.8  # speed % per cm difference
OBSTACLE_STEER_MAX  = 50   # steering cap
ESCAPE_BACK_MS    = 300    # optical: reverse phase
ESCAPE_TURN_MS    = 400    # optical: spin phase
US_READ_GAP_MS    = 60     # read sensors one at a time (no crosstalk)
LINK_TIMEOUT_MS   = 500    # hand/web mode: stop if no packet
BUTTON_DEBOUNCE_MS = 200
