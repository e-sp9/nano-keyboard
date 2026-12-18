/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: devices are found by name, as ZMK finds behaviors.
 */
#pragma once

#include <zephyr/devicetree.h>
#include <zephyr/kernel.h>

struct device {
    const char *name;
    const void *config;
    const void *api;
    void *data;
};

/* zephyr/device.h */
#define DEVICE_DT_NAME(node_id) DT_PROP_OR(node_id, label, DT_NODE_FULL_NAME(node_id))

void keysim_register_device(const struct device *dev, int (*init)(const struct device *));
const struct device *keysim_device(const char *name);
