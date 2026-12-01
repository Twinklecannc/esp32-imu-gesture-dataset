#ifndef SERIAL_PROTOCOL_HPP
#define SERIAL_PROTOCOL_HPP

#include "esp_err.h"
#include "imu_app.hpp"

// 发送 IMU 数据帧
esp_err_t serial_protocol_send_imu_frame(const imu_data_t *data);

#endif  // SERIAL_PROTOCOL_HPP