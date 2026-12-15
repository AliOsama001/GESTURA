#include <cmath>
#include <cstdint>

#include "config.hpp"

#include "drivers/mpu/mpu.hpp"
#include "net/link/link.hpp"
#include "protocol.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// =====================================================
//  Hand / glove entry point
//
//  Every SEND_INTERVAL_MS:
//    1. read the filtered pitch and roll
//    2. convert each angle to a speed (-100..100)
//    3. mix throttle + steer into left/right motor speeds
//    4. send one CarMsg over ESP-NOW
// =====================================================

namespace {

constexpr char TAG[] = "hand";

static_assert(MAX_TILT_DEG > ANGLE_DEADZONE_DEG,
              "MAX_TILT_DEG must be greater than ANGLE_DEADZONE_DEG");

int clamp_speed(int value) {
    if (value > 100) return 100;
    if (value < -100) return -100;
    return value;
}

// 0 inside the deadzone, then linear up to +/-100 at MAX_TILT_DEG.
int angle_to_speed(float angle_deg) {
    float a = angle_deg;
    if (a > 90.0f) a = 90.0f;
    if (a < -90.0f) a = -90.0f;

    float magnitude = std::fabs(a);
    if (magnitude <= ANGLE_DEADZONE_DEG) {
        return 0;
    }

    float span = MAX_TILT_DEG - ANGLE_DEADZONE_DEG;
    float speed = (magnitude - ANGLE_DEADZONE_DEG) * 100.0f / span;
    if (speed > 100.0f) {
        speed = 100.0f;
    }

    return (int)std::lroundf(a < 0.0f ? -speed : speed);
}

}  // namespace

extern "C" void app_main(void) {
    Mpu mpu(PIN_I2C_SDA, PIN_I2C_SCL, MPU6050_ADDR);
    Link link;

    // Hold the glove still while the MPU learns the neutral position
    // (about 0.5 s).
    ESP_LOGI(TAG, "hold the glove still: calibrating MPU6050...");
    bool mpu_ok = mpu.init();
    if (!mpu_ok) {
        ESP_LOGE(TAG, "MPU6050 not found at 0x%02X - sending stop commands",
                 MPU6050_ADDR);
        ESP_LOGE(TAG, "check SDA=GPIO%d SCL=GPIO%d and the 3.3 V supply",
                 PIN_I2C_SDA, PIN_I2C_SCL);
    } else {
        ESP_LOGI(TAG, "MPU6050 ready");
    }

    bool link_ok = link.init(CAR_MAC, WIFI_CHANNEL);
    if (!link_ok) {
        ESP_LOGE(TAG, "ESP-NOW init failed - see the error above");
    }

    ESP_LOGI(TAG, "sending every %d ms", SEND_INTERVAL_MS);

    uint8_t seq = 0;
    int log_counter = 0;
    bool send_error_logged = false;
    bool mpu_error_logged = false;

    while (true) {
        int left = 0;
        int right = 0;

        if (mpu_ok) {
            // A failed read sends 0/0: never keep driving on stale angles.
            if (mpu.update()) {
                mpu_error_logged = false;

                // Flip the sign constants in config.hpp if the car reacts
                // in the wrong direction.
                int throttle = angle_to_speed(PITCH_SIGN * mpu.pitch());
                int steer = angle_to_speed(ROLL_SIGN * mpu.roll());

                left = clamp_speed(throttle + steer);
                right = clamp_speed(throttle - steer);
            } else if (!mpu_error_logged) {
                ESP_LOGW(TAG, "MPU read failed - sending stop commands");
                mpu_error_logged = true;
            }
        }

        CarMsg msg = {
            CAR_MSG_MAGIC,
            (int8_t)left,
            (int8_t)right,
            seq,
        };
        seq++;

        if (link_ok && !link.send(msg) && !send_error_logged) {
            ESP_LOGW(TAG, "esp_now_send failed - check the channel (%d)",
                     WIFI_CHANNEL);
            send_error_logged = true;
        }

        if (++log_counter >= 50) {   // once per second at 50 Hz
            log_counter = 0;
            ESP_LOGI(TAG, "pitch %+.1f  roll %+.1f  ->  L%d R%d",
                     mpu.pitch(), mpu.roll(), left, right);
        }

        vTaskDelay(pdMS_TO_TICKS(SEND_INTERVAL_MS));
    }
}
