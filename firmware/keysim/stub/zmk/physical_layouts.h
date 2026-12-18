/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: nano has one physical layout; its positions are the keymap's.
 */
#pragma once

#include <stdint.h>

int zmk_physical_layouts_get_selected_to_stock_position_map(uint32_t const **map);
