// SPDX-License-Identifier: MIT
#include "motion.h"

#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define SCK 36
#define MOSI 35
#define MISO 37
#define CS 34
#define SD_CS 47
static spi_device_handle_t s_dev;

static bool xfer(uint8_t *b, size_t n) {
    spi_transaction_t t = {.length = n * 8, .tx_buffer = b, .rx_buffer = b};
    return spi_device_polling_transmit(s_dev, &t) == ESP_OK;
}
static bool wr(uint8_t reg, uint8_t v) {
    WORD_ALIGNED_ATTR uint8_t b[4] = {reg, v};
    return xfer(b, 2);
}
static int rd(uint8_t reg) {
    WORD_ALIGNED_ATTR uint8_t b[4] = {reg | 0x80, 0};
    return xfer(b, 2) ? b[1] : -1;
}

// A memory card starts in a mode in which it ignores its chip select: it takes messages meant for the
// sensor for commands, and answers them on the same wire. CMD0 with the chip select low puts it into SPI mode;
// from then on it keeps quiet unless it is selected. Nothing on the card is read or written.
static bool quiet_card(void) {
    spi_device_interface_config_t slow = {.clock_speed_hz = 400000, .mode = 0, .spics_io_num = -1, .queue_size = 1};
    spi_device_handle_t card;
    if (spi_bus_add_device(SPI3_HOST, &slow, &card) != ESP_OK) return false;
    WORD_ALIGNED_ATTR uint8_t b[16];
    bool there = false;
    for (int tries = 0; tries < 5 && !there; tries++) {
        spi_transaction_t t = {.length = 80, .tx_buffer = b, .rx_buffer = b};
        gpio_set_level(SD_CS, 1);
        memset(b, 0xFF, sizeof b);
        spi_device_polling_transmit(card, &t);       // 80 clocks unselected: the card wakes up
        static const uint8_t cmd0[] = {0x40, 0, 0, 0, 0, 0x95};
        memset(b, 0xFF, sizeof b);
        memcpy(b, cmd0, sizeof cmd0);
        t.length = sizeof b * 8;
        gpio_set_level(SD_CS, 0);
        spi_device_polling_transmit(card, &t);
        gpio_set_level(SD_CS, 1);
        for (size_t i = sizeof cmd0; i < sizeof b; i++) there = there || b[i] == 0x01;
        memset(b, 0xFF, sizeof b);
        t.length = 8;
        spi_device_polling_transmit(card, &t);       // it lets go of the wire only with a clock
    }
    spi_bus_remove_device(card);
    ESP_LOGI("motion", "memory card: %s", there ? "there, and quiet" : "none, or it does not answer");
    return there;
}

bool motion_start(void) {
    gpio_set_direction(SD_CS, GPIO_MODE_OUTPUT);
    gpio_set_level(SD_CS, 1);
    spi_bus_config_t bus = {.sclk_io_num = SCK, .mosi_io_num = MOSI, .miso_io_num = MISO, .quadwp_io_num = -1, .quadhd_io_num = -1};
    spi_device_interface_config_t dev = {.clock_speed_hz = 8000000, .mode = 0, .spics_io_num = CS, .queue_size = 1};
    if (spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_DISABLED) != ESP_OK || spi_bus_add_device(SPI3_HOST, &dev, &s_dev) != ESP_OK) return false;
    quiet_card();
    // No reset (0xB0 to 0x60): spoken to within 30 ms after one, the sensor hung, read 3e as its name and took no
    // settings until it lost its power (2026-12-31). Writing every setting again does the same job.
    int id = rd(0x00);
    static const uint8_t set[][2] = {
        {0x02, 0x60},      // addresses count up. Bit 5 stays set as after a reset: without it nothing reads right
        {0x03, 0x03},      // acceleration: 2 g, 897 a second
        {0x04, 0x43},      // rotation: 256 degrees per second, 897 a second
        {0x06, 0x55},      // both filtered at 5.4 % of that, 48 Hz (the MPU6050 had 42)
        {0x08, 0x03},      // both on
    };
    bool ok = id == 0x05;
    for (size_t i = 0; i < sizeof set / sizeof set[0]; i++) {
        wr(set[i][0], set[i][1]);
        int got = rd(set[i][0]);
        if (got != set[i][1]) {
            ESP_LOGE("motion", "register %02x: %02x instead of %02x", set[i][0], got, set[i][1]);
            ok = false;
        }
    }
    ESP_LOGI("motion", "QMI8658 %s (id %02x)", ok ? "ready" : "NOT ready", id);
    vTaskDelay(pdMS_TO_TICKS(100));  // the rotation sensor needs a moment
    return ok;
}

bool motion_read(motion_t *m) {
    WORD_ALIGNED_ATTR uint8_t b[16] = {0x35 | 0x80};
    if (!s_dev || !xfer(b, 13)) return false;
    // The bus itself notices nothing. A sensor that is gone gives all zeros or all ones, one that hangs
    // repeats itself; a live one has new numbers every 1.1 ms, and they are never quiet.
    static int16_t old[6];
    static int same;
    int16_t v[6];
    memcpy(v, b + 1, 12);
    same = memcmp(v, old, sizeof v) ? 0 : same + 1;
    memcpy(old, v, sizeof v);
    bool zeros = true, ones = true;
    for (int i = 0; i < 6; i++) zeros = zeros && v[i] == 0, ones = ones && v[i] == -1;
    if (zeros || ones || same >= 3) return false;
    *m = (motion_t){v[0] / 16384.f, v[1] / 16384.f, v[2] / 16384.f, v[3] / 128.f, v[4] / 128.f, v[5] / 128.f};
    return true;
}
