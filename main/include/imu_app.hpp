#ifndef IMU_APP_HPP
#define IMU_APP_HPP

#include <stdint.h>

#include "esp_err.h"

// IMU 六轴数据及采集信息
typedef struct {
    float accel_x;
    float accel_y;
    float accel_z;
    float gyro_x;
    float gyro_y;
    float gyro_z;

    int64_t timestamp_us;
    uint32_t seq;
} imu_data_t;

// 初始化 IMU
esp_err_t imu_app_init(void);

// 读取一次 IMU 数据
esp_err_t imu_app_read(imu_data_t *data);

#endif  // IMU_APP_HPP