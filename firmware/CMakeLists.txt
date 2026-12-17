# Copyright (c) 2026 e-sp9
# SPDX-License-Identifier: MIT

if(CONFIG_NANO_POF OR CONFIG_NANO_BATTERY)
  zephyr_library()
  zephyr_library_sources_ifdef(CONFIG_NANO_POF src/pof.c)
  zephyr_library_sources_ifdef(CONFIG_NANO_BATTERY src/battery.c)
endif()
