#ifndef UART_PORT_HPP
#define UART_PORT_HPP

#include <stddef.h>

#include "esp_err.h"

/**
 * @brief Initialize UART2.
 *
 * Configuration:
 * - Baud rate: 115200
 * - Data bits: 8
 * - Parity: None
 * - Stop bits: 1
 * - TX: GPIO17
 * - RX: GPIO16
 */
esp_err_t uart_port_init(void);

/**
 * @brief Write data to UART2.
 *
 * @param data Data buffer.
 * @param length Number of bytes to write.
 * @return ESP_OK on success, otherwise an error code.
 */
esp_err_t uart_port_write(const char *data, size_t length);

#endif  // UART_PORT_HPP