// SPDX-License-Identifier: MIT
// The flight record: a ring of 64-byte entries in the board's own flash, about 105,000 of them,
// or six days at one every 5 s. Survives power cuts: each entry has its own checksum.
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { REC_START = 1, REC_TICK, REC_STOP, REC_SILENT, REC_ALIVE, REC_ON, REC_OFF };
#define REC_F_ALIVE 1
#define REC_F_OUT 2
#define REC_F_FIX 4
#define REC_F_AIR 8
#define REC_F_GPSTIME 16   // the time comes from the GPS, else from River

typedef struct __attribute__((packed)) {
    uint32_t seq;          // 1, 2, 3 ...; 0xFFFFFFFF = never written
    uint8_t kind, flags;
    uint16_t boot;
    uint32_t time;         // seconds since 1970, 0 = unknown
    uint32_t up_ms;
    int32_t lat_1e7, lon_1e7, alt_dm;
    uint32_t press_pa;
    int16_t temp_c100;
    uint16_t hum_c100, vbus_mv, batt_mv, sys_mv;
    uint16_t stops, stop_ms;
    uint8_t sats, reset;
    uint32_t beats;
    uint8_t spare[8];
    uint16_t version, crc; // crc over the 62 bytes before it
} record_t;
_Static_assert(sizeof(record_t) == 64, "one entry is 64 bytes");

bool record_start(void);               // finds the end of the ring
uint16_t record_boot(void);            // number of this start
void record_range(uint32_t *first, uint32_t *last);
// fills in seq, boot, version and crc. may_erase: an erase stops the whole processor for about 40 ms
bool record_add(record_t *r, bool may_erase);
bool record_get(uint32_t seq, record_t *r);
void record_ahead(uint32_t sectors);   // erases now what would be erased later: one sector lasts 5 minutes
uint32_t record_blank(void);           // how many sectors are ready
uint32_t record_erase_ms(void);        // the longest erase so far; the whole processor waits for it
