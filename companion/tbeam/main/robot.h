// SPDX-License-Identifier: MIT
// The robot's control loop: 200 times a second, alone at the top of its processor core.
// So far it only calculates: no motor is connected, and only the guarded output (IO21) is used.
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef struct {
    uint32_t steps, late_max_us, late500, late1000, late2000, missed, work_max_us, bad_reads;
    float angle, gyro, left, right;
    int state;
} robot_info_t;
bool robot_start(void);
void robot_get(robot_info_t *r);
void robot_clear(void);   // starts the counting of late steps anew
