#include "imu_app.hpp"

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "mpu6050.hpp"

namespace {

constexpr char kTag[] = "IMU";

// I2C 引脚
constexpr gpio_num_t kI2cSdaPin = GPIO_NUM_21;
constexpr gpio_num_t kI2cSclPin = GPIO_NUM_22;

// 保存 I2C 总线和 MPU6050 设备句柄
i2c_master_bus_handle_t s_i2c_bus_handle = nullptr;
mpu6050_handle_t s_mpu_handle = {};

uint32_t s_seq = 0;

}  // namespace

esp_err_t imu_app_init(void) {
    // 1. 初始化 I2C Master 总线
    i2c_master_bus_config_t bus_config = {};
    bus_config.i2c_port = I2C_NUM_0;
    bus_config.sda_io_num = kI2cSdaPin;
    bus_config.scl_io_num = kI2cSclPin;
    bus_config.clk_source = I2C_CLK_SRC_DEFAULT;
    bus_config.glitch_ignore_cnt = 7;
    bus_config.flags.enable_internal_pullup = true;

    esp_err_t err = i2c_new_master_bus(&bus_config, &s_i2c_bus_handle);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "Failed to initialize I2C: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(kTag, "I2C master initialized");

    // 2. 创建 MPU6050 设备
    mpu6050_info_t mpu_info = MPU6050_DEFAULT_INFO();

    err = mpu6050_create(s_i2c_bus_handle, mpu_info, &s_mpu_handle);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "Failed to create MPU6050: %s", esp_err_to_name(err));
        return err;
    }

    // 3. 配置 MPU6050
    mpu6050_config_t mpu_config = MPU6050_DEFAULT_CONFIG();

    err = mpu6050_config(&s_mpu_handle, mpu_config);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "Failed to configure MPU6050: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(kTag, "MPU6050 initialized");

    // 4. 校准陀螺仪零偏
    ESP_LOGI(kTag, "Keep MPU6050 stationary. Calibrating gyro...");

    err = mpu6050_calibrate_gyro(&s_mpu_handle, 1000);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "Failed to calibrate gyro: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(kTag, "MPU6050 initialized");

    return ESP_OK;
}

esp_err_t imu_app_read(imu_data_t *data) {
    if (data == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    // 1. 读取六轴数据
    mpu6050_accel_value_t accel = {};
    mpu6050_gyro_value_t gyro = {};

    esp_err_t err = mpu6050_get_all(s_mpu_handle, &accel, &gyro);
    if (err != ESP_OK) {
        return err;
    }

    // 2. 填充 IMU 数据结构
    data->accel_x = accel.accel_x;
    data->accel_y = accel.accel_y;
    data->accel_z = accel.accel_z;

    data->gyro_x = gyro.gyro_x;
    data->gyro_y = gyro.gyro_y;
    data->gyro_z = gyro.gyro_z;

    data->timestamp_us = esp_timer_get_time();
    data->seq = s_seq++;

    return ESP_OK;
}