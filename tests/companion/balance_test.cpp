// SPDX-License-Identifier: MIT
// The balancing maths beside the original of the Tumbller's own firmware, with the same made-up motion.
// Needs that repository beside this one; only its filter file is used, with a stand-in for Arduino.h.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
extern "C" {
#include "../../companion/tbeam/main/balance.h"
}
#include "KalmanFilter.h"
static double lim(double v, double l) { return v > l ? l : v < -l ? -l : v; }
int main() {
    KalmanFilter k;
    k.angle = 0;
    balance_t b;
    balance_start(&b, 0);
    double wl = 0, wr = 0, sf = 0, sfo = 0, sum = 0, so = 0, to = 0, el = 0, er = 0, worst_a = 0, worst_m = 0, worst_p = 0;
    int per = 0, start = 0;
    srand(3);
    long n = 0, free = 0;   // at the limit nothing can differ, so the parts before the limit are compared too
    for (int i = 0; i < 200 * 120; i++) {
        double t = i / 200.0, tilt = 1.2 * sin(t * 2.1) + .5 * sin(t * 9), rate = 1.2 * 2.1 * cos(t * 2.1) + 4.5 * cos(t * 9), yaw = 20 * sin(t);
        int16_t ay = 16384 * sin(tilt / 57.3) + rand() % 300 - 150, az = 16384 * cos(tilt / 57.3) + rand() % 300 - 150;
        int16_t gx = rate * 131 + 128 + rand() % 60 - 30, gz = -yaw * 131;
        int cl = rand() % 2, cr = rand() % 2, wish = i > 8000 ? 20 : 0, turn = i > 16000 ? -30 : 0;
        // original: BalanceCar.h / main.cpp
        el += wl < 0 ? -cl : cl;
        er += wr < 0 ? -cr : cr;
        k.Angle(0, ay, az, gx, 0, gz, 0.005, 0.001, 0.005, 0.5, 1, 0.05);
        double bal = 55 * k.angle + 0.75 * k.Gyro_x;
        // mine
        balance_in_t in = {(float)(atan2(ay, az) * 57.3), (float)((gx - 128.1) / 131), (float)(-gz / 131), (float)cl, (float)cr};
        balance_step(&b, &in, true, wish, turn);
        if (b.state == BAL_RUN && !start) start = i;
        if (++per >= 8) {
            per = 0;
            double v = (el + er) * 0.5;
            el = er = 0;
            sf = sfo * 0.7 + v * 0.3;
            sfo = sf;
            sum = lim(sum + sf - wish, 3000);
            so = -10 * sf - 0.26 * sum;
            to = turn + 0.5 * k.Gyro_z;
        }
        if (b.state != BAL_RUN) { sum = wl = wr = 0; }
        else {
            wl = lim(bal - so - to, 255);
            wr = lim(bal - so + to, 255);
            worst_m = fmax(worst_m, fmax(fabs(wl - b.left), fabs(wr - b.right)));
            n++;
            free += fabs(wl) < 255;
            worst_p = fmax(worst_p, fmax(fabs(so - b.speed_out), fabs(to - b.turn_out)));
        }
        worst_a = fmax(worst_a, fabs(k.angle - b.tilt.angle));
    }
    printf("start after %d steps, %ld steps compared, %ld below the limit, angle within %.5f, speed and turn parts within %.4f, motors within %.3f of 255\n", start, n, free, worst_a, worst_p, worst_m);
    // falling, and what it takes to start again
    balance_in_t flat = {0, 0, 0, 0, 0}, down = {80, 0, 0, 0, 0};
    for (int i = 0; i < 2000; i++) balance_step(&b, &down, true, 0, 0);
    bool fell = b.state == BAL_FALLEN && b.left == 0 && b.right == 0;
    for (int i = 0; i < 3000; i++) balance_step(&b, &flat, true, 0, 0);
    bool stays = b.state == BAL_FALLEN && b.left == 0;
    for (int i = 0; i < 100; i++) balance_step(&b, &flat, false, 0, 0);
    for (int i = 0; i < 1000; i++) balance_step(&b, &flat, true, 0, 0);
    bool again = b.state == BAL_RUN;
    // after a wish, 0 means: stop here, and not: drive the rest
    for (int i = 0; i < 400; i++) balance_step(&b, &flat, true, 50, 0);
    float driving = b.left;
    for (int i = 0; i < 40; i++) balance_step(&b, &flat, true, 0, 0);
    bool holds = fabs(driving) > 100 && b.left > -5 && b.left < 5;
    printf("wish 50: %.0f, 0.2 s after the wish 0: %.1f\n", driving, b.left);
    balance_step(&b, &flat, false, 50, 0);
    bool off = b.state == BAL_WAIT && b.left == 0 && b.right == 0;
    printf("falls: %d, stays off: %d, starts again after off and on: %d, off at once: %d\n", fell, stays, again, off);
    return !(n > 20000 && free > 1000 && worst_a < 0.02 && worst_p < 0.5 && worst_m < 1.5 && fell && stays && again && holds && off);
}
