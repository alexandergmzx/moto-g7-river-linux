// SPDX-License-Identifier: MIT
// River's nerve: guardian, senses, flight record and radio on a T-Beam S3 Supreme.
//
// From River, each as a line with a checksum (line.h):
//   HB,<n>,<time>        sign of life, ten a second; time in seconds since 1970, 0 = unknown
//   ON / OFF             the output; answered with ACK,... or NAK,...
//   HELLO                who are you
//   REC,<from>,<count>   entries of the flight record
//   HANG,usb | HANG,cpu  for tests: this task, or the whole processor, stops for good
// With ESP-NOW also: WISH,<speed>,<turn>,<hold> to the ground's board, MUTE,<ms> and CLEAR for tests
// To River: HELLO, S (state, once a second), STOP (the output fell by silence), R and REND (record),
// P (ground station: a packet heard), L (ESP-NOW), T (the robot's loop), GO and HOLD (it follows the wishes, or not), ACK, NAK. "#..." is log text.
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "display.h"
#include "driver/usb_serial_jtag.h"
#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "guard.h"
#include "line.h"
#include "link.h"
#include "lora_radio.h"
#include "record.h"
#include "robot.h"
#include "senses.h"

#ifdef CONFIG_NERVE_GROUND
#define ROLE "ground"
#define GROUND 1
#else
#ifdef CONFIG_NERVE_ROBOT
#define ROLE "robot"
#else
#define ROLE "river"
#endif
#define GROUND 0
#endif
#ifdef CONFIG_NERVE_ROBOT
#define ROBOT 1
#define SILENCE_MS 30   // the balancing loop gives the signs of life, 200 a second
#else
#define ROBOT 0
#define SILENCE_MS GUARD_MS
#endif
#ifdef CONFIG_NERVE_LINK
#define LINK 1
#else
#define LINK 0
#endif

static const char *TAG = "nerve";
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static senses_t s_now;
static uint32_t s_phone_time;  // River's clock, and when it said so
static int64_t s_phone_at;
static line_in_t s_in;
static uint32_t s_sent, s_heard, s_dropped, s_rec_fail;
static volatile uint32_t s_dump_from, s_dump_count;

// ---- radio packet ----
typedef struct __attribute__((packed)) {
    char mark[2];          // "RV"
    uint8_t version, flags;  // REC_F_...
    uint16_t boot, n;
    uint32_t up_s;
    int32_t lat_1e7, lon_1e7;
    int16_t alt_m, temp_c100;
    uint32_t press_pa;
    uint16_t stops, crc;
} packet_t;
_Static_assert(sizeof(packet_t) == 32, "radio packet");
#define SEND_EVERY_MS 10000
_Static_assert(LORA_RADIO_AIRTIME_US(sizeof(packet_t)) < SEND_EVERY_MS * 1000 / 100, "under 1 % of the airtime");
// Not SWARM's 0x12, so its boards do not take these packets for theirs.
#define SYNC_WORD 0x47

// ---- output ----
static void put(const char *s, size_t n) {
    // One call per line: the driver takes it whole or not at all, so lines never mix.
    if (n && usb_serial_jtag_write_bytes(s, n, pdMS_TO_TICKS(20)) != (int)n) s_dropped++;
}
static void __attribute__((format(printf, 1, 2))) say(const char *fmt, ...) {
    char body[TEXT_MAX - 8], out[TEXT_MAX];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(body, sizeof body, fmt, ap);
    va_end(ap);
    if (n > 0 && n < (int)sizeof body) put(out, line_make(out, sizeof out, body));
}
static int log_line(const char *fmt, va_list ap) {
    char b[200];
    b[0] = '#';
    int n = vsnprintf(b + 1, sizeof b - 2, fmt, ap) + 1;
    if (n > (int)sizeof b - 2) n = sizeof b - 2;
    if (b[n - 1] != '\n') b[n++] = '\n';
    put(b, n);
    return n;
}

static uint32_t now_time(bool *gps) {
    portENTER_CRITICAL(&s_mux);
    uint32_t g = s_now.gps_time, p = s_phone_time;
    int64_t at = s_phone_at;
    portEXIT_CRITICAL(&s_mux);
    *gps = g != 0;
    return g ? g : p ? p + (uint32_t)((esp_timer_get_time() - at) / 1000000) : 0;
}

