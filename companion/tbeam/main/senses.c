// SPDX-License-Identifier: MIT
#include "senses.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "board_pins.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "line.h"
#include "pmu.h"

static const char *TAG = "senses";
static i2c_master_dev_handle_t s_air, s_power;
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static senses_t s_gps;            // only the GPS fields are used
static int64_t s_fix_at, s_time_at;

static bool rd(i2c_master_dev_handle_t d, uint8_t reg, uint8_t *b, size_t n) {
    return d && i2c_master_transmit_receive(d, &reg, 1, b, n, 50) == ESP_OK;
}
static bool wr(i2c_master_dev_handle_t d, uint8_t reg, uint8_t v) {
    return d && i2c_master_transmit(d, (uint8_t[]){reg, v}, 2, 50) == ESP_OK;
}

// AXP2101 registers, as named in XPowersLib: 0x18 bit 1 = charge the cell, 0x16 bits 2..0 = input limit.
// Without a cell the limit is hard: what goes over it, even for a moment, pulls the whole board down. With
// Wi-Fi on, a board once switched itself off at 500 mA, for good, until it was unplugged (2026-12-31).
#ifdef CONFIG_NERVE_LINK
#define USB_LIMIT 2  // 900 mA
#else
#define USB_LIMIT 1  // 500 mA
#endif
static void power_limits(void) {
    i2c_device_config_t c = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x34, .scl_speed_hz = 100000};
    uint8_t charge = 0xFF, limit = 0xFF;
    if (i2c_master_bus_add_device(swarm_pmu_bus(), &c, &s_power) == ESP_OK && rd(s_power, 0x18, &charge, 1) &&
        rd(s_power, 0x16, &limit, 1)) {
        wr(s_power, 0x18, charge & ~0x02);
        wr(s_power, 0x16, (limit & 0xF8) | USB_LIMIT);
        rd(s_power, 0x18, &charge, 1);
        rd(s_power, 0x16, &limit, 1);
    }
    bool ok = !(charge & 0x02) && (limit & 0x07) == USB_LIMIT;
    uint8_t why[2] = {0, 0};
    rd(s_power, 0x20, why, 2);
    ESP_LOGI(TAG, "power limits %s: 0x18=%02x 0x16=%02x; switched on by %02x, last off by %02x", ok ? "set" : "NOT SET", charge,
             limit, why[0], why[1]);
}

// ALDO2 and BLDO1: 0x93 and 0x96 set the voltage (0.5 V + 0.1 V each step), 0x90 bits 1 and 4 switch them on.
bool senses_motion_power(void) {
    uint8_t on = 0, v;
    static const uint8_t reg[] = {0x93, 0x96};
    for (int i = 0; i < 2; i++)
        if (!rd(s_power, reg[i], &v, 1) || !wr(s_power, reg[i], (v & 0xE0) | 28)) return false;
    // off first: a card remembers its mode, also through a restart of the board
    if (rd(s_power, 0x90, &on, 1)) wr(s_power, 0x90, on & ~0x12);
    vTaskDelay(pdMS_TO_TICKS(100));
    bool ok = rd(s_power, 0x90, &on, 1) && wr(s_power, 0x90, on | 0x12) && rd(s_power, 0x90, &on, 1) && (on & 0x12) == 0x12;
    vTaskDelay(pdMS_TO_TICKS(50));
    return ok;
}

void senses_power_cycle(void) {
    uint8_t v;
    if (rd(s_power, 0x10, &v, 1)) wr(s_power, 0x10, v | 0x02);
    vTaskDelay(pdMS_TO_TICKS(1000));
}

// BME280: calibration and formulas from Bosch's data sheet BST-BME280-DS002, 4.2.2 and 4.2.3.
static struct {
    uint16_t t1, p1;
    int16_t t2, t3, p2, p3, p4, p5, p6, p7, p8, p9, h2, h4, h5;
    uint8_t h1, h3;
    int8_t h6;
} k;

static void air_start(i2c_master_bus_handle_t bus) {
    uint8_t id = 0, a[26], h[7];
    for (int addr = 0x77; addr >= 0x76 && !s_air; addr--) {
        if (i2c_master_probe(bus, addr, 50) != ESP_OK) continue;
        i2c_device_config_t c = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = addr, .scl_speed_hz = 100000};
        i2c_master_dev_handle_t d;
        if (i2c_master_bus_add_device(bus, &c, &d) != ESP_OK) continue;
        if (rd(d, 0xD0, &id, 1) && id == 0x60) s_air = d;
        else i2c_master_bus_rm_device(d);
    }
    if (!s_air || !rd(s_air, 0x88, a, 26) || !rd(s_air, 0xE1, h, 7)) {
        s_air = NULL;
        ESP_LOGW(TAG, "no BME280 (id %02x)", id);
        return;
    }
