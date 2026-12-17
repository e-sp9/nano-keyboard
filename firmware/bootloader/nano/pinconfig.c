/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 */

#include "boards.h"
#include "uf2/configkeys.h"

__attribute__((used, section(".bootloaderConfig")))
const uint32_t bootloaderConfig[] =
{
  /* CF2 START */
  CFG_MAGIC0, CFG_MAGIC1,                       // magic
  5, 100,                                       // used entries, total entries

  204, 0x100000,                                // FLASH_BYTES = 0x100000
  205, 0x40000,                                 // RAM_BYTES = 0x40000
  208, (USB_DESC_VID << 16) | USB_DESC_UF2_PID, // BOOTLOADER_BOARD_ID = USB VID+PID, used for verification when updating bootloader via uf2
  209, 0xada52840,                              // UF2_FAMILY = 0xada52840
  210, 0x20,                                    // PINS_PORT_SIZE = PA_32

  0, 0, 0, 0, 0, 0, 0, 0
  /* CF2 END */
};

/* nRF52840 Product Specification v1.11, 4.8.2 and the APPROTECT register
 * table: on build codes Fxx and later the access port closes after every
 * reset unless UICR.APPROTECT holds HwDisabled and firmware writes SwDisable
 * to APPROTECT.DISABLE. The MDK in this bootloader (nrfx 2.0.0) predates
 * that, so do here what newer MDKs do in SystemInit. */
#define APPROTECT_DISABLE (*(uint32_t volatile *) 0x40000558ul)
#define UICR_APPROTECT_HW_DISABLED 0x5Aul

/* Same test as nrf52_configuration_249() in the nrfx MDK: part 0x08
 * (nRF52840) with FICR revision 0x05 or later is build code Fxx. */
static bool approtect_has_software_branch(void)
{
  uint32_t const part = *(uint32_t const volatile *) 0x10000130ul;
  uint32_t const rev  = *(uint32_t const volatile *) 0x10000134ul;
  return part == 0x08ul && rev >= 0x05ul;
}

static void nvmc_wait(void)
{
  while (NRF_NVMC->READY == NVMC_READY_READY_Busy) {}
}

void board_init2(void)
{
  /* Keep the debug port of this prototype open on both chip revisions.
   * For build code Dxx the PS documents only Disabled (0xFF) as open, so the
   * flash image leaves UICR.APPROTECT erased and only Fxx gets HwDisabled,
   * once, here. A value written on purpose (Enabled = 0x00) is kept. */
  if (approtect_has_software_branch()) {
    if (NRF_UICR->APPROTECT == 0xFFFFFFFFul) {
      NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen << NVMC_CONFIG_WEN_Pos;
      nvmc_wait();
      NRF_UICR->APPROTECT = UICR_APPROTECT_HW_DISABLED;
      nvmc_wait();
      NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Ren << NVMC_CONFIG_WEN_Pos;
      nvmc_wait();
    }
    APPROTECT_DISABLE = NRF_UICR->APPROTECT;
  }

  /* Closing the case lets VDD fall slowly through 1.57-1.70 V, where the
   * chip is neither specified to run nor to reset. With the comparator on,
   * the NVMC refuses to write while VDD is below the threshold (PS v1.11
   * 5.3.1.6), so an interrupted UF2 copy cannot write at undefined supply.
   * Errata 242 may hang the CPU instead; a later reset or power-on recovers.
   * Done after the UICR write above so that write never meets POFWARN. */
  NRF_POWER->EVENTS_POFWARN = 0;
  NRF_POWER->POFCON = (NANO_POF_THRESHOLD << POWER_POFCON_THRESHOLD_Pos) |
                      (POWER_POFCON_POF_Enabled << POWER_POFCON_POF_Pos);
}
