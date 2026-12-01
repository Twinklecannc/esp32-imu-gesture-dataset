idf_component_register(
    SRCS
        "main.cpp"
        "imu_app.cpp"
        "uart_port.cpp"
        "serial_protocol.cpp"

    INCLUDE_DIRS
        "include"

    REQUIRES
        mpu6050-esp-idf
        esp_driver_i2c
        esp_driver_uart
        esp_driver_gpio
        esp_timer
        freertos
)