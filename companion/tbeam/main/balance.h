// SPDX-License-Identifier: MIT
// The balancing maths of the Tumbller, without any hardware in it: the PC tests compile it too.
// Same method and gains as the firmware that balances the robot with its own controller: a tilt filter 200 times a second, a speed and a
// turn loop 25 times a second.
#pragma once
#include <stdbool.h>

#define BALANCE_HZ 200

typedef struct {
    float angle, bias, rate;  // degrees, degrees per second
    float p[2][2];
} tilt_t;
void tilt_start(tilt_t *t);
void tilt_step(tilt_t *t, float measured, float gyro, float dt);

typedef enum { BAL_WAIT, BAL_RUN, BAL_FALLEN } bal_state_t;
typedef struct {
    tilt_t tilt;
    bal_state_t state;
    int steps, upright;
    float left_sum, right_sum;      // encoder counts since the last speed step
    float speed_old, speed_sum, wish;
    float speed_out, turn_out;
    float left, right;              // what the motors get, -255 to 255
    float zero;                     // angle at which the robot stands
} balance_t;
typedef struct {
    float angle, gyro, turn;        // measured tilt; rate of the tilt; rate around the upright axis
    float left, right;              // encoder counts since the last step, without a sign
} balance_in_t;
void balance_start(balance_t *b, float zero);
// allowed: the motors may run at all. speed, turn: wishes; 0 = stand still.
void balance_step(balance_t *b, const balance_in_t *in, bool allowed, float speed, float turn);
