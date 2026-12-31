idf_component_register(SRCS "main.c" "line.c" "guard.c" "senses.c" "record.c"
                            "balance.c" "motion.c" "link.c" "robot.c" INCLUDE_DIRS "."
    PRIV_REQUIRES board radio pmu display driver esp_driver_mcpwm esp_driver_usb_serial_jtag
                  esp_driver_uart esp_driver_gpio esp_timer esp_partition esp_app_format esp_driver_gptimer esp_driver_spi
                  esp_wifi esp_netif esp_event)

if(CONFIG_NERVE_LINK)
    # 32 random bytes that both boards share. Not in the repository: whoever has them can steer.
    set(key "${CMAKE_CURRENT_LIST_DIR}/../../../build/companion/link.key")
    if(NOT EXISTS ${key})
        message(FATAL_ERROR "no ${key}: make it with   head -c 32 /dev/urandom > link.key")
    endif()
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${key})
    file(READ ${key} hex HEX)
    string(REGEX REPLACE "(..)" "0x\\1," bytes "${hex}")
    file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/link_key.h "#define LINK_KEY {${bytes}}\n")
    target_include_directories(${COMPONENT_LIB} PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
endif()
