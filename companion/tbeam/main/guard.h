// SPDX-License-Identifier: MIT
// The guardian: the output (IO21) is only on while River gives signs of life.
//
// A timer of the motor-control unit counts to 300 ms and pulls the output low at the end. Each sign
// of life only sets that timer back to 0. Nothing but guard_on() raises the output. So the output
// falls without any help from the program: also with a hung task or with a halted processor.
// Before the program starts, and during a restart by the hardware, nothing drives the pin: whatever
// hangs on it needs a resistor of about 10 kOhm to ground.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define GUARD_MS 300
#define GUARD_NEED 10  // signs of life without a gap before the output may go on

typedef struct {
    bool alive;            // a sign of life within the last second
    bool out;              // the pin as read back
    uint32_t beats;        // signs of life since the start
    uint32_t gaps;         // longer silences that ended with a new sign
    uint32_t stops;        // times the output fell by silence
    uint32_t stop_ms;      // last one: ms from the last sign of life to the pin being low
    uint32_t silent_ms;    // since the last sign, 0xFFFFFFFF before the first
    uint32_t reset_gap_ms; // after a restart by hanging or crashing: ms from the last sign to the start
    bool reset_out;        // ... and whether the output was on
    uint32_t reset_fell;   // after guard_halt(): ms from the last sign to the pin being low, 0 = never seen
} guard_info_t;

void guard_start(bool drive, uint32_t ms);  // ms of silence until the output falls
void guard_beat(void);
const char *guard_on(void);  // NULL, or why not
void guard_off(void);
void guard_get(guard_info_t *g);
void guard_halt(void);       // for tests: stops the whole processor for good, and only watches the pin
