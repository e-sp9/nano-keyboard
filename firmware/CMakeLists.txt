# Copyright (c) 2026 e-sp9
# SPDX-License-Identifier: MIT

if(CONFIG_NANO_POF OR CONFIG_NANO_BATTERY)
  zephyr_library()
  zephyr_library_sources_ifdef(CONFIG_NANO_POF src/pof.c)
  zephyr_library_sources_ifdef(CONFIG_NANO_BATTERY src/battery.c)
endif()

# A keymap behavior: built where the keymap runs (the left half, the central),
# as ZMK builds its own behaviors (app/CMakeLists.txt).
if((NOT CONFIG_ZMK_SPLIT) OR CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
  target_sources(app PRIVATE src/behavior_unshifted_tap.c)
endif()
