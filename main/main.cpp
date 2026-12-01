#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "imu_app.hpp"
#include "serial_protocol.hpp"
#include "uart_port.hpp"

namespace {

constexpr char kTag[] = "MAIN";

// 采样周期：10 ms，即 100 Hz
constexpr uint32_t kSamplePeriodMs = 10;

// 每 10 次采样打印一次日志
constexpr uint32_t kLogInterval = 10;

}  // namespace

extern "C" void app_main(void) {
    // 1. 初始化 UART
    ESP_ERROR_CHECK(uart_port_init());

    ESP_LOGI(kTag, "UART2 initialized");

    // 2. 初始化 IMU
    ESP_ERROR_CHECK(imu_app_init());

    // 3. 准备 IMU 数据
    imu_data_t imu_data = {};

    TickType_t last_wake_time = xTaskGetTickCount();
    uint32_t log_counter = 0;

    // 4. 周期采集并发送数据
    while (true) {
        esp_err_t err = imu_app_read(&imu_data);

        if (err == ESP_OK) {
            err = serial_protocol_send_imu_frame(&imu_data);

            if (err != ESP_OK) {
                ESP_LOGE(kTag, "Failed to send IMU data: %s", esp_err_to_name(err));
            }

            // 每 10 次采样打印一次日志
            ++log_counter;

            if (log_counter >= kLogInterval) {
                ESP_LOGI(kTag,
                         "Accel: X=%.2f Y=%.2f Z=%.2f g | "
                         "Gyro: X=%.2f Y=%.2f Z=%.2f dps",
                         imu_data.accel_x, imu_data.accel_y, imu_data.accel_z, imu_data.gyro_x,
                         imu_data.gyro_y, imu_data.gyro_z);

                log_counter = 0;
            }
        } else {
            ESP_LOGE(kTag, "Failed to read IMU data: %s", esp_err_to_name(err));
        }

        // 按固定周期执行，减少任务执行时间造成的采样漂移
        vTaskDelayUntil(&last_wake_time, pdMS_TO_TICKS(kSamplePeriodMs));
    }
}