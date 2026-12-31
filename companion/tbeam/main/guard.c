// SPDX-License-Identifier: MIT
#include "guard.h"

#include "driver/gpio.h"
#include "driver/mcpwm_prelude.h"
#include "esp_attr.h"
#include "esp_ipc_isr.h"
#include "esp_private/esp_clk.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"

#define PIN 21
#define TICK_HZ 40000  // near the slowest the unit can count

static mcpwm_sync_handle_t s_sync;
static mcpwm_gen_handle_t s_gen;
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static bool s_drive, s_wanted;
static uint32_t s_ms = GUARD_MS;
static int64_t s_last;  // last sign of life, 0 = none yet
static uint32_t s_beats, s_run, s_gaps, s_stops, s_stop_ms, s_reset_gap;
static uint32_t s_reset_fell;
static bool s_reset_out;

// Survives a restart, not a power cut: lets the next start say how long the silence was.
#define RTC_MAGIC 0x4E455256
static RTC_NOINIT_ATTR uint32_t r_magic, r_out, r_fell;
static RTC_NOINIT_ATTR uint64_t r_last;

static void fell(void *arg) {
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL_ISR(&s_mux);
    if (gpio_get_level(PIN) == 0) {  // else: late news of an earlier OFF
        if (s_wanted) {              // not switched off by command
            s_wanted = false;
            s_stops++;
            s_stop_ms = (uint32_t)((now - s_last) / 1000);
        }
        r_out = 0;
    }
    portEXIT_CRITICAL_ISR(&s_mux);
}

void guard_start(bool drive, uint32_t ms) {
    s_ms = ms;
    esp_reset_reason_t why = esp_reset_reason();
    if (r_magic == RTC_MAGIC && why != ESP_RST_POWERON && why != ESP_RST_BROWNOUT && r_last) {
        uint64_t gap = (esp_clk_rtc_time() - r_last) / 1000;
        s_reset_gap = gap > 0xFFFFFFFEu ? 0xFFFFFFFEu : (uint32_t)gap;
        s_reset_out = r_out == 1;
        s_reset_fell = r_fell;
    }
    r_last = 0;
    r_out = 0;
    r_fell = 0;
    r_magic = RTC_MAGIC;
    s_drive = drive;
    if (!drive) return;

    mcpwm_timer_handle_t timer;
    mcpwm_oper_handle_t oper;
    ESP_ERROR_CHECK(mcpwm_new_timer(&(mcpwm_timer_config_t){
        .group_id = 0, .clk_src = MCPWM_TIMER_CLK_SRC_DEFAULT, .resolution_hz = TICK_HZ,
        .count_mode = MCPWM_TIMER_COUNT_MODE_UP, .period_ticks = TICK_HZ / 1000 * ms}, &timer));
    ESP_ERROR_CHECK(mcpwm_new_operator(&(mcpwm_operator_config_t){.group_id = 0}, &oper));
    ESP_ERROR_CHECK(mcpwm_operator_connect_timer(oper, timer));
    ESP_ERROR_CHECK(mcpwm_new_generator(oper, &(mcpwm_generator_config_t){
        .gen_gpio_num = PIN, .flags = {.io_loop_back = 1}}, &s_gen));
    ESP_ERROR_CHECK(mcpwm_generator_set_action_on_timer_event(s_gen,
        MCPWM_GEN_TIMER_EVENT_ACTION(MCPWM_TIMER_DIRECTION_UP, MCPWM_TIMER_EVENT_FULL, MCPWM_GEN_ACTION_LOW)));
    ESP_ERROR_CHECK(mcpwm_new_soft_sync_src(&(mcpwm_soft_sync_config_t){}, &s_sync));
    ESP_ERROR_CHECK(mcpwm_timer_set_phase_on_sync(timer, &(mcpwm_timer_sync_phase_config_t){
        .sync_src = s_sync, .count_value = 0, .direction = MCPWM_TIMER_DIRECTION_UP}));
    ESP_ERROR_CHECK(mcpwm_generator_set_force_level(s_gen, 0, false));
    ESP_ERROR_CHECK(mcpwm_timer_enable(timer));
    ESP_ERROR_CHECK(mcpwm_timer_start_stop(timer, MCPWM_TIMER_START_NO_STOP));

    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_set_intr_type(PIN, GPIO_INTR_NEGEDGE));
    ESP_ERROR_CHECK(gpio_isr_handler_add(PIN, fell, NULL));
}

void guard_beat(void) {
    int64_t now = esp_timer_get_time();
    if (s_drive) mcpwm_soft_sync_activate(s_sync);
    portENTER_CRITICAL(&s_mux);
    if (s_last && now - s_last <= s_ms * 1000) {
        s_run++;
    } else {
        if (s_last) s_gaps++;
        s_run = 1;
    }
    s_last = now;
    s_beats++;
    r_last = esp_clk_rtc_time();
    portEXIT_CRITICAL(&s_mux);
}

const char *guard_on(void) {
    if (!s_drive) return "ground station";
    const char *no = NULL;
    // The look at the clock and the raise are one step: nothing may come between them.
    portENTER_CRITICAL(&s_mux);
    int64_t now = esp_timer_get_time();
    if (!s_last || now - s_last > s_ms * 1000 / 2) no = "silent";
    else if (s_run < GUARD_NEED) no = "too few signs of life";
    else {
        s_wanted = true;
        r_out = 1;
        mcpwm_generator_set_force_level(s_gen, 1, false);
    }
    portEXIT_CRITICAL(&s_mux);
    return no;
}

void guard_off(void) {
    if (!s_drive) return;
    portENTER_CRITICAL(&s_mux);
    s_wanted = false;
    r_out = 0;
    portEXIT_CRITICAL(&s_mux);
    mcpwm_generator_set_force_level(s_gen, 0, false);
}

void guard_get(guard_info_t *g) {
    portENTER_CRITICAL(&s_mux);
    int64_t now = esp_timer_get_time();
    g->out = s_drive && gpio_get_level(PIN);
    g->beats = s_beats;
    g->gaps = s_gaps;
    g->stops = s_stops;
    g->stop_ms = s_stop_ms;
    g->silent_ms = s_last ? (uint32_t)((now - s_last) / 1000) : 0xFFFFFFFFu;
    g->reset_gap_ms = s_reset_gap;
    g->reset_out = s_reset_out;
    g->reset_fell = s_reset_fell;
    portEXIT_CRITICAL(&s_mux);
    g->alive = g->silent_ms < 1000;
}

void guard_halt(void) {
    esp_ipc_isr_stall_other_cpu();
    portDISABLE_INTERRUPTS();
    // No lock from here on: the other core may hold it. The watchdog ends this.
    for (bool seen = false;;) {
        if (!seen && gpio_get_level(PIN) == 0) {
            r_fell = (uint32_t)((esp_timer_get_time() - s_last) / 1000);
            seen = true;
        }
    }
}
