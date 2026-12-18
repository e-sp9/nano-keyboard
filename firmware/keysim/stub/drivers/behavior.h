/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: ZMK's behavior driver API (app/include/drivers/behavior.h) without
 * the system calls. BEHAVIOR_DT_INST_DEFINE registers a device under the
 * devicetree node name, as ZMK does.
 */
#pragma once

#include <zephyr/device.h>
#include <zmk/behavior.h>

typedef int (*behavior_keymap_binding_callback_t)(struct zmk_behavior_binding *binding,
                                                  struct zmk_behavior_binding_event event);

enum behavior_locality {
    BEHAVIOR_LOCALITY_CENTRAL,
    BEHAVIOR_LOCALITY_EVENT_SOURCE,
    BEHAVIOR_LOCALITY_GLOBAL
};

struct behavior_driver_api {
    enum behavior_locality locality;
    behavior_keymap_binding_callback_t binding_convert_central_state_dependent_params;
    behavior_keymap_binding_callback_t binding_pressed;
    behavior_keymap_binding_callback_t binding_released;
};

#define BEHAVIOR_DT_INST_DEFINE(inst, init_fn, pm, data_ptr, cfg_ptr, level, prio, api_ptr)       \
    static const struct device _CONCAT(keysim_device_, inst) = {                                   \
        .name = DEVICE_DT_NAME(DT_DRV_INST(inst)),                                                 \
        .config = (cfg_ptr),                                                                       \
        .api = (api_ptr),                                                                          \
        .data = (data_ptr),                                                                        \
    };                                                                                             \
    __attribute__((constructor)) static void _CONCAT(keysim_register_, inst)(void) {               \
        keysim_register_device(&_CONCAT(keysim_device_, inst), (init_fn));                         \
    }