static uint8_t flags(const guard_info_t *g, const senses_t *s) {
    return (g->alive ? REC_F_ALIVE : 0) | (g->out ? REC_F_OUT : 0) | (s->fix ? REC_F_FIX : 0) | (s->air_ok ? REC_F_AIR : 0);
}

static void note(int kind) {
    guard_info_t g;
    senses_t s;
    bool gps;
    guard_get(&g);
    portENTER_CRITICAL(&s_mux);
    s = s_now;
    portEXIT_CRITICAL(&s_mux);
    record_t r = {
        .kind = kind, .time = now_time(&gps), .up_ms = (uint32_t)(esp_timer_get_time() / 1000),
        .lat_1e7 = s.lat_1e7, .lon_1e7 = s.lon_1e7, .alt_dm = s.alt_dm, .press_pa = s.press_pa,
        .temp_c100 = s.temp_c100, .hum_c100 = s.hum_c100, .vbus_mv = s.vbus_mv, .batt_mv = s.batt_mv,
        .sys_mv = s.sys_mv, .stops = (uint16_t)g.stops, .stop_ms = (uint16_t)g.stop_ms, .sats = s.sats,
        .reset = esp_reset_reason(), .beats = g.beats};
    r.flags = flags(&g, &s) | (gps ? REC_F_GPSTIME : 0);
    if (!record_add(&r, !(ROBOT && g.out))) s_rec_fail++;
}

static void hello(void) {
    guard_info_t g;
    uint32_t first, last;
    guard_get(&g);
    record_range(&first, &last);
    say("HELLO,role=%s,ver=%s,boot=%u,reset=%d,gap=%lu,wasout=%d,fell=%lu,first=%lu,last=%lu", ROLE,
        esp_app_get_description()->version, record_boot(), esp_reset_reason(), (unsigned long)g.reset_gap_ms,
        g.reset_out, (unsigned long)g.reset_fell, (unsigned long)first, (unsigned long)last);
}

// ---- lines from River ----
static void obey(const char *l) {
    if (!strncmp(l, "HB,", 3)) {
        char *end;
        strtoul(l + 3, &end, 10);
        uint32_t t = *end == ',' ? strtoul(end + 1, NULL, 10) : 0;
        if (!ROBOT) guard_beat();
        if (t > 1750000000u) {
            portENTER_CRITICAL(&s_mux);
            s_phone_time = t;
            s_phone_at = esp_timer_get_time();
            portEXIT_CRITICAL(&s_mux);
        }
    } else if (!strcmp(l, "ON")) {
        const char *no = guard_on();
        if (no) say("NAK,ON,%s", no);
        else say("ACK,ON");
    } else if (!strcmp(l, "OFF")) {
        guard_off();
        say("ACK,OFF");
    } else if (!strcmp(l, "HELLO")) {
        hello();
    } else if (!strncmp(l, "REC,", 4)) {
        char *end;
        uint32_t from = strtoul(l + 4, &end, 10), count = *end == ',' ? strtoul(end + 1, NULL, 10) : 0;
        if (s_dump_count || !count) {
            say("NAK,REC,%s", count ? "busy" : "how many");
        } else {
            s_dump_from = from;
            s_dump_count = count;
        }
#if LINK
    } else if (!strncmp(l, "WISH,", 5)) {   // speed, turn, hold
        int v[3] = {0, 0, 1};
        if (sscanf(l + 5, "%d,%d,%d", v, v + 1, v + 2) == 3 && abs(v[0]) <= 100 && abs(v[1]) <= 100) {
            link_wish(v[0], v[1], v[2] != 0);
            say("ACK,WISH");
        } else {
            say("NAK,WISH");
        }
    } else if (!strncmp(l, "MUTE,", 5)) {
        link_mute(strtoul(l + 5, NULL, 10));
        say("ACK,MUTE");
#endif
#ifdef CONFIG_NERVE_ROBOT
    } else if (!strcmp(l, "CLEAR")) {
        robot_clear();
        say("ACK,CLEAR");
#endif
    } else if (!strcmp(l, "HANG,usb")) {
        say("ACK,HANG");
        for (;;) {}
    } else if (!strcmp(l, "HANG,cpu")) {
        say("ACK,HANG");
        vTaskDelay(pdMS_TO_TICKS(20));
        guard_halt();
    } else {
        say("NAK,?");
    }
}

