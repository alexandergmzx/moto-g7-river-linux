// SPDX-License-Identifier: MIT
// The T-Beam's motion sensor, a QMI8658 on the SPI bus it shares with the memory card.
#pragma once
#include <stdbool.h>
typedef struct { float ax, ay, az, gx, gy, gz; } motion_t;  // g, degrees per second
bool motion_start(void);
bool motion_read(motion_t *m);   // false: no sensible or no new numbers
