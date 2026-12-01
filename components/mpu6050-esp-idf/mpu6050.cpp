/*
 * MPU6050 ESP-IDF Driver
 *
 * Based on TNY Robotics MPU6050 ESP-IDF Driver.
 * SPDX-License-Identifier: MIT
 */

#include "mpu6050.hpp"

#include <stddef.h>
#include <stdint.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {

constexpr uint8_t kGyroConfigReg = 0x1B;
constexpr uint8_t kAccelConfigReg = 0x1C;
constexpr uint8_t kAccelXoutHReg = 0x3B;
constexpr uint8_t kPwrMgmt1Reg = 0x6B;

constexpr uint8_t kDeviceResetBit = 1U << 7;
constexpr uint8_t kSleepBit = 1U << 6;

constexpr size_t kMaxWriteDataLength = 255;
constexpr size_t kAccelDataLength = 6;
constexpr size_t kGyroDataLength = 6;
constexpr size_t kAllDataLength = 14;

// 写入 MPU6050 寄存器
esp_err_t mpu6050_write(mpu6050_handle_t mpu, uint8_t reg_start_addr, const uint8_t *data_buf,
                        uint8_t data_len) {
    if (mpu.dev_handle == nullptr || (data_len > 0 && data_buf == nullptr)) {
        return ESP_ERR_INVALID_ARG;
    }

    uint8_t tx_buf[kMaxWriteDataLength + 1];

    tx_buf[0] = reg_start_addr;

    for (uint8_t i = 0; i < data_len; ++i) {
        tx_buf[i + 1] = data_buf[i];
    }

    return i2c_master_transmit(mpu.dev_handle, tx_buf, static_cast<size_t>(data_len) + 1, -1);
}

// 读取 MPU6050 寄存器
esp_err_t mpu6050_read(mpu6050_handle_t mpu, uint8_t reg_start_addr, uint8_t *data_buf,
                       uint8_t data_len) {
    if (mpu.dev_handle == nullptr || (data_len > 0 && data_buf == nullptr)) {
        return ESP_ERR_INVALID_ARG;
    }

    return i2c_master_transmit_receive(mpu.dev_handle, &reg_start_addr, 1, data_buf, data_len, -1);
}

// 获取加速度灵敏度，单位：LSB/g
float mpu6050_accel_sensitivity(mpu6050_accel_fs_t accel_fs) {
    switch (accel_fs) {
        case ACCEL_FS_2G:
            return 16384.0f;

        case ACCEL_FS_4G:
            return 8192.0f;

        case ACCEL_FS_8G:
            return 4096.0f;

        case ACCEL_FS_16G:
            return 2048.0f;

        default:
            return 0.0f;
    }
}

// 获取角速度灵敏度，单位：LSB/(°/s)
float mpu6050_gyro_sensitivity(mpu6050_gyro_fs_t gyro_fs) {
    switch (gyro_fs) {
        case GYRO_FS_250DPS:
            return 131.0f;

        case GYRO_FS_500DPS:
            return 65.5f;

        case GYRO_FS_1000DPS:
            return 32.8f;

        case GYRO_FS_2000DPS:
            return 16.4f;

        default:
            return 0.0f;
    }
}

// 将两个字节组合成有符号 16 位数据
int16_t combine_bytes(uint8_t high, uint8_t low) {
    const uint16_t value = (static_cast<uint16_t>(high) << 8) | static_cast<uint16_t>(low);

    return static_cast<int16_t>(value);
}

}  // namespace

