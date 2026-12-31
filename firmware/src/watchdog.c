/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * The RP2040's internal watchdog, in place of an external supervisor.
 *
 * The feed runs on the system workqueue, where ZMK scans the matrix and runs
 * the keymap. A hang there stops the feed and the chip restarts.
 */

#include <zephyr/device.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <hardware/structs/watchdog.h>

LOG_MODULE_REGISTER(nano_watchdog, CONFIG_LOG_DEFAULT_LEVEL);

#define TIMEOUT_MS CONFIG_NANO_WATCHDOG_TIMEOUT_MS
#define FEED_MS    (TIMEOUT_MS / 4)

static const struct device *const wdt = DEVICE_DT_GET(DT_NODELABEL(wdt0));
static int channel;

static void feed(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(feed_work, feed);

static void feed(struct k_work *work)
{
	wdt_feed(wdt, channel);
	k_work_schedule(&feed_work, K_MSEC(FEED_MS));
}

/*
 * Only RUN and the core supply reset the watchdog (RP2040 datasheet, 4.7.1).
 * The software reset behind &bootloader and &sys_reset leaves it counting,
 * and it would throw the chip out of the mask ROM's USB boot mode in the
 * middle of a copy. Stop it before the boot mode is checked (PRE_KERNEL_2,
 * zephyr/soc/raspberrypi/rpi_pico/common/rom_bootloader.c).
 */
static int stop(void)
{
	hw_clear_bits(&watchdog_hw->ctrl, WATCHDOG_CTRL_ENABLE_BITS);
	return 0;
}

static int start(void)
{
	const struct wdt_timeout_cfg timeout = {
		.window = {.min = 0, .max = TIMEOUT_MS},
		.flags = WDT_FLAG_RESET_SOC,
	};

	if (!device_is_ready(wdt)) {
		return -ENODEV;
	}
	channel = wdt_install_timeout(wdt, &timeout);
	if (channel < 0) {
		LOG_ERR("watchdog timeout: %d", channel);
		return channel;
	}

	int err = wdt_setup(wdt, WDT_OPT_PAUSE_HALTED_BY_DBG);

	if (err < 0) {
		LOG_ERR("watchdog start: %d", err);
		return err;
	}
	k_work_schedule(&feed_work, K_NO_WAIT);
	return 0;
}

SYS_INIT(stop, PRE_KERNEL_1, 0);
SYS_INIT(start, APPLICATION, CONFIG_APPLICATION_INIT_PRIORITY);
