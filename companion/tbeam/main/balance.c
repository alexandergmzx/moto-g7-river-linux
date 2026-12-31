// SPDX-License-Identifier: MIT
#include "balance.h"

#include <string.h>

#define FALLEN 22.0f        // degrees: beyond this it cannot come back
#define SETTLE (2 * BALANCE_HZ)  // two seconds upright before the motors start

static float within(float v, float lim) { return v > lim ? lim : v < -lim ? -lim : v; }

void tilt_start(tilt_t *t) {
    *t = (tilt_t){.p = {{1, 0}, {0, 1}}};
}

// Kalman filter with two states, the angle and the gyroscope's own error.
void tilt_step(tilt_t *t, float measured, float gyro, float dt) {
    const float q_angle = 0.001f, q_gyro = 0.005f, r_angle = 0.5f;
    t->angle += (gyro - t->bias) * dt;
    float err = measured - t->angle;
    float d00 = q_angle - t->p[0][1] - t->p[1][0], d01 = -t->p[1][1];
    t->p[0][0] += d00 * dt;
    t->p[0][1] += d01 * dt;
    t->p[1][0] += d01 * dt;
    t->p[1][1] += q_gyro * dt;
    float e = r_angle + t->p[0][0], k0 = t->p[0][0] / e, k1 = t->p[1][0] / e;
    float a = t->p[0][0], b = t->p[0][1];
    t->p[0][0] -= k0 * a;
    t->p[0][1] -= k0 * b;
    t->p[1][0] -= k1 * a;
    t->p[1][1] -= k1 * b;
    t->angle += k0 * err;
    t->bias += k1 * err;
    t->rate = gyro - t->bias;
}

void balance_start(balance_t *b, float zero) {
    memset(b, 0, sizeof *b);
    tilt_start(&b->tilt);
    b->zero = zero;
}

void balance_step(balance_t *b, const balance_in_t *in, bool allowed, float speed, float turn) {
    b->left_sum += b->left < 0 ? -in->left : in->left;
    b->right_sum += b->right < 0 ? -in->right : in->right;
    tilt_step(&b->tilt, in->angle, in->gyro, 1.0f / BALANCE_HZ);
    float lean = b->tilt.angle - b->zero;
    bool up = lean >= -FALLEN && lean <= FALLEN;

    b->upright = up ? b->upright + 1 : 0;
    if (b->state == BAL_RUN && !up) b->state = BAL_FALLEN;
    if (b->state == BAL_RUN && !allowed) b->state = BAL_WAIT, b->upright = 0;
    if (b->state == BAL_WAIT && allowed && b->upright >= SETTLE) b->state = BAL_RUN;
    if (b->state == BAL_FALLEN && !allowed) b->state = BAL_WAIT, b->upright = 0;  // somebody must switch it off and on

    if (++b->steps >= 8) {
        b->steps = 0;
        float v = (b->left_sum + b->right_sum) * 0.5f;
        b->left_sum = b->right_sum = 0;
        v = b->speed_old * 0.7f + v * 0.3f;
        b->speed_old = v;
        // The sum is the way it still has to go. After a stop it must not drive the rest of it.
        if (speed == 0 && b->wish != 0) b->speed_sum = 0;
        b->wish = speed;
        b->speed_sum = within(b->speed_sum + v - speed, 3000);
        b->speed_out = -10 * v - 0.26f * b->speed_sum;
        b->turn_out = turn + 0.5f * in->turn;
    }
    if (b->state != BAL_RUN) {
        b->left = b->right = b->speed_sum = 0;
        return;
    }
    // The tilt part uses the gyroscope's plain rate, as the original does
    float hold = 55 * lean + 0.75f * in->gyro;
    b->left = within(hold - b->speed_out - b->turn_out, 255);
    b->right = within(hold - b->speed_out + b->turn_out, 255);
}
