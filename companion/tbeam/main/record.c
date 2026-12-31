// SPDX-License-Identifier: MIT
#include "record.h"

#include <string.h>

#include "esp_log.h"
#include "esp_partition.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "line.h"

#define SECTOR 4096
#define PER_SECTOR (SECTOR / sizeof(record_t))

static const esp_partition_t *s_part;
static SemaphoreHandle_t s_lock;
static uint32_t s_slots, s_next, s_last;  // number of slots, next slot, last sequence number
static uint16_t s_boot = 1;
static uint32_t s_erase_ms, s_ahead;  // s_ahead: sectors after the current one that are blank already

// An entry lives in slot seq % slots, so any entry is found without searching.
static bool load(uint32_t slot, record_t *r) {
    return esp_partition_read(s_part, slot * sizeof *r, r, sizeof *r) == ESP_OK;
}
static bool good(const record_t *r, uint32_t slot) {
    return r->seq != 0 && r->seq != 0xFFFFFFFFu && r->seq % s_slots == slot && r->crc == line_crc(r, 62);
}

bool record_start(void) {
    s_part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, 0x40, "record");
    if (!s_part) return false;
    s_lock = xSemaphoreCreateMutex();
    s_slots = s_part->size / sizeof(record_t);
    record_t r;
    uint32_t refused = 0;
    // One look per sector finds the newest one, then the entries in it. A sector's first entry can be
    // damaged by a power cut, so a sector is judged by its first good entry.
    for (uint32_t sec = 0; sec < s_slots / PER_SECTOR; sec++) {
        if (sec % 16 == 0) vTaskDelay(1);  // a flash full of other data takes seconds: let the watchdog live
        for (uint32_t i = 0; i < PER_SECTOR; i++) {
            uint32_t slot = sec * PER_SECTOR + i;
            if (!load(slot, &r)) return false;
            if (good(&r, slot)) {
                if (r.seq > s_last) s_last = r.seq;
                break;
            }
            if (r.seq == 0xFFFFFFFFu && r.crc == 0xFFFF) break;  // blank from here on
            refused++;
        }
    }
    uint32_t newest = s_last % s_slots / PER_SECTOR * PER_SECTOR;
    for (uint32_t slot = newest; s_last && slot < newest + PER_SECTOR; slot++)
        if (load(slot, &r) && good(&r, slot) && r.seq >= s_last) {
            s_last = r.seq;
            s_boot = r.boot + 1;
        }
    // On a flash that holds something else, begin at a sector's start: that one gets erased first.
    s_next = s_last ? s_last + 1 : PER_SECTOR;
    ESP_LOGI("record", "%lu slots, last entry %lu, start number %u, %lu refused", (unsigned long)s_slots,
             (unsigned long)s_last, s_boot, (unsigned long)refused);
    return true;
}

uint16_t record_boot(void) { return s_boot; }
uint32_t record_erase_ms(void) { return s_erase_ms; }

void record_range(uint32_t *first, uint32_t *last) {
    // The sector being written was erased, so the oldest entries still there begin one sector later.
    uint32_t next_erase = (s_last / PER_SECTOR + 1 + s_ahead) * PER_SECTOR;
    *last = s_last;
    *first = next_erase > s_slots ? next_erase - s_slots : (s_last ? PER_SECTOR : 0);
}

static bool erase(uint32_t sector) {
    int64_t t = esp_timer_get_time();
    esp_err_t e = esp_partition_erase_range(s_part, sector * SECTOR, SECTOR);
    uint32_t ms = (uint32_t)((esp_timer_get_time() - t) / 1000);
    if (ms > s_erase_ms) s_erase_ms = ms;
    return e == ESP_OK;
}

static bool blank(uint32_t sector) {
    record_t r;
    for (uint32_t i = 0; i < PER_SECTOR; i++) {
        if (!load(sector * PER_SECTOR + i, &r)) return false;
        for (size_t k = 0; k < sizeof r; k++) if (((uint8_t *)&r)[k] != 0xFF) return false;
    }
    return true;
}

void record_ahead(uint32_t sectors) {
    if (!s_part) return;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    uint32_t now = (s_next - 1) / PER_SECTOR, all = s_slots / PER_SECTOR;
    while (s_ahead < sectors) {
        uint32_t sector = (now + 1 + s_ahead) % all;
        if (!blank(sector) && !erase(sector)) break;
        s_ahead++;
        vTaskDelay(1);   // the watchdog wants to see the idle task
    }
    s_erase_ms = 0;   // from here on it counts what disturbs others
    xSemaphoreGive(s_lock);
}

uint32_t record_blank(void) { return s_ahead; }

bool record_add(record_t *r, bool may_erase) {
    if (!s_part) return false;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    bool ok = false;
    // A slot half written before a power cut is not blank: leave it and take the next one.
    for (unsigned tries = 0; tries <= PER_SECTOR && !ok; tries++, s_next++) {
        uint32_t slot = s_next % s_slots;
        if (slot % PER_SECTOR == 0) {
            if (s_ahead) s_ahead--;
            else if (!may_erase) break;   // no entry is better than a stop: the next one tries again
            else if (!erase(slot / PER_SECTOR)) continue;
        } else {
            record_t old, blank;
            memset(&blank, 0xFF, sizeof blank);
            if (!load(slot, &old) || memcmp(&old, &blank, sizeof old)) continue;
        }
        r->seq = s_next;
        r->boot = s_boot;
        r->version = 1;
        memset(r->spare, 0, sizeof r->spare);
        r->crc = line_crc(r, 62);
        record_t back;
        ok = esp_partition_write(s_part, slot * sizeof *r, r, sizeof *r) == ESP_OK && load(slot, &back) &&
             !memcmp(&back, r, sizeof back);
        if (ok) s_last = s_next;
    }
    xSemaphoreGive(s_lock);
    return ok;
}

bool record_get(uint32_t seq, record_t *r) {
    if (!s_part || !seq) return false;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    bool ok = load(seq % s_slots, r) && good(r, seq % s_slots) && r->seq == seq;
    xSemaphoreGive(s_lock);
    return ok;
}