static void usb_task(void *arg) {
    uint8_t b[128];
    esp_task_wdt_add(NULL);
    for (;;) {
        int n = usb_serial_jtag_read_bytes(b, sizeof b, pdMS_TO_TICKS(50));
        for (int i = 0; i < n; i++) {
            const char *l = line_feed(&s_in, (char)b[i]);
            if (l) obey(l);
        }
        esp_task_wdt_reset();
    }
}

static void dump_task(void *arg) {
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(50));
        uint32_t n = s_dump_count, seq = s_dump_from, sent = 0;
        if (!n) continue;
        uint32_t first, last;
        bool whole = true;
        record_range(&first, &last);
        if (seq < first) {
            n = n > first - seq ? n - (first - seq) : 0;
            seq = first;
        }
        for (; n && seq <= last; n--, seq++) {
            if (seq % 4 == 0) vTaskDelay(1);  // the other tasks need the processor and the port too
            record_t r;
            if (!record_get(seq, &r)) continue;
            char body[TEXT_MAX - 8], out[TEXT_MAX];
            snprintf(body, sizeof body,
                     "R,%lu,%u,%u,%u,%lu,%lu,%ld,%ld,%ld,%lu,%d,%u,%u,%u,%u,%u,%u,%u,%u,%lu", (unsigned long)r.seq, r.kind,
                     r.flags, r.boot, (unsigned long)r.time, (unsigned long)r.up_ms, (long)r.lat_1e7, (long)r.lon_1e7,
                     (long)r.alt_dm, (unsigned long)r.press_pa, r.temp_c100, r.hum_c100, r.vbus_mv, r.batt_mv, r.sys_mv,
                     r.stops, r.stop_ms, r.sats, r.reset, (unsigned long)r.beats);
            size_t len = line_make(out, sizeof out, body);
            // Patient, unlike put(): this task has nothing else to do.
            if (usb_serial_jtag_write_bytes(out, len, pdMS_TO_TICKS(1000)) != (int)len) {
                whole = false;
                break;
            }
            sent++;
        }
        char body[60], out[70];
        if (whole) snprintf(body, sizeof body, "REND,%lu,%lu", (unsigned long)sent, (unsigned long)seq);
        else strcpy(body, "NAK,REC,too slow");
        usb_serial_jtag_write_bytes(out, line_make(out, sizeof out, body), pdMS_TO_TICKS(1000));
        s_dump_count = 0;
    }
}

// ---- radio ----
static void radio_task(void *arg) {
    static uint16_t n;
    if (GROUND) {
        lora_radio_rx_start();
        for (;;) {
            uint8_t b[64];
            size_t len;
            float rssi, snr;
            packet_t p;
            if (lora_radio_rx_poll(b, sizeof b, &len, &rssi, &snr, 1000) != ESP_OK || len != sizeof p) continue;
            memcpy(&p, b, sizeof p);
            if (memcmp(p.mark, "RV", 2) || p.version != 1 || p.crc != line_crc(&p, sizeof p - 2)) continue;
            s_heard++;
            say("P,boot=%u,n=%u,flags=%u,up=%lu,rssi=%.1f,snr=%.1f,t=%.2f,p=%lu,lat=%.6f,lon=%.6f,alt=%d,stops=%u", p.boot,
                p.n, p.flags, (unsigned long)p.up_s, rssi, snr, p.temp_c100 / 100.0, (unsigned long)p.press_pa,
                p.lat_1e7 / 1e7, p.lon_1e7 / 1e7, p.alt_m, p.stops);
        }
    }
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(SEND_EVERY_MS));
        guard_info_t g;
        senses_t s;
        guard_get(&g);
        portENTER_CRITICAL(&s_mux);
        s = s_now;
        portEXIT_CRITICAL(&s_mux);
        packet_t p = {.mark = "RV", .version = 1, .flags = flags(&g, &s), .boot = record_boot(), .n = ++n,
                      .up_s = (uint32_t)(esp_timer_get_time() / 1000000), .lat_1e7 = s.lat_1e7, .lon_1e7 = s.lon_1e7,
                      .alt_m = (int16_t)(s.alt_dm / 10), .temp_c100 = s.temp_c100, .press_pa = s.press_pa,
                      .stops = (uint16_t)g.stops};
        p.crc = line_crc(&p, sizeof p - 2);
        if (lora_radio_tx((const uint8_t *)&p, sizeof p) == ESP_OK) s_sent++;
    }
}

