#include "serial_protocol.hpp"

#include <stdio.h>

#include "uart_port.hpp"

namespace {

constexpr size_t kFrameBufferSize = 192;

}  // namespace

esp_err_t serial_protocol_send_imu_frame(const imu_data_t *data) {
    if (data == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    char frame[kFrameBufferSize] = {};

    // 1. 将 IMU 数据格式化为 ASCII 文本
    const int length =
        snprintf(frame, sizeof(frame), "IMU,%lu,%lld,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n",
                 static_cast<unsigned long>(data->seq), static_cast<long long>(data->timestamp_us),
                 static_cast<double>(data->accel_x), static_cast<double>(data->accel_y),
                 static_cast<double>(data->accel_z), static_cast<double>(data->gyro_x),
                 static_cast<double>(data->gyro_y), static_cast<double>(data->gyro_z));

    // 2. 检查格式化结果
    if (length < 0 || static_cast<size_t>(length) >= sizeof(frame)) {
        return ESP_ERR_INVALID_SIZE;
    }

    // 3. 通过 UART 发送数据帧
    return uart_port_write(frame, static_cast<size_t>(length));
}