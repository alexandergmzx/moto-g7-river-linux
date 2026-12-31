idf_component_register(SRCS "main.c" "line.c" "guard.c" "senses.c" "record.c" INCLUDE_DIRS "."
    PRIV_REQUIRES board radio pmu display driver esp_driver_mcpwm esp_driver_usb_serial_jtag
                  esp_driver_uart esp_driver_gpio esp_timer esp_partition esp_app_format)