// ---- screen ----
static void draw(void) {
    guard_info_t g;
    senses_t s;
    uint32_t first, last;
    guard_get(&g);
    record_range(&first, &last);
    portENTER_CRITICAL(&s_mux);
    s = s_now;
    portEXIT_CRITICAL(&s_mux);
    if (GROUND) {
        swarm_display_row(0, " GROUND STATION");
        swarm_display_row(1, "heard: %lu", (unsigned long)s_heard);
    } else {
        swarm_display_row(0, g.alive ? " RIVER ALIVE" : " RIVER SILENT");
        swarm_display_row(1, "output %s  stops %lu", g.out ? "ON " : "off", (unsigned long)g.stops);
        swarm_display_row(6, "radio %lu", (unsigned long)s_sent);
    }
    if (s.air_ok) {
        swarm_display_row(2, "%.1f C   %.0f %%", s.temp_c100 / 100.0, s.hum_c100 / 100.0);
        swarm_display_row(3, "%.1f hPa", s.press_pa / 100.0);
    }
    if (s.fix) swarm_display_row(4, "GPS %u sat  %ld m", s.sats, (long)s.alt_dm / 10);
    else swarm_display_row(4, "GPS searching (%u)", s.sats);
    swarm_display_row(5, "record %lu", (unsigned long)last);
    swarm_display_row(7, "usb %.2f V", s.vbus_mv / 1000.0);
}

#if LINK
static uint32_t river_age(void) {
    guard_info_t g;
    guard_get(&g);
    return g.silent_ms;
}

static void link_lines(void) {
    link_info_t i;
    link_get(&i);
    say("L,sent=%lu,heard=%lu,lost=%lu,refused=%lu,silent=%ld,n=%lu,avg=%lu,max=%lu,late20=%lu,late50=%lu,holds=%lu,hold_ms=%lu,go=%d,rssi=%d",
        (unsigned long)i.sent, (unsigned long)i.heard, (unsigned long)i.lost, (unsigned long)i.refused, (long)i.silent_ms,
        (unsigned long)i.round_n, (unsigned long)(i.round_n ? i.round_sum_us / i.round_n : 0), (unsigned long)i.round_max_us,
        (unsigned long)i.late20, (unsigned long)i.late50, (unsigned long)i.holds, (unsigned long)i.hold_ms, i.go, i.rssi);
#ifdef CONFIG_NERVE_ROBOT
    robot_info_t r;
    robot_get(&r);
    say("T,steps=%lu,missed=%lu,late=%lu,over500=%lu,over1000=%lu,over2000=%lu,work=%lu,badread=%lu,state=%d,angle=%.2f,rate=%.2f,l=%.0f,r=%.0f",
        (unsigned long)r.steps, (unsigned long)r.missed, (unsigned long)r.late_max_us, (unsigned long)r.late500,
        (unsigned long)r.late1000, (unsigned long)r.late2000, (unsigned long)r.work_max_us, (unsigned long)r.bad_reads, r.state,
        r.angle, r.gyro, r.left, r.right);
#endif
}
#endif

void app_main(void) {
    guard_start(!GROUND, SILENCE_MS);  // first of all: the output is held low from here on
    usb_serial_jtag_driver_config_t u = {.tx_buffer_size = 4096, .rx_buffer_size = 1024};
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&u));
    esp_log_set_vprintf(log_line);

    i2c_master_bus_handle_t bus = senses_start();
    xTaskCreatePinnedToCore(usb_task, "usb", 6144, NULL, 12, NULL, 1);
    bool rec = record_start();
    if (!rec) ESP_LOGE(TAG, "no flight record");
    if (bus && swarm_display_init(bus) == ESP_OK) swarm_display_start(draw, 500);

    lora_chip_t chip;
    lora_params_t p = {.freq_khz = 916700, .bw_khz = 500, .sf = 8, .cr_denom = 5, .sync_word = SYNC_WORD, .tx_dbm = 2};
    bool radio = lora_radio_init(&chip) == ESP_OK && lora_radio_set_params(&p) == ESP_OK;
    if (radio) xTaskCreatePinnedToCore(radio_task, "radio", 6144, NULL, 7, NULL, 0);
    else ESP_LOGE(TAG, "no radio");
    xTaskCreatePinnedToCore(dump_task, "dump", 4096, NULL, 3, NULL, 0);

