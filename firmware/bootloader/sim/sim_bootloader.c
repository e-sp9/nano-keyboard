/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * bootloader.c as the bootloader builds it, plus what the simulation needs to
 * see from outside: the DFU state, and the settings page at its flash address
 * (the bootloader's linker script places m_boot_settings there).
 */
#include "bootloader.c"

const char *sim_update_status(void)
{
  switch ( m_update_status )
  {
    case BOOTLOADER_UPDATING: return "updating";
    case BOOTLOADER_SETTINGS_SAVING: return "saving";
    case BOOTLOADER_COMPLETE: return "complete";
    case BOOTLOADER_TIMEOUT: return "timeout";
    case BOOTLOADER_RESET: return "reset";
  }
  return "unknown";
}

void bootloader_util_settings_get(const bootloader_settings_t ** pp_bootloader_settings)
{
  *pp_bootloader_settings = (const bootloader_settings_t *) (uintptr_t) BOOTLOADER_SETTINGS_ADDRESS;
}

bool is_ota(void)
{
  return false; /* main.c: OTA only after GPREGRET 0xA8 or 0xB1, which nothing on this board writes */
}
