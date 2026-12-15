#include <cstdint>

#include "config.hpp"

#include "drivers/ir/ir.hpp"
#include "drivers/lcd/lcd.hpp"
#include "drivers/motors/motors.hpp"
#include "drivers/ultrasonic/ultrasonic.hpp"
#include "modes/hand/mode_hand.hpp"
#include "modes/optical/mode_optical.hpp"
#include "modes/web/mode_web.hpp"
#include "net/link/link.hpp"
#include "net/web_server/web_server.hpp"

#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// =====================================================
//  Car entry point
//
//  Boot:  drivers -> ESP-NOW + WiFi AP -> web server -> optical mode
//  Button cycles:  OPTICAL -> HAND -> WEB -> OPTICAL
//
//  The ESP-NOW link and the web server always run. The selected mode
//  decides which input is allowed to drive the motors.
// =====================================================

namespace {
constexpr char TAG[] = "car";
}

// ---- Hardware objects ----
static Motor motor_left(PIN_MOTOR_L_EN, PIN_MOTOR_L_IN1, PIN_MOTOR_L_IN2);
static Motor motor_right(PIN_MOTOR_R_EN, PIN_MOTOR_R_IN1, PIN_MOTOR_R_IN2);

static Ultrasonic us_left(PIN_US_LEFT_TRIG, PIN_US_LEFT_ECHO);
static Ultrasonic us_right(PIN_US_RIGHT_TRIG, PIN_US_RIGHT_ECHO);

static IrSensor ir_front(PIN_IR_FRONT);

static Lcd lcd(PIN_I2C_SDA, PIN_I2C_SCL, LCD_I2C_ADDR);

// ---- Network objects ----
static Link radio_link;
static WebServer web_server;

// ---- Modes ----
enum class Mode { OPTICAL, HAND, WEB };

static Mode current_mode = Mode::OPTICAL;

static ModeOptical optical(motor_left, motor_right, us_left, us_right,
                           ir_front, lcd);
static ModeHand hand(motor_left, motor_right, radio_link, lcd);
static ModeWeb web_mode(motor_left, motor_right, web_server, lcd);

static Mode next_mode(Mode mode) {
    switch (mode) {
        case Mode::OPTICAL: return Mode::HAND;
        case Mode::HAND:    return Mode::WEB;
        default:            return Mode::OPTICAL;
    }
}

static void set_mode(Mode next) {
    motor_left.stop();
    motor_right.stop();
    current_mode = next;

    switch (current_mode) {
        case Mode::OPTICAL:
            lcd.print(0, "MODE: OPTICAL");
            optical.start();
            break;

        case Mode::HAND:
            lcd.print(0, "MODE: HAND");
            hand.start();
            break;

        case Mode::WEB:
            lcd.print(0, "MODE: WEB");
            web_mode.start();
            break;
    }
}

// One-shot debounced press: true on the first loop where the button is
// seen down. Holding it down does not repeat.
static bool mode_button_pressed(bool down) {
    static bool was_down = false;
    static int64_t last_press_us = 0;

    int64_t now = esp_timer_get_time();
    bool pressed = false;

    if (down && !was_down &&
        (now - last_press_us) >= (int64_t)BUTTON_DEBOUNCE_MS * 1000) {
        last_press_us = now;
        pressed = true;
    }

    was_down = down;
    return pressed;
}

extern "C" void app_main(void) {
    motor_left.init();
    motor_right.init();
    us_left.init();
    us_right.init();
    ir_front.init();
    lcd.init();

    lcd.print(0, "ESP32 CAR");
    lcd.print(1, "starting...");

    if (!radio_link.init()) {
        ESP_LOGE(TAG,
                 "ESP-NOW/WiFi init failed - HAND and WEB modes will not work");
    }
    if (!web_server.init()) {
        ESP_LOGE(TAG,
                 "web server init failed - http://192.168.4.1 will not open");
    }

    // Mode button: GPIO 4 to GND, internal pull-up.
    gpio_config_t btn_cfg = {};
    btn_cfg.mode = GPIO_MODE_INPUT;
    btn_cfg.pin_bit_mask = 1ULL << PIN_MODE_BUTTON;
    btn_cfg.pull_up_en = GPIO_PULLUP_ENABLE;
    gpio_config(&btn_cfg);

    ESP_LOGI(TAG, "ready - button cycles OPTICAL -> HAND -> WEB");
    set_mode(Mode::OPTICAL);

    while (true) {
        bool down = gpio_get_level((gpio_num_t)PIN_MODE_BUTTON) == 0;

        if (mode_button_pressed(down)) {
            set_mode(next_mode(current_mode));
        }

        // Holding the button keeps the car stopped, including while
        // an optical-mode sensor read is in progress.
        if (down) {
            motor_left.stop();
            motor_right.stop();
            vTaskDelay(pdMS_TO_TICKS(10));
            continue;
        }

        switch (current_mode) {
            case Mode::OPTICAL:
                optical.update();
                break;

            case Mode::HAND:
                hand.update();
                break;

            case Mode::WEB:
                web_mode.update();
                break;
        }

        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
