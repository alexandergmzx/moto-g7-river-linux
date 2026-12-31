// SPDX-License-Identifier: MIT
#include "link.h"
#include "sdkconfig.h"
#ifdef CONFIG_NERVE_LINK

#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "link_key.h"   // made by CMake from a private file: LINK_KEY, 32 bytes

#define CHANNEL 1
// Addresses of our own ("locally administered"), so the boards' real ones appear nowhere
static const uint8_t k_addr[2][6] = {{0x02, 'N', 'E', 'R', 'V', 0}, {0x02, 'N', 'E', 'R', 'V', 1}};
static const uint8_t k_key[32] = LINK_KEY;

typedef struct __attribute__((packed)) {
    char mark;                // 'W' wish, 'A' answer
    uint8_t hold;             // wish
    int8_t speed, turn;       // wish
    uint32_t robot;           // the robot's random number of this start; in a wish: the one last heard
    uint32_t ground;          // the same of the ground's board
    uint32_t n;               // counter of the wish; an answer repeats it
    uint32_t clock;           // the robot's milliseconds; in a wish: the newest ones heard
    int16_t angle_c;          // answer: 0.01 degrees
    uint8_t state;            // answer
    uint8_t river;            // wish: age of River's last sign, 10 ms; 255 = longer
} msg_t;

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static bool s_robot;
static uint32_t (*s_river)(void);
static uint32_t s_me, s_other;       // random numbers of this start, ours and theirs
static uint32_t s_n, s_got, s_clock; // own counter; highest one accepted; newest clock heard
static int64_t s_sent_at[64], s_last, s_mute_until, s_change;
static msg_t s_wish = {.mark = 'W', .hold = 1}, s_answer = {.mark = 'A'};
static link_info_t s_info;

static uint32_t ms_now(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static void count(uint32_t n) {
    if (s_got && n > s_got) s_info.lost += n - s_got - 1;
    s_got = n;
    s_last = esp_timer_get_time();
    s_info.heard++;
}

static void heard(const esp_now_recv_info_t *from, const uint8_t *data, int len) {
    msg_t m, reply = {0};
    bool answer = false;
    // Only what was sent to this board alone: that is always encrypted
    if (len != sizeof m || memcmp(from->src_addr, k_addr[!s_robot], 6) || memcmp(from->des_addr, k_addr[s_robot], 6)) return;
    memcpy(&m, data, sizeof m);
    portENTER_CRITICAL(&s_mux);
    int64_t now = esp_timer_get_time();
    if (now < s_mute_until) {
        // deaf
    } else if (s_robot && m.mark == 'W') {
        bool fresh = m.robot == s_me && ms_now() - m.clock <= LINK_SILENT_MS;
        if (fresh && m.ground != s_other) {   // the ground's board started anew
            s_other = m.ground;
            s_got = 0;
        }
        if (fresh && m.n > s_got) {
            count(m.n);
            s_wish = m;
        } else {
            s_info.refused++;
        }
        reply = s_answer;
        reply.robot = s_me;
        reply.ground = m.ground;
        reply.n = m.n;
        reply.clock = ms_now();
        answer = true;
    } else if (!s_robot && m.mark == 'A') {
        if (m.ground == s_me && m.n > s_got && m.n <= s_n) {
            count(m.n);
            s_other = m.robot;
            s_clock = m.clock;
            uint32_t us = (uint32_t)(now - s_sent_at[m.n % 64]);
            s_info.round_n++;
            s_info.round_sum_us += us;
            if (us > s_info.round_max_us) s_info.round_max_us = us;
            s_info.late20 += us > 20000;
            s_info.late50 += us > 50000;
            s_answer = m;
        } else {
            s_info.refused++;
        }
    }
    s_info.rssi = from->rx_ctrl->rssi;
    portEXIT_CRITICAL(&s_mux);
    if (answer && esp_now_send(k_addr[0], (uint8_t *)&reply, sizeof reply) == ESP_OK) s_info.sent++;
}

static void wishes(void *arg) {
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(LINK_EVERY_MS));
        uint32_t age = s_river();
        portENTER_CRITICAL(&s_mux);
        if (age > LINK_SILENT_MS) {      // River must wish again when it is back
            s_wish.speed = s_wish.turn = 0;
            s_wish.hold = 1;
        }
        bool mute = esp_timer_get_time() < s_mute_until;
        msg_t m = s_wish;
        if (!mute) {
            m.robot = s_other;
            m.ground = s_me;
            m.clock = s_clock;
            m.river = age / 10 > 254 ? 255 : (uint8_t)(age / 10);
            m.n = ++s_n;
            s_sent_at[s_n % 64] = esp_timer_get_time();
        }
        portEXIT_CRITICAL(&s_mux);
        if (!mute && esp_now_send(k_addr[1], (uint8_t *)&m, sizeof m) == ESP_OK) s_info.sent++;
    }
}

