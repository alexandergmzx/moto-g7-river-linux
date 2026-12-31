// SPDX-License-Identifier: MIT
// Air (BME280), power chip (AXP2101) and GPS (L76K).
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "driver/i2c_master.h"

typedef struct {
    bool air_ok;
    int16_t temp_c100;    // 0.01 C, warmed by the board itself
    uint16_t hum_c100;    // 0.01 %
    uint32_t press_pa;
    bool fix;
    uint8_t sats;
    int32_t lat_1e7, lon_1e7;
    int32_t alt_dm;       // above sea level, 0.1 m
    uint32_t gps_time;    // seconds since 1970, 0 = unknown
    uint32_t gps_lines;   // undamaged sentences so far: the receiver is alive
    uint16_t vbus_mv, batt_mv, sys_mv;
    bool batt;
} senses_t;

// Power chip first: no battery charging, 500 mA from USB at most. Returns the sensor bus.
i2c_master_bus_handle_t senses_start(void);
void senses_read(senses_t *s);
// 3.3 V for the motion sensor's bus and for the memory card on it, as the maker's own code does.
bool senses_motion_power(void);
void senses_power_cycle(void);   // the whole board off and on again, by the power chip
