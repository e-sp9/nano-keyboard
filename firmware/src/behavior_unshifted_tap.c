/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * &unshifted_tap KEY: on press, send KEY down and up with the Shift keys the
 * keyboard holds left out of both reports, then send the held Shift again.
 * The release does nothing.
 *
 * The US-on-JIS layers use it for the three characters a JIS host types
 * without Shift that a US host types with it: @ (LBKT), ^ (EQUAL) and :
 * (SQT), as the second binding of a mod-morph on Shift
 * (firmware/keymap/gen_keymap.py).
 *
 * ZMK's mod-morph masks the modifiers until the key is released, and the
 * mask in hid.c is one global value, so a key pressed before that release
 * also lost Shift (Shift+2 then [ before 2 was released typed @[ in place of
 * @{). Here the mask is set and cleared inside the press, so nothing that
 * comes after it sees the mask.
 */

#define DT_DRV_COMPAT e_sp9_behavior_unshifted_tap

#include <zephyr/device.h>
#include <drivers/behavior.h>

#include <dt-bindings/zmk/hid_usage_pages.h>
#include <dt-bindings/zmk/modifiers.h>
#include <zmk/behavior.h>
#include <zmk/endpoints.h>
#include <zmk/events/keycode_state_changed.h>
#include <zmk/hid.h>

#if DT_HAS_COMPAT_STATUS_OKAY(DT_DRV_COMPAT)

static int on_unshifted_tap_pressed(struct zmk_behavior_binding *binding,
                                    struct zmk_behavior_binding_event event) {
    zmk_hid_masked_modifiers_set(MOD_LSFT | MOD_RSFT);
    int err = raise_zmk_keycode_state_changed_from_encoded(binding->param1, true, event.timestamp);
    if (err >= 0) {
        err = raise_zmk_keycode_state_changed_from_encoded(binding->param1, false,
                                                           event.timestamp);
    }
    /* The host saw the Shifts go up with the key. Send them down again when
     * they are still held, so a click or the next key sees them; like
     * hid_listener.c, a report that cannot be sent is not an error here. */
    if (zmk_hid_masked_modifiers_clear() > 0) {
        zmk_endpoint_send_report(HID_USAGE_KEY);
    }
    return err < 0 ? err : ZMK_BEHAVIOR_OPAQUE;
}

static int on_unshifted_tap_released(struct zmk_behavior_binding *binding,
                                     struct zmk_behavior_binding_event event) {
    return ZMK_BEHAVIOR_OPAQUE;
}

static const struct behavior_driver_api behavior_unshifted_tap_driver_api = {
    .binding_pressed = on_unshifted_tap_pressed,
    .binding_released = on_unshifted_tap_released,
};

#define UT_INST(n)                                                                                 \
    BEHAVIOR_DT_INST_DEFINE(n, NULL, NULL, NULL, NULL, POST_KERNEL,                                \
                            CONFIG_KERNEL_INIT_PRIORITY_DEFAULT,                                   \
                            &behavior_unshifted_tap_driver_api);

DT_INST_FOREACH_STATUS_OKAY(UT_INST)

#endif
