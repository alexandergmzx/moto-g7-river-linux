// SPDX-License-Identifier: MIT
// Messages between River and the T-Beam: one text line each, "$" body "*" CRC, e.g. $OFF*7C5A
// CRC-16/CCITT-FALSE over the body, four hex digits (Python: binascii.crc_hqx(body, 0xFFFF)).
// Lines that do not start with "$" are log text. No ESP-IDF in here: the PC tests compile it too.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define TEXT_MAX 240

typedef struct {
    char buf[TEXT_MAX];
    size_t n;
    bool skip;        // the line got too long: ignore it up to its end
    uint32_t bad;     // lines refused so far
} line_in_t;

uint16_t line_crc(const void *data, size_t n);
// Takes one byte; returns the body of a complete, undamaged line, else NULL.
const char *line_feed(line_in_t *in, char c);
// Writes "$body*CRC\n" to out; returns the length, 0 if it does not fit.
size_t line_make(char *out, size_t size, const char *body);

// NMEA from the GPS: true if "$...*hh" has the right checksum.
bool nmea_ok(const char *s);
// Copies comma field i (0 = the name) of an NMEA sentence; returns false if there is none.
bool nmea_field(const char *s, int i, char *out, size_t size);
// "2543.1234","N" to degrees x 1e7.
bool nmea_angle(const char *v, const char *hemi, int32_t *out);
// "hhmmss.ss","ddmmyy" to seconds since 1970.
bool nmea_time(const char *t, const char *d, uint32_t *out);
