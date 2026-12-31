// SPDX-License-Identifier: MIT
#include "robot.h"
#include "sdkconfig.h"
#ifdef CONFIG_NERVE_ROBOT

#include <math.h>

#include "balance.h"
#include "driver/gptimer.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "guard.h"
#include "link.h"
#include "motion.h"

#define STEP_US (1000000 / BALANCE_HZ)
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static robot_info_t s_info;
static TaskHandle_t s_task;
static volatile bool s_clear;

static bool IRAM_ATTR tick(gptimer_handle_t t, const gptimer_alarm_event_data_t *e, void *arg) {
    BaseType_t woke = pdFALSE;
    vTaskNotifyGiveFromISR(s_task, &woke);
    return woke == pdTRUE;
}

static void control(void *arg) {
    static balance_t b;
    motion_t m = {0};
    // At rest at the start: the rotation sensor's own error
    float gx = 0, gz = 0;
    for (int i = 0; i < BALANCE_HZ; i++) {
        if (motion_read(&m)) gx += m.gx / BALANCE_HZ, gz += m.gz / BALANCE_HZ;
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    balance_start(&b, 0);
    b.tilt.angle = atan2f(m.ay, m.az) * 57.29578f;

    gptimer_handle_t timer;
    gptimer_config_t c = {.clk_src = GPTIMER_CLK_SRC_DEFAULT, .direction = GPTIMER_COUNT_UP, .resolution_hz = 1000000};
    gptimer_alarm_config_t a = {.alarm_count = STEP_US, .flags.auto_reload_on_alarm = true};
    ESP_ERROR_CHECK(gptimer_new_timer(&c, &timer));
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer, &(gptimer_event_callbacks_t){.on_alarm = tick}, NULL));
    ESP_ERROR_CHECK(gptimer_set_alarm_action(timer, &a));
    ESP_ERROR_CHECK(gptimer_enable(timer));
    esp_task_wdt_add(NULL);
    int64_t due = esp_timer_get_time();
    ESP_ERROR_CHECK(gptimer_start(timer));
    for (;;) {
        uint32_t n = ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        int64_t t = esp_timer_get_time();
        due += (int64_t)STEP_US * n;
        int late = (int)(t - due);
        int lost = 0;
        if (late < 0) due = t, late = 0;    // the two clocks start a little apart
        if (late >= STEP_US) due = t, lost = late / STEP_US;   // a stall: its steps are gone, count on from here
        bool read = motion_read(&m);        // else the last numbers stay; the output falls after 30 ms of that
        guard_info_t g;
        guard_get(&g);
        int speed, turn;
        link_get_wish(&speed, &turn);
        balance_in_t in = {atan2f(m.ay, m.az) * 57.29578f, m.gx - gx, -(m.gz - gz), 0, 0};
        balance_step(&b, &in, g.out, speed, turn);
        if (read) guard_beat();             // the guardian listens to this loop: if it stops, the output falls
        link_state(b.tilt.angle, b.state);
        esp_task_wdt_reset();
        uint32_t work = (uint32_t)(esp_timer_get_time() - t);
        portENTER_CRITICAL(&s_mux);
        if (s_clear) s_info = (robot_info_t){0}, s_clear = false;
        s_info.steps++;
        s_info.missed += n - 1 + lost;
        if ((uint32_t)late > s_info.late_max_us) s_info.late_max_us = late;
        s_info.late500 += late > 500;
        s_info.late1000 += late > 1000;
        s_info.late2000 += late > 2000;
        if (work > s_info.work_max_us) s_info.work_max_us = work;
        s_info.bad_reads += !read;
        s_info.angle = b.tilt.angle;
        s_info.gyro = b.tilt.rate;
        s_info.left = b.left;
        s_info.right = b.right;
        s_info.state = b.state;
        portEXIT_CRITICAL(&s_mux);
    }
}

bool robot_start(void) {
    if (!motion_start()) return false;
    return xTaskCreatePinnedToCore(control, "control", 6144, NULL, configMAX_PRIORITIES - 2, &s_task, 1) == pdPASS;
}
void robot_get(robot_info_t *r) {
    portENTER_CRITICAL(&s_mux);
    *r = s_info;
    portEXIT_CRITICAL(&s_mux);
}
void robot_clear(void) { s_clear = true; }
#endif
