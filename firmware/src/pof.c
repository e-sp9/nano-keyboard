/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Closing the case opens the load switch. With no discharge circuit, VDD
 * then falls slowly, and between 1.57 V and 1.70 V the nRF52840 is specified
 * neither to run nor to reset (pcb/DESIGN.md, 電源の遮断とリセット).
 *
 * The power-fail comparator warns at CONFIG_NANO_POF_THRESHOLD_MV. On the
 * first warning this stops the radio and the SAADC, arms the key matrix as
 * the wake source and enters System OFF, so that no code runs and no flash
 * write or erase starts while VDD keeps falling. A key press or VBUS wakes
 * the board through a reset. If VDD reaches the brownout level first, the
 * next opening is a power-on reset.
 *
 * Zephyr's flash driver also refuses to write while EVENTS_POFWARN is set
 * (errata 242 workaround in soc_flash_nrf.c), which covers a write that the
 * interrupt below has not yet preempted.
 *
 * The comparator only runs while HFCLK runs (PS v1.11 5.3.1.6). An idle
 * chip notices the drop at its next wake-up, at the latest the next
 * Bluetooth connection event.
 */

#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/poweroff.h>
#include <zephyr/sys/util.h>

#include <soc.h>
#include <nrfx_power.h>
#include <hal/nrf_gpio.h>
#include <hal/nrf_gpiote.h>
#include <hal/nrf_power.h>
#include <hal/nrf_radio.h>
#include <hal/nrf_saadc.h>

LOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);

#define MATRIX DT_NODELABEL(kscan0)

BUILD_ASSERT(DT_NODE_HAS_COMPAT(MATRIX, zmk_kscan_gpio_matrix), "kscan0 must be the key matrix");
BUILD_ASSERT(DT_ENUM_HAS_VALUE(MATRIX, diode_direction, col2row),
             "the wake-up drives the columns and senses the rows");
BUILD_ASSERT(CONFIG_NANO_POF_THRESHOLD_MV % 100 == 0, "the comparator has 100 mV steps");

/* POFCON.THRESHOLD: V17 = 4 for 1.7 V, one step per 100 mV up to V28 = 15. */
#define POF_THRESHOLD ((nrf_power_pof_thr_t)((CONFIG_NANO_POF_THRESHOLD_MV - 1700) / 100 + 4))

/* GPREGRET2 survives System OFF and is cleared by power-on and brownout
 * reset. GPREGRET (the first one) belongs to the bootloader. */
#define MARK_REG      1
#define MARK_POF_OFF  0x50

#define ROW_OK(node, prop, idx)                                                                    \
    BUILD_ASSERT((DT_GPIO_FLAGS_BY_IDX(node, prop, idx) & (GPIO_ACTIVE_LOW | GPIO_PULL_DOWN)) ==   \
                 GPIO_PULL_DOWN, "rows are active high with pull-down");
#define COL_OK(node, prop, idx)                                                                    \
    BUILD_ASSERT((DT_GPIO_FLAGS_BY_IDX(node, prop, idx) & GPIO_ACTIVE_LOW) == 0,                   \
                 "columns are active high");
DT_FOREACH_PROP_ELEM(MATRIX, row_gpios, ROW_OK)
DT_FOREACH_PROP_ELEM(MATRIX, col_gpios, COL_OK)

#define PSEL(node, prop, idx) NRF_DT_GPIOS_TO_PSEL_BY_IDX(node, prop, idx),
static const uint8_t rows[] = {DT_FOREACH_PROP_ELEM(MATRIX, row_gpios, PSEL)};
static const uint8_t cols[] = {DT_FOREACH_PROP_ELEM(MATRIX, col_gpios, PSEL)};

static void wait_until(bool (*done)(void), int us) {
    while (!done() && us-- > 0) {
        k_busy_wait(1);
    }
}

static bool radio_disabled(void) {
    return nrf_radio_state_get(NRF_RADIO) == NRF_RADIO_STATE_DISABLED;
}

static bool saadc_stopped(void) { return nrf_saadc_event_check(NRF_SAADC, NRF_SAADC_EVENT_STOPPED); }

/* PS v1.11 5.3.3: EasyDMA transfers must be complete before System OFF.
 * USBD transfers are at most 64 bytes and finish within the waits below. */
static void stop_easydma(void) {
    nrf_radio_task_trigger(NRF_RADIO, NRF_RADIO_TASK_DISABLE);
    wait_until(radio_disabled, 200);

    if (nrf_saadc_enable_check(NRF_SAADC)) {
        nrf_saadc_event_clear(NRF_SAADC, NRF_SAADC_EVENT_STOPPED);
        nrf_saadc_task_trigger(NRF_SAADC, NRF_SAADC_TASK_STOP);
        wait_until(saadc_stopped, 100);
    }
}

