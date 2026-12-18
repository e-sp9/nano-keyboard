/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: the sensor types ZMK's headers name. nano has no sensors.
 */
#pragma once

#include <stdint.h>

struct sensor_value {
    int32_t val1;
    int32_t val2;
};
enum sensor_channel { SENSOR_CHAN_ALL };