#define U16(i) (uint16_t)(a[i] | a[(i) + 1] << 8)
    k.t1 = U16(0); k.t2 = (int16_t)U16(2); k.t3 = (int16_t)U16(4);
    k.p1 = U16(6); k.p2 = (int16_t)U16(8); k.p3 = (int16_t)U16(10); k.p4 = (int16_t)U16(12);
    k.p5 = (int16_t)U16(14); k.p6 = (int16_t)U16(16); k.p7 = (int16_t)U16(18); k.p8 = (int16_t)U16(20);
    k.p9 = (int16_t)U16(22);
    k.h1 = a[25];
    k.h2 = (int16_t)(h[0] | h[1] << 8);
    k.h3 = h[2];
    k.h4 = (int16_t)((int8_t)h[3] * 16 | (h[4] & 0x0F));
    k.h5 = (int16_t)((int8_t)h[5] * 16 | h[4] >> 4);
    k.h6 = (int8_t)h[6];
    wr(s_air, 0xF2, 0x01);         // humidity x1
    wr(s_air, 0xF5, 4 << 5);       // every 500 ms, no filter
    wr(s_air, 0xF4, 1 << 5 | 1 << 2 | 3);  // temperature x1, pressure x1, running
    vTaskDelay(pdMS_TO_TICKS(20));
    ESP_LOGI(TAG, "BME280 found");
}

static void air_read(senses_t *s) {
    uint8_t d[8];
    s->air_ok = false;
    if (!rd(s_air, 0xF7, d, 8)) return;
    int32_t rp = d[0] << 12 | d[1] << 4 | d[2] >> 4, rt = d[3] << 12 | d[4] << 4 | d[5] >> 4, rh = d[6] << 8 | d[7];
    if (rt == 0x80000 || rp == 0x80000) return;  // nothing measured yet
    double v1 = (rt / 16384.0 - k.t1 / 1024.0) * k.t2, v2 = rt / 131072.0 - k.t1 / 8192.0;
    double fine = v1 + v2 * v2 * k.t3, t = fine / 5120.0;
    v1 = fine / 2.0 - 64000.0;
    v2 = v1 * v1 * k.p6 / 32768.0 + v1 * k.p5 * 2.0;
    v2 = v2 / 4.0 + k.p4 * 65536.0;
    v1 = (k.p3 * v1 * v1 / 524288.0 + k.p2 * v1) / 524288.0;
    v1 = (1.0 + v1 / 32768.0) * k.p1;
    if (v1 == 0) return;
    double p = (1048576.0 - rp - v2 / 4096.0) * 6250.0 / v1;
    p += (k.p9 * p * p / 2147483648.0 + p * k.p8 / 32768.0 + k.p7) / 16.0;
    double h = fine - 76800.0;
    h = (rh - (k.h4 * 64.0 + k.h5 / 16384.0 * h)) *
        (k.h2 / 65536.0 * (1.0 + k.h6 / 67108864.0 * h * (1.0 + k.h3 / 67108864.0 * h)));
    h *= 1.0 - k.h1 * h / 524288.0;
    h = h < 0 ? 0 : h > 100 ? 100 : h;
    if (t < -45 || t > 90 || p < 20000 || p > 115000) return;
    s->temp_c100 = (int16_t)lround(t * 100);
    s->hum_c100 = (uint16_t)lround(h * 100);
    s->press_pa = (uint32_t)lround(p);
    s->air_ok = true;
}

