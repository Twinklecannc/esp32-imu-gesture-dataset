#ifndef MPU6050_HPP
#define MPU6050_HPP

#include <stdbool.h>
#include <stdint.h>

#include "driver/i2c_master.h"
#include "esp_err.h"

#define MPU6050_DEFAULT_ADDRESS 0x68
#define MPU6050_DEFAULT_CLOCK_SPEED 100000

typedef enum {
    ACCEL_FS_2G = 0,
    ACCEL_FS_4G,
    ACCEL_FS_8G,
    ACCEL_FS_16G,
} mpu6050_accel_fs_t;

typedef enum {
    GYRO_FS_250DPS = 0,
    GYRO_FS_500DPS,
    GYRO_FS_1000DPS,
    GYRO_FS_2000DPS,
} mpu6050_gyro_fs_t;

typedef struct {
    uint16_t address;
    uint32_t clock_speed;
} mpu6050_info_t;

typedef struct {
    mpu6050_accel_fs_t accel_fs;
    mpu6050_gyro_fs_t gyro_fs;
    bool wake_auto;
} mpu6050_config_t;

#define MPU6050_DEFAULT_INFO() {MPU6050_DEFAULT_ADDRESS, MPU6050_DEFAULT_CLOCK_SPEED}

#define MPU6050_DEFAULT_CONFIG() {ACCEL_FS_4G, GYRO_FS_500DPS, true}

typedef struct {
    int16_t raw_accel_x;
    int16_t raw_accel_y;
    int16_t raw_accel_z;
} mpu6050_raw_accel_value_t;

typedef struct {
    int16_t raw_gyro_x;
    int16_t raw_gyro_y;
    int16_t raw_gyro_z;
} mpu6050_raw_gyro_value_t;

typedef struct {
    float accel_x;
    float accel_y;
    float accel_z;
} mpu6050_accel_value_t;

typedef struct {
    float gyro_x;
    float gyro_y;
    float gyro_z;
} mpu6050_gyro_value_t;

typedef struct {
    i2c_master_dev_handle_t dev_handle;
    float accel_sensitivity;
    float gyro_sensitivity;

    float gyro_bias_x;
    float gyro_bias_y;
    float gyro_bias_z;
} mpu6050_handle_t;

esp_err_t mpu6050_create(i2c_master_bus_handle_t i2c_bus_handle, mpu6050_info_t info,
                         mpu6050_handle_t *out_mpu_handle);

esp_err_t mpu6050_config(mpu6050_handle_t *mpu_handle, mpu6050_config_t config);

esp_err_t mpu6050_reset(mpu6050_handle_t mpu_handle);
esp_err_t mpu6050_wake_up(mpu6050_handle_t mpu_handle);
esp_err_t mpu6050_sleep(mpu6050_handle_t mpu_handle);

esp_err_t mpu6050_get_raw_accel(mpu6050_handle_t mpu_handle,
                                mpu6050_raw_accel_value_t *raw_accel_value);

esp_err_t mpu6050_get_raw_gyro(mpu6050_handle_t mpu_handle,
                               mpu6050_raw_gyro_value_t *raw_gyro_value);

esp_err_t mpu6050_calibrate_gyro(mpu6050_handle_t *mpu_handle, uint32_t sample_count);

esp_err_t mpu6050_get_raw_all(mpu6050_handle_t mpu_handle, mpu6050_raw_accel_value_t *raw_accel,
                              mpu6050_raw_gyro_value_t *raw_gyro);

esp_err_t mpu6050_get_accel(mpu6050_handle_t mpu_handle, mpu6050_accel_value_t *accel_value);

esp_err_t mpu6050_get_gyro(mpu6050_handle_t mpu_handle, mpu6050_gyro_value_t *gyro_value);

esp_err_t mpu6050_get_all(mpu6050_handle_t mpu_handle, mpu6050_accel_value_t *accel_value,
                          mpu6050_gyro_value_t *gyro_value);

esp_err_t mpu6050_delete(mpu6050_handle_t mpu_handle);

#endif