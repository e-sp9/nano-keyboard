/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Battery voltage through the 2.2 MOhm / 150 kOhm divider on AIN2.
 *
 * ZMK's zmk,battery-voltage-divider samples with gain 1/6 and turns the pin
 * voltage into whole millivolts before multiplying by full/output (15.67
 * here), so the reading moves in 15-16 mV steps. This driver takes the
 * channel settings from the devicetree (gain 1 with the 0.6 V internal
 * reference: one count is 0.146 mV at the pin, 2.29 mV at the battery) and
 * rounds once, after scaling.
 */

#define DT_DRV_COMPAT e_sp9_nano_battery

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

LOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);

BUILD_ASSERT(DT_NUM_INST_STATUS_OKAY(DT_DRV_COMPAT) == 1, "one battery node");

/* ZMK's linear state of charge: 0 % at 3.45 V, 100 % at 4.20 V. */
#define EMPTY_MV 3450
#define FULL_MV  4200

struct nano_battery_config {
    struct adc_dt_spec adc;
    uint32_t output_ohms;
    uint32_t full_ohms;
};

struct nano_battery_data {
    struct adc_sequence sequence;
    int16_t raw;
    uint16_t millivolts;
    uint8_t percent;
};

/* The SAADC gains as a fraction num / den. */
static int gain_fraction(enum adc_gain gain, uint32_t *num, uint32_t *den) {
    switch (gain) {
    case ADC_GAIN_1_6:
        *num = 1, *den = 6;
        return 0;
    case ADC_GAIN_1_5:
        *num = 1, *den = 5;
        return 0;
    case ADC_GAIN_1_4:
        *num = 1, *den = 4;
        return 0;
    case ADC_GAIN_1_3:
        *num = 1, *den = 3;
        return 0;
    case ADC_GAIN_1_2:
        *num = 1, *den = 2;
        return 0;
    case ADC_GAIN_1:
        *num = 1, *den = 1;
        return 0;
    case ADC_GAIN_2:
        *num = 2, *den = 1;
        return 0;
    case ADC_GAIN_4:
        *num = 4, *den = 1;
        return 0;
    default:
        return -EINVAL;
    }
}

/* battery = raw * ref / 2^resolution / gain * full / output, rounded to the
 * nearest millivolt in one step. */
static int raw_to_battery_mv(const struct nano_battery_config *cfg, uint8_t resolution,
                             int32_t raw, uint16_t *mv) {
    uint32_t num, den;
    int rc = gain_fraction(cfg->adc.channel_cfg.gain, &num, &den);

    if (rc != 0) {
        return rc;
    }

    uint64_t const top = (uint64_t)MAX(raw, 0) * adc_ref_internal(cfg->adc.dev) * cfg->full_ohms * den;
    uint64_t const bottom = ((uint64_t)cfg->output_ohms * num) << resolution;

    *mv = (uint16_t)MIN((top + bottom / 2) / bottom, UINT16_MAX);
    return 0;
}

static uint8_t mv_to_percent(uint16_t mv) {
    if (mv <= EMPTY_MV) {
        return 0;
    }
    if (mv >= FULL_MV) {
        return 100;
    }
    return ((mv - EMPTY_MV) * 100 + (FULL_MV - EMPTY_MV) / 2) / (FULL_MV - EMPTY_MV);
}

static int nano_battery_sample_fetch(const struct device *dev, enum sensor_channel chan) {
    const struct nano_battery_config *cfg = dev->config;
    struct nano_battery_data *data = dev->data;

    if (chan != SENSOR_CHAN_ALL && chan != SENSOR_CHAN_GAUGE_VOLTAGE &&
        chan != SENSOR_CHAN_GAUGE_STATE_OF_CHARGE) {
        return -ENOTSUP;
    }

    /* Offset calibration before every read; ZMK reads once a minute, and the
     * driver runs it before START as errata 237 and 252 require. */
    data->sequence.calibrate = true;
    int rc = adc_read_dt(&cfg->adc, &data->sequence);

    if (rc != 0) {
        LOG_DBG("battery ADC read failed: %d", rc);
        return rc;
    }

    rc = raw_to_battery_mv(cfg, data->sequence.resolution, data->raw, &data->millivolts);
    if (rc != 0) {
        return rc;
    }
    data->percent = mv_to_percent(data->millivolts);
    LOG_DBG("battery raw %d => %u mV, %u %%", data->raw, data->millivolts, data->percent);
    return 0;
}

static int nano_battery_channel_get(const struct device *dev, enum sensor_channel chan,
                                    struct sensor_value *val) {
    struct nano_battery_data *data = dev->data;

    switch (chan) {
    case SENSOR_CHAN_GAUGE_VOLTAGE:
        val->val1 = data->millivolts / 1000;
        val->val2 = (data->millivolts % 1000) * 1000;
        return 0;
    case SENSOR_CHAN_GAUGE_STATE_OF_CHARGE:
        val->val1 = data->percent;
        val->val2 = 0;
        return 0;
    default:
        return -ENOTSUP;
    }
}

static const struct sensor_driver_api nano_battery_api = {
    .sample_fetch = nano_battery_sample_fetch,
    .channel_get = nano_battery_channel_get,
};

static int nano_battery_init(const struct device *dev) {
    const struct nano_battery_config *cfg = dev->config;
    struct nano_battery_data *data = dev->data;

    if (!adc_is_ready_dt(&cfg->adc)) {
        return -ENODEV;
    }

    int rc = adc_channel_setup_dt(&cfg->adc);

    if (rc != 0) {
        return rc;
    }

    rc = adc_sequence_init_dt(&cfg->adc, &data->sequence);
    data->sequence.buffer = &data->raw;
    data->sequence.buffer_size = sizeof(data->raw);
    return rc;
}

static struct nano_battery_data nano_battery_data;

static const struct nano_battery_config nano_battery_config = {
    .adc = ADC_DT_SPEC_INST_GET(0),
    .output_ohms = DT_INST_PROP(0, output_ohms),
    .full_ohms = DT_INST_PROP(0, full_ohms),
};

DEVICE_DT_INST_DEFINE(0, nano_battery_init, NULL, &nano_battery_data, &nano_battery_config,
                      POST_KERNEL, CONFIG_SENSOR_INIT_PRIORITY, &nano_battery_api);