#ifdef CONFIG_NERVE_ROBOT
    record_ahead(120);   // ten hours without an erase, which would stop the balancing for 37 ms
#endif
#if LINK
    if (!link_start(ROBOT, river_age)) ESP_LOGE(TAG, "no ESP-NOW");
#endif
#ifdef CONFIG_NERVE_ROBOT
    if (!senses_motion_power() || !robot_start()) {
        ESP_LOGE(TAG, "no motion sensor");
        // A hung sensor gets better only without power. Once: after a real power-on there is nothing left to try.
        if (esp_reset_reason() != ESP_RST_POWERON) {
            ESP_LOGE(TAG, "switching the board off and on");
            vTaskDelay(pdMS_TO_TICKS(100));
            senses_power_cycle();
        }
    }
#endif

    hello();
    esp_task_wdt_add(NULL);
    guard_info_t g, was = {0};
    bool was_on = false;
    TickType_t last = xTaskGetTickCount();
    for (uint32_t tick = 0;; tick++) {  // ten times a second: events; once a second: the state
        esp_task_wdt_reset();
        guard_get(&g);
        if (g.stops != was.stops) {
            say("STOP,%lu,%lu", (unsigned long)g.stops, (unsigned long)g.stop_ms);
            note(REC_STOP);
        }
        if (g.alive != was.alive) note(g.alive ? REC_ALIVE : REC_SILENT);
        if (g.out != was_on && g.stops == was.stops) note(g.out ? REC_ON : REC_OFF);
        was_on = g.out;
        was = g;
        if (tick % 10 == 0) {
            senses_t s;
            senses_read(&s);
            portENTER_CRITICAL(&s_mux);
            s_now = s;
            portEXIT_CRITICAL(&s_mux);
            if (tick == 0) note(REC_START);
            else if (tick % 50 == 0) note(REC_TICK);
            bool gps;
            uint32_t first, end, t = now_time(&gps);
            record_range(&first, &end);
            say("S,up=%lu,alive=%d,out=%d,beats=%lu,gaps=%lu,stops=%lu,stop_ms=%lu,bad=%lu,drop=%lu",
                (unsigned long)(esp_timer_get_time() / 1000), g.alive, g.out, (unsigned long)g.beats, (unsigned long)g.gaps,
                (unsigned long)g.stops, (unsigned long)g.stop_ms, (unsigned long)s_in.bad, (unsigned long)s_dropped);
            say("A,air=%d,t=%.2f,h=%.1f,p=%lu,usb=%u,batt=%u,sys=%u,rec=%lu,recfail=%lu,erase=%lu,radio=%d,sent=%lu,heard=%lu", s.air_ok,
                s.temp_c100 / 100.0, s.hum_c100 / 100.0, (unsigned long)s.press_pa, s.vbus_mv, s.batt_mv, s.sys_mv,
                (unsigned long)end, (unsigned long)s_rec_fail, (unsigned long)record_erase_ms(), radio, (unsigned long)s_sent, (unsigned long)s_heard);
            say("G,fix=%d,sats=%u,lat=%.6f,lon=%.6f,alt=%.1f,time=%lu,gps=%d,lines=%lu", s.fix, s.sats, s.lat_1e7 / 1e7,
                s.lon_1e7 / 1e7, s.alt_dm / 10.0, (unsigned long)t, gps, (unsigned long)s.gps_lines);
        }
#if LINK
        if (tick % 10 == 5) link_lines();
        if (ROBOT) {
            static uint32_t changes;
            link_info_t i;
            link_get(&i);
            if (i.change_n != changes) say("%s,%lu,%lu", i.go ? "GO" : "HOLD", (unsigned long)i.change_n, (unsigned long)i.change_age_ms);
            changes = i.change_n;
            if (!g.out && record_blank() < 120) record_ahead(record_blank() + 1);
        }
#endif
        vTaskDelayUntil(&last, pdMS_TO_TICKS(100));
    }
}