static void gps_line(const char *l) {
    char f[16], g[16];
    int32_t lat, lon;
    if (!nmea_ok(l) || strlen(l) < 7) return;
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_mux);
    s_gps.gps_lines++;
    portEXIT_CRITICAL(&s_mux);
    if (!memcmp(l + 3, "RMC", 3)) {
        uint32_t t;
        bool valid = nmea_field(l, 2, f, sizeof f) && f[0] == 'A';
        if (valid && nmea_field(l, 1, f, sizeof f) && nmea_field(l, 9, g, sizeof g) && nmea_time(f, g, &t)) {
            portENTER_CRITICAL(&s_mux);
            s_gps.gps_time = t;
            s_time_at = now;
            portEXIT_CRITICAL(&s_mux);
        }
    } else if (!memcmp(l + 3, "GGA", 3)) {
        bool fix = nmea_field(l, 6, f, sizeof f) && f[0] >= '1' && f[0] <= '5';
        fix = fix && nmea_field(l, 2, f, sizeof f) && nmea_field(l, 3, g, sizeof g) && nmea_angle(f, g, &lat);
        fix = fix && nmea_field(l, 4, f, sizeof f) && nmea_field(l, 5, g, sizeof g) && nmea_angle(f, g, &lon);
        int sats = nmea_field(l, 7, f, sizeof f) ? atoi(f) : 0;
        int32_t alt = nmea_field(l, 9, g, sizeof g) ? (int32_t)lround(atof(g) * 10) : 0;
        portENTER_CRITICAL(&s_mux);
        s_gps.sats = (uint8_t)(sats < 0 || sats > 99 ? 0 : sats);
        if (fix) {
            s_gps.lat_1e7 = lat;
            s_gps.lon_1e7 = lon;
            s_gps.alt_dm = alt;
            s_fix_at = now;
        }
        portEXIT_CRITICAL(&s_mux);
    }
}

static void gps_task(void *arg) {
    static char l[100];
    size_t n = 0;
    uint8_t b[64];
    for (;;) {
        int got = uart_read_bytes(UART_NUM_1, b, sizeof b, pdMS_TO_TICKS(100));
        for (int i = 0; i < got; i++) {
            if (b[i] == '$') n = 0;
            if (b[i] == '\r' || b[i] == '\n') {
                l[n] = 0;
                if (n) gps_line(l);
                n = 0;
            } else if (n < sizeof l - 1) {
                l[n++] = (char)b[i];
            }
        }
    }
}

i2c_master_bus_handle_t senses_start(void) {
    swarm_pmu_info_t p;
    if (swarm_pmu_init(NULL, &p) == ESP_OK) {
        power_limits();
#ifdef CONFIG_NERVE_ROBOT
        // Everything on the sensor rails starts from nothing: ALDO1, ALDO2, BLDO1 off, before anybody uses their buses
        uint8_t on;
        if (rd(s_power, 0x90, &on, 1)) {
            wr(s_power, 0x90, on & ~0x13);
            vTaskDelay(pdMS_TO_TICKS(300));
            wr(s_power, 0x90, on | 0x01);
            vTaskDelay(pdMS_TO_TICKS(50));
        }
#endif
    }
    else ESP_LOGE(TAG, "the power chip does not answer");

    i2c_master_bus_handle_t bus = NULL;
    i2c_master_bus_config_t c = {.i2c_port = -1, .sda_io_num = SWARM_PIN_I2C_SDA, .scl_io_num = SWARM_PIN_I2C_SCL,
                                 .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
                                 .flags.enable_internal_pullup = true};
    if (i2c_new_master_bus(&c, &bus) == ESP_OK) air_start(bus);

    uart_config_t u = {.baud_rate = 9600, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
                       .stop_bits = UART_STOP_BITS_1, .source_clk = UART_SCLK_DEFAULT};
    if (uart_driver_install(UART_NUM_1, 2048, 0, 0, NULL, 0) == ESP_OK && uart_param_config(UART_NUM_1, &u) == ESP_OK &&
        uart_set_pin(UART_NUM_1, SWARM_PIN_GPS_TX, SWARM_PIN_GPS_RX, -1, -1) == ESP_OK)
        xTaskCreate(gps_task, "gps", 4096, NULL, 6, NULL);
    return bus;
}

void senses_read(senses_t *s) {
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_mux);
    *s = s_gps;
    s->fix = s_fix_at && now - s_fix_at < 3000000;
    if (s->gps_time) s->gps_time += (uint32_t)((now - s_time_at) / 1000000);
    portEXIT_CRITICAL(&s_mux);
    air_read(s);
    swarm_pmu_info_t p;
    if (swarm_pmu_read(&p) == ESP_OK) {
        s->vbus_mv = p.vbus_mv;
        s->sys_mv = p.sys_mv;
        s->batt = p.battery_present;
        s->batt_mv = p.battery_present ? p.batt_mv : 0;
    }
}
