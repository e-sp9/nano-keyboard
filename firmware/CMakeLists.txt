# Copyright (c) 2026 e-sp9
# SPDX-License-Identifier: MIT

if(CONFIG_NANO_WATCHDOG)
  zephyr_library()
  zephyr_library_sources(src/watchdog.c)
endif()

target_sources(app PRIVATE src/behavior_unshifted_tap.c)