bool link_start(bool robot, uint32_t (*river)(void)) {
    s_robot = robot;
    s_river = river;
    wifi_init_config_t c = WIFI_INIT_CONFIG_DEFAULT();
    c.nvs_enable = 0;
    if (esp_netif_init() != ESP_OK || esp_event_loop_create_default() != ESP_OK || esp_wifi_init(&c) != ESP_OK) return false;
    esp_wifi_set_storage(WIFI_STORAGE_RAM);
    esp_wifi_set_mode(WIFI_MODE_STA);
    esp_wifi_set_mac(WIFI_IF_STA, k_addr[robot]);
    if (esp_wifi_start() != ESP_OK) return false;
    s_me = esp_random() | 1;             // with the radio on, these are truly random
    esp_wifi_set_ps(WIFI_PS_NONE);
    esp_wifi_set_channel(CHANNEL, WIFI_SECOND_CHAN_NONE);
    esp_now_peer_info_t p = {.channel = CHANNEL, .ifidx = WIFI_IF_STA, .encrypt = true};
    memcpy(p.peer_addr, k_addr[!robot], 6);
    memcpy(p.lmk, k_key + 16, 16);
    bool ok = esp_now_init() == ESP_OK && esp_now_set_pmk(k_key) == ESP_OK && esp_now_register_recv_cb(heard) == ESP_OK &&
              esp_now_add_peer(&p) == ESP_OK;
    if (ok && !robot) xTaskCreatePinnedToCore(wishes, "wishes", 3072, NULL, 10, NULL, 0);
    ESP_LOGI("link", "ESP-NOW %s, channel %d", ok ? "ready" : "NOT ready", CHANNEL);
    return ok;
}

void link_wish(int speed, int turn, bool hold) {
    portENTER_CRITICAL(&s_mux);
    s_wish.speed = (int8_t)speed;
    s_wish.turn = (int8_t)turn;
    s_wish.hold = hold;
    portEXIT_CRITICAL(&s_mux);
}

bool link_get_wish(int *speed, int *turn) {
    portENTER_CRITICAL(&s_mux);
    int64_t now = esp_timer_get_time();
    uint32_t quiet = s_last ? (uint32_t)((now - s_last) / 1000) : 0xFFFFFFFFu, river = s_wish.river * 10u;
    bool go = s_last && quiet <= LINK_SILENT_MS && river <= LINK_SILENT_MS && quiet + river <= LINK_TOTAL_MS && !s_wish.hold;
    if (go != s_info.go) {
        s_info.go = go;
        s_change = now;
        s_info.change_n++;
        if (!go) {
            s_info.holds++;
            s_info.hold_ms = quiet + river;
        }
    }
    *speed = go ? s_wish.speed : 0;
    *turn = go ? s_wish.turn : 0;
    portEXIT_CRITICAL(&s_mux);
    return go;
}

void link_state(float angle, int state) {
    portENTER_CRITICAL(&s_mux);
    s_answer.angle_c = (int16_t)(angle * 100);
    s_answer.state = (uint8_t)state;
    portEXIT_CRITICAL(&s_mux);
}

void link_mute(uint32_t ms) {
    portENTER_CRITICAL(&s_mux);
    s_mute_until = esp_timer_get_time() + ms * 1000LL;
    portEXIT_CRITICAL(&s_mux);
}

void link_get(link_info_t *i) {
    portENTER_CRITICAL(&s_mux);
    int64_t now = esp_timer_get_time();
    *i = s_info;
    i->silent_ms = s_last ? (uint32_t)((now - s_last) / 1000) : 0xFFFFFFFFu;
    i->change_age_ms = (uint32_t)((now - s_change) / 1000);
    portEXIT_CRITICAL(&s_mux);
}
#endif
