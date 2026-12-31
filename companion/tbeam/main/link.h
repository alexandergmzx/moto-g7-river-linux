// SPDX-License-Identifier: MIT
// ESP-NOW between the T-Beam on the ground (which knows River) and the one on the robot.
//
// Ground to robot, 20 a second: wishes. The robot answers each one at once, with its state and its clock.
// A wish carries the newest clock the ground has heard, and the age of River's last sign of life. So the
// robot knows how old everything is: a wish that was recorded, delayed or meant for an earlier start is
// refused, and silence is counted from River's last sign, wherever on the way it got lost.
// Encrypted, with a key that is not in the repository.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define LINK_EVERY_MS 50
#define LINK_SILENT_MS 300   // no wish, or no sign of life at the ground's board, for so long: hold
#define LINK_TOTAL_MS 420    // both together

typedef struct {
    uint32_t sent, heard, lost, refused;   // lost: gaps in the counter
    uint32_t silent_ms;                    // since the last good message, 0xFFFFFFFF = never one
    uint32_t round_n, round_sum_us, round_max_us;  // ground: from a wish to its answer
    uint32_t late20, late50;               // answers later than 20 and 50 ms
    uint32_t holds, hold_ms;               // robot: times it held, and how long after River's last sign
    uint32_t change_n, change_age_ms;      // robot: changes between going and holding, and how long ago the last was
    bool go;
    int8_t rssi;
} link_info_t;

// river: ms since River's last sign of life (ground only)
bool link_start(bool robot, uint32_t (*river)(void));
void link_wish(int speed, int turn, bool hold);   // ground: sent from the next message on, forgotten when River is silent
bool link_get_wish(int *speed, int *turn);        // robot: false = hold; then both are 0
void link_state(float angle, int state);          // robot: goes into the answers
void link_mute(uint32_t ms);                      // for tests: deaf and dumb for a while
void link_get(link_info_t *i);
