#include "uart_port.hpp"

#include "driver/gpio.h"
#include "driver/uart.h"

namespace {

constexpr uart_port_t kUartPort = UART_NUM_2;

constexpr gpio_num_t kUartTxPin = GPIO_NUM_17;
constexpr gpio_num_t kUartRxPin = GPIO_NUM_16;

constexpr int kBaudRate = 115200;
constexpr int kRxBufferSize = 1024;

bool s_uart_initialized = false;

}  // namespace

esp_err_t uart_port_init(void) {
    if (s_uart_initialized) {
        return ESP_OK;
    }

    // 1. 配置 UART 参数
    uart_config_t uart_config = {};

    uart_config.baud_rate = kBaudRate;
    uart_config.data_bits = UART_DATA_8_BITS;
    uart_config.parity = UART_PARITY_DISABLE;
    uart_config.stop_bits = UART_STOP_BITS_1;
    uart_config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    uart_config.source_clk = UART_SCLK_DEFAULT;

    esp_err_t err = uart_param_config(kUartPort, &uart_config);

    if (err != ESP_OK) {
        return err;
    }

    // 2. 配置 UART 引脚
    err = uart_set_pin(kUartPort, kUartTxPin, kUartRxPin, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);

    if (err != ESP_OK) {
        return err;
    }

    // 3. 安装 UART 驱动
    // 当前只发送数据，不需要 TX Ring Buffer。
    // 保留 RX Buffer，方便后续扩展接收功能。
    err = uart_driver_install(kUartPort, kRxBufferSize, 0, 0, nullptr, 0);

    if (err != ESP_OK) {
        return err;
    }

    s_uart_initialized = true;

    return ESP_OK;
}

esp_err_t uart_port_write(const char *data, size_t length) {
    if (!s_uart_initialized || data == nullptr || length == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    const int written = uart_write_bytes(kUartPort, data, length);

    if (written < 0 || static_cast<size_t>(written) != length) {
        return ESP_FAIL;
    }

    return ESP_OK;
}