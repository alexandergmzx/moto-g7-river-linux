// SPDX-License-Identifier: MIT
#include "line.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint16_t line_crc(const void *data, size_t n) {
    const uint8_t *p = data;
    uint16_t crc = 0xFFFF;
    while (n--) {
        crc ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; i++) crc = (crc & 0x8000) ? (uint16_t)(crc << 1 ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

static int hex(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

const char *line_feed(line_in_t *in, char c) {
    if (c == '$') {  // a new line starts, whatever was before it
        if (in->n) in->bad++;
        in->n = 0;
        in->skip = false;
    }
    if (c != '\n' && c != '\r') {
        if (in->skip || (in->n == 0 && c != '$')) return NULL;
        if (in->n >= sizeof(in->buf) - 1) {
            in->skip = true;
            in->bad++;
            in->n = 0;
            return NULL;
        }
        in->buf[in->n++] = c;
        return NULL;
    }
    size_t n = in->n;
    in->n = 0;
    in->skip = false;
    if (n == 0) return NULL;
    in->buf[n] = 0;
    char *b = in->buf;
    if (n >= 7 && b[n - 5] == '*') {
        int v = 0;
        for (int i = 0; i < 4; i++) {
            int h = hex(b[n - 4 + i]);
            v = h < 0 || v < 0 ? -1 : v << 4 | h;
        }
        if (v >= 0 && line_crc(b + 1, n - 6) == v) {
            b[n - 5] = 0;
            return b + 1;
        }
    }
    in->bad++;
    return NULL;
}

size_t line_make(char *out, size_t size, const char *body) {
    int n = snprintf(out, size, "$%s*%04X\n", body, line_crc(body, strlen(body)));
    return n > 0 && (size_t)n < size ? (size_t)n : 0;
}

bool nmea_ok(const char *s) {
    if (*s++ != '$') return false;
    uint8_t x = 0;
    while (*s && *s != '*') x ^= (uint8_t)*s++;
    if (*s != '*') return false;
    int a = hex(s[1]), b = a < 0 ? -1 : hex(s[2]);
    return b >= 0 && (a << 4 | b) == x;
}

bool nmea_field(const char *s, int i, char *out, size_t size) {
    while (i-- > 0) {
        while (*s && *s != ',' && *s != '*') s++;
        if (*s != ',') return false;
        s++;
    }
    size_t n = 0;
    while (*s && *s != ',' && *s != '*' && n < size - 1) out[n++] = *s++;
    out[n] = 0;
    return true;
}

bool nmea_angle(const char *v, const char *hemi, int32_t *out) {
    const char *dot = strchr(v, '.');
    if (!dot || dot - v < 3 || !*hemi || !strchr("NSEW", *hemi)) return false;
    double raw = atof(v);
    int deg = (int)(raw / 100);
    double a = deg + (raw - deg * 100) / 60;
    if (a > 180) return false;
    if (*hemi == 'S' || *hemi == 'W') a = -a;
    *out = (int32_t)(a * 1e7 + (a < 0 ? -0.5 : 0.5));
    return true;
}

bool nmea_time(const char *t, const char *d, uint32_t *out) {
    if (strlen(t) < 6 || strlen(d) != 6) return false;
    int v[6];
    for (int i = 0; i < 6; i++) {
        const char *p = (i < 3 ? t : d) + (i % 3) * 2;
        if (p[0] < '0' || p[0] > '9' || p[1] < '0' || p[1] > '9') return false;
        v[i] = (p[0] - '0') * 10 + p[1] - '0';
    }
    int day = v[3], m = v[4], y = 2000 + v[5];
    if (m < 1 || m > 12 || day < 1 || day > 31 || y < 2026 || v[0] > 23 || v[1] > 59 || v[2] > 60) return false;
    // days since 1970 (Howard Hinnant's days_from_civil)
    if (m <= 2) y--;
    int yoe = y - 2000, doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + day - 1;
    uint32_t days = (uint32_t)(yoe * 365 + yoe / 4 - yoe / 100 + doy) + 11017;  // 2000-03-01
    *out = days * 86400u + (uint32_t)(v[0] * 3600 + v[1] * 60 + v[2]);
    return true;
}