esp_err_t mpu6050_create(i2c_master_bus_handle_t i2c_bus_handle, mpu6050_info_t info,
                         mpu6050_handle_t *out_mpu_handle) {
    if (i2c_bus_handle == nullptr || out_mpu_handle == nullptr || info.address > 0x7F ||
        info.clock_speed == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    i2c_device_config_t dev_cfg = {};
    dev_cfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    dev_cfg.device_address = info.address;
    dev_cfg.scl_speed_hz = info.clock_speed;

    esp_err_t ret =
        i2c_master_bus_add_device(i2c_bus_handle, &dev_cfg, &out_mpu_handle->dev_handle);

    if (ret != ESP_OK) {
        return ret;
    }

    out_mpu_handle->accel_sensitivity = 0.0f;
    out_mpu_handle->gyro_sensitivity = 0.0f;

    out_mpu_handle->gyro_bias_x = 0.0f;
    out_mpu_handle->gyro_bias_y = 0.0f;
    out_mpu_handle->gyro_bias_z = 0.0f;

    return ESP_OK;
}

esp_err_t mpu6050_config(mpu6050_handle_t *mpu_handle, mpu6050_config_t config) {
    if (mpu_handle == nullptr || mpu_handle->dev_handle == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    const float accel_sensitivity = mpu6050_accel_sensitivity(config.accel_fs);

    const float gyro_sensitivity = mpu6050_gyro_sensitivity(config.gyro_fs);

    if (accel_sensitivity == 0.0f || gyro_sensitivity == 0.0f) {
        return ESP_ERR_INVALID_ARG;
    }

    const uint8_t config_regs[2] = {static_cast<uint8_t>(config.gyro_fs << 3),
                                    static_cast<uint8_t>(config.accel_fs << 3)};

    esp_err_t ret = mpu6050_write(*mpu_handle, kGyroConfigReg, config_regs, sizeof(config_regs));

    if (ret != ESP_OK) {
        return ret;
    }

    mpu_handle->accel_sensitivity = accel_sensitivity;
    mpu_handle->gyro_sensitivity = gyro_sensitivity;

    if (config.wake_auto) {
        return mpu6050_wake_up(*mpu_handle);
    }

    return ESP_OK;
}

esp_err_t mpu6050_reset(mpu6050_handle_t mpu_handle) {
    const uint8_t reset_value = kDeviceResetBit;

    esp_err_t ret = mpu6050_write(mpu_handle, kPwrMgmt1Reg, &reset_value, 1);

    if (ret != ESP_OK) {
        return ret;
    }

    // 等待设备完成复位
    vTaskDelay(pdMS_TO_TICKS(100));

    return ESP_OK;
}

esp_err_t mpu6050_wake_up(mpu6050_handle_t mpu_handle) {
    uint8_t value = 0;

    esp_err_t ret = mpu6050_read(mpu_handle, kPwrMgmt1Reg, &value, 1);

    if (ret != ESP_OK) {
        return ret;
    }

    value &= static_cast<uint8_t>(~kSleepBit);

    return mpu6050_write(mpu_handle, kPwrMgmt1Reg, &value, 1);
}

esp_err_t mpu6050_sleep(mpu6050_handle_t mpu_handle) {
    uint8_t value = 0;

    esp_err_t ret = mpu6050_read(mpu_handle, kPwrMgmt1Reg, &value, 1);

    if (ret != ESP_OK) {
        return ret;
    }

    value |= kSleepBit;

    return mpu6050_write(mpu_handle, kPwrMgmt1Reg, &value, 1);
}

esp_err_t mpu6050_get_raw_accel(mpu6050_handle_t mpu_handle,
                                mpu6050_raw_accel_value_t *raw_accel_value) {
    if (raw_accel_value == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    uint8_t data[kAccelDataLength] = {};

    esp_err_t ret = mpu6050_read(mpu_handle, kAccelXoutHReg, data, sizeof(data));

    if (ret != ESP_OK) {
        return ret;
    }

    raw_accel_value->raw_accel_x = combine_bytes(data[0], data[1]);
    raw_accel_value->raw_accel_y = combine_bytes(data[2], data[3]);
    raw_accel_value->raw_accel_z = combine_bytes(data[4], data[5]);

    return ESP_OK;
}

esp_err_t mpu6050_get_raw_gyro(mpu6050_handle_t mpu_handle,
                               mpu6050_raw_gyro_value_t *raw_gyro_value) {
    if (raw_gyro_value == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    uint8_t data[kGyroDataLength] = {};

    // 陀螺仪寄存器从 0x43 开始
    constexpr uint8_t kGyroXoutHReg = 0x43;

    esp_err_t ret = mpu6050_read(mpu_handle, kGyroXoutHReg, data, sizeof(data));

    if (ret != ESP_OK) {
        return ret;
    }

    raw_gyro_value->raw_gyro_x = combine_bytes(data[0], data[1]);
    raw_gyro_value->raw_gyro_y = combine_bytes(data[2], data[3]);
    raw_gyro_value->raw_gyro_z = combine_bytes(data[4], data[5]);

    return ESP_OK;
}

esp_err_t mpu6050_calibrate_gyro(mpu6050_handle_t *mpu_handle, uint32_t sample_count) {
    if (mpu_handle == nullptr || mpu_handle->dev_handle == nullptr ||
        mpu_handle->gyro_sensitivity <= 0.0f || sample_count == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    int64_t gyro_sum_x = 0;
    int64_t gyro_sum_y = 0;
    int64_t gyro_sum_z = 0;

    for (uint32_t i = 0; i < sample_count; ++i) {
        mpu6050_raw_gyro_value_t raw_gyro = {};

        esp_err_t ret = mpu6050_get_raw_gyro(*mpu_handle, &raw_gyro);

        if (ret != ESP_OK) {
            return ret;
        }

        gyro_sum_x += raw_gyro.raw_gyro_x;
        gyro_sum_y += raw_gyro.raw_gyro_y;
        gyro_sum_z += raw_gyro.raw_gyro_z;

        // 控制采样间隔，约 100 Hz
        if (i < sample_count - 1) {
            vTaskDelay(pdMS_TO_TICKS(10));
        }
    }

    // 计算平均原始值，再转换为 °/s
    const float sample_count_float = static_cast<float>(sample_count);

    const float gyro_bias_x =
        static_cast<float>(gyro_sum_x) / sample_count_float / mpu_handle->gyro_sensitivity;

    const float gyro_bias_y =
        static_cast<float>(gyro_sum_y) / sample_count_float / mpu_handle->gyro_sensitivity;

    const float gyro_bias_z =
        static_cast<float>(gyro_sum_z) / sample_count_float / mpu_handle->gyro_sensitivity;

    // 校准成功后更新零偏
    mpu_handle->gyro_bias_x = gyro_bias_x;
    mpu_handle->gyro_bias_y = gyro_bias_y;
    mpu_handle->gyro_bias_z = gyro_bias_z;

    ESP_LOGI("MPU6050", "Gyro bias: X=%.4f, Y=%.4f, Z=%.4f °/s", gyro_bias_x, gyro_bias_y,
             gyro_bias_z);

    return ESP_OK;
}

esp_err_t mpu6050_get_raw_all(mpu6050_handle_t mpu_handle, mpu6050_raw_accel_value_t *raw_accel,
                              mpu6050_raw_gyro_value_t *raw_gyro) {
    if (raw_accel == nullptr && raw_gyro == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    uint8_t data[kAllDataLength] = {};

    esp_err_t ret = mpu6050_read(mpu_handle, kAccelXoutHReg, data, sizeof(data));

    if (ret != ESP_OK) {
        return ret;
    }

    if (raw_accel != nullptr) {
        raw_accel->raw_accel_x = combine_bytes(data[0], data[1]);
        raw_accel->raw_accel_y = combine_bytes(data[2], data[3]);
        raw_accel->raw_accel_z = combine_bytes(data[4], data[5]);
    }

    // data[6] 和 data[7] 是温度寄存器数据，本驱动不再使用

    if (raw_gyro != nullptr) {
        raw_gyro->raw_gyro_x = combine_bytes(data[8], data[9]);
        raw_gyro->raw_gyro_y = combine_bytes(data[10], data[11]);
        raw_gyro->raw_gyro_z = combine_bytes(data[12], data[13]);
    }

    return ESP_OK;
}

esp_err_t mpu6050_get_accel(mpu6050_handle_t mpu_handle, mpu6050_accel_value_t *accel_value) {
    if (accel_value == nullptr || mpu_handle.accel_sensitivity <= 0.0f) {
        return ESP_ERR_INVALID_ARG;
    }

    mpu6050_raw_accel_value_t raw_accel = {};

    esp_err_t ret = mpu6050_get_raw_accel(mpu_handle, &raw_accel);

    if (ret != ESP_OK) {
        return ret;
    }

    accel_value->accel_x = raw_accel.raw_accel_x / mpu_handle.accel_sensitivity;

    accel_value->accel_y = raw_accel.raw_accel_y / mpu_handle.accel_sensitivity;

    accel_value->accel_z = raw_accel.raw_accel_z / mpu_handle.accel_sensitivity;

    return ESP_OK;
}

esp_err_t mpu6050_get_gyro(mpu6050_handle_t mpu_handle, mpu6050_gyro_value_t *gyro_value) {
    if (gyro_value == nullptr || mpu_handle.gyro_sensitivity <= 0.0f) {
        return ESP_ERR_INVALID_ARG;
    }

    mpu6050_raw_gyro_value_t raw_gyro = {};

    esp_err_t ret = mpu6050_get_raw_gyro(mpu_handle, &raw_gyro);

    if (ret != ESP_OK) {
        return ret;
    }

    gyro_value->gyro_x = raw_gyro.raw_gyro_x / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_x;

    gyro_value->gyro_y = raw_gyro.raw_gyro_y / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_y;

    gyro_value->gyro_z = raw_gyro.raw_gyro_z / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_z;

    return ESP_OK;
}

esp_err_t mpu6050_get_all(mpu6050_handle_t mpu_handle, mpu6050_accel_value_t *accel_value,
                          mpu6050_gyro_value_t *gyro_value) {
    if (accel_value == nullptr && gyro_value == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    if ((accel_value != nullptr && mpu_handle.accel_sensitivity <= 0.0f) ||
        (gyro_value != nullptr && mpu_handle.gyro_sensitivity <= 0.0f)) {
        return ESP_ERR_INVALID_ARG;
    }

    mpu6050_raw_accel_value_t raw_accel = {};
    mpu6050_raw_gyro_value_t raw_gyro = {};

    esp_err_t ret = mpu6050_get_raw_all(mpu_handle, accel_value != nullptr ? &raw_accel : nullptr,
                                        gyro_value != nullptr ? &raw_gyro : nullptr);

    if (ret != ESP_OK) {
        return ret;
    }

    if (accel_value != nullptr) {
        accel_value->accel_x = raw_accel.raw_accel_x / mpu_handle.accel_sensitivity;

        accel_value->accel_y = raw_accel.raw_accel_y / mpu_handle.accel_sensitivity;

        accel_value->accel_z = raw_accel.raw_accel_z / mpu_handle.accel_sensitivity;
    }

    if (gyro_value != nullptr) {
        gyro_value->gyro_x =
            raw_gyro.raw_gyro_x / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_x;

        gyro_value->gyro_y =
            raw_gyro.raw_gyro_y / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_y;

        gyro_value->gyro_z =
            raw_gyro.raw_gyro_z / mpu_handle.gyro_sensitivity - mpu_handle.gyro_bias_z;
    }

    return ESP_OK;
}

esp_err_t mpu6050_delete(mpu6050_handle_t mpu_handle) {
    if (mpu_handle.dev_handle == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }

    return i2c_master_bus_rm_device(mpu_handle.dev_handle);
}
