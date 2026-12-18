/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: a report "sent" to the host is written to the trace (keysim.c).
 */
#pragma once

#include <stdint.h>

int zmk_endpoint_send_report(uint16_t usage_page);