/* col2row: drive every column high and let a pressed key pull its row up.
 * A row that is already high (a key held while closing) would wake the chip
 * at once and loop, so it is left out; the other rows still wake it. */
static void arm_matrix_wakeup(void) {
    for (int ch = 0; ch < GPIOTE_CH_NUM; ch++) {
        nrf_gpiote_te_default(NRF_GPIOTE, ch);
    }
    for (size_t i = 0; i < ARRAY_SIZE(cols); i++) {
        nrf_gpio_pin_set(cols[i]);
        nrf_gpio_cfg_output(cols[i]);
    }
    for (size_t i = 0; i < ARRAY_SIZE(rows); i++) {
        nrf_gpio_cfg_input(rows[i], NRF_GPIO_PIN_PULLDOWN);
    }
    k_busy_wait(10);
    for (size_t i = 0; i < ARRAY_SIZE(rows); i++) {
        if (nrf_gpio_pin_read(rows[i]) == 0) {
            nrf_gpio_cfg_sense_input(rows[i], NRF_GPIO_PIN_PULLDOWN, NRF_GPIO_PIN_SENSE_HIGH);
        }
    }

    /* Wake on the live DETECT signal only, not on a latch left by an earlier
     * key press. */
    uint32_t latches[GPIO_COUNT];
    nrf_gpio_port_detect_latch_set(NRF_P0, false);
    nrf_gpio_port_detect_latch_set(NRF_P1, false);
    nrf_gpio_latches_read_and_clear(0, GPIO_COUNT, latches);
}

static void pofwarn(void) {
    __disable_irq();
    nrf_power_gpregret_set(NRF_POWER, MARK_REG, MARK_POF_OFF);
    stop_easydma();
    arm_matrix_wakeup();
    sys_poweroff();
}

static uint32_t boot_reason;
static uint32_t boot_mark;

static void report_boot(void) {
    LOG_INF("nano: RESETREAS 0x%08x (OFF %d, RESETPIN %d, SREQ %d, none = power-on or brownout); "
            "%s; POF %d mV %s",
            boot_reason, !!(boot_reason & POWER_RESETREAS_OFF_Msk),
            !!(boot_reason & POWER_RESETREAS_RESETPIN_Msk),
            !!(boot_reason & POWER_RESETREAS_SREQ_Msk),
            boot_mark == MARK_POF_OFF ? "previous run ended at the power-fail warning"
                                      : "no power-fail warning recorded",
            CONFIG_NANO_POF_THRESHOLD_MV, (NRF_POWER->POFCON & 1) ? "on" : "off");
}

#if IS_ENABLED(CONFIG_ZMK_USB_LOGGING)
/* A line logged at boot is gone before a terminal opens, so the logging
 * image repeats it. */
static void report_work_handler(struct k_work *work) {
    report_boot();
    k_work_schedule(k_work_delayable_from_work(work), K_SECONDS(10));
}

static K_WORK_DELAYABLE_DEFINE(report_work, report_work_handler);

static int nano_report_init(void) {
    k_work_schedule(&report_work, K_SECONDS(5));
    return 0;
}

SYS_INIT(nano_report_init, APPLICATION, 99);
#endif

static int nano_pof_init(void) {
    boot_reason = nrf_power_resetreas_get(NRF_POWER);
    boot_mark = nrf_power_gpregret_get(NRF_POWER, MARK_REG);

    /* The bootloader reads RESETREAS.RESETPIN for its double-press check and
     * leaves clearing it to the application. */
    nrf_power_resetreas_clear(NRF_POWER, boot_reason);
    nrf_power_gpregret_set(NRF_POWER, MARK_REG, 0);

    /* Start from a fresh comparison: the event fires again at once if VDD is
     * already below the threshold (PS v1.11 5.3.1.6). */
    nrfx_power_pof_disable();
    nrf_power_event_clear(NRF_POWER, NRF_POWER_EVENT_POFWARN);

    nrfx_power_pofwarn_config_t const config = {
        .handler = pofwarn,
        .thr = POF_THRESHOLD,
    };
    nrfx_power_pof_init(&config);
    nrfx_power_pof_enable(&config);
    report_boot();
    return 0;
}

/* After the clock driver connects the POWER_CLOCK interrupt (PRE_KERNEL_1)
 * and before settings are loaded and Bluetooth starts. */
SYS_INIT(nano_pof_init, POST_KERNEL, 0);
