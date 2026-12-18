/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: the event types and listener subscriptions in one place, in link
 * order, with the symbols ZMK's event_manager.c walks (as
 * app/include/linker/zmk-events.ld does in the firmware).
 */
SECTIONS
{
    .zmk_events : ALIGN(16)
    {
        __event_type_start = .;
        KEEP(*(".event_type"));
        __event_type_end = .;
        . = ALIGN(16);
        __event_subscriptions_start = .;
        KEEP(*(".event_subscription"));
        __event_subscriptions_end = .;
    }
}
INSERT AFTER .data;
