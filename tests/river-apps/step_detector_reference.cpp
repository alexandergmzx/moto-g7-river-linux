// SPDX-License-Identifier: MIT
// Runs Chronograph's StepDetector for test_pedometer.py: stdin has records of one uint64 (microseconds) and three
// doubles (m/s^2), stdout gets one byte per record, the steps that this sample confirmed.
#include "StepDetector.h"
#include <cstdio>

int main()
{
    struct { std::uint64_t t; double x, y, z; } r;
    StepDetector detector;
    while (std::fread(&r, sizeof r, 1, stdin) == 1)
        std::putchar(detector.addSample(r.t, r.x, r.y, r.z));
}
