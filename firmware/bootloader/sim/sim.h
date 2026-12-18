/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Force-included (gcc -include) into every bootloader source that the
 * power-fail simulation compiles for the build host. See pof_sim.c.
 */
#ifndef NANO_SIM_H
#define NANO_SIM_H

#include <stdint.h>
#include "nrf.h"
#include "nrf_sdm.h"
#include "nrfx.h"

/* Every access to a POWER register goes through the simulated comparator
 * first, so EVENTS_POFWARN reads as the hardware would set it. */
NRF_POWER_Type *sim_power(void);
#undef NRF_POWER
#define NRF_POWER (sim_power())

/* Flash below 0x8000 (the MBR and the SoftDevice information structure) is not
 * mapped. The bootloader reads there only to learn that a SoftDevice is present
 * and where it ends; answer from the S140 6.1.1 values instead. */
extern uint32_t sim_sd_info[];
#undef SOFTDEVICE_INFO_STRUCT_ADDRESS
#define SOFTDEVICE_INFO_STRUCT_ADDRESS ((uintptr_t) sim_sd_info)
#undef SD_SIZE_GET
#define SD_SIZE_GET(baseaddr) ((uint32_t) 0x26000)

/* The chip resets: the simulation starts the bootloader again. */
void sim_system_reset(void) __attribute__((noreturn));
#define NVIC_SystemReset sim_system_reset

/* No time passes in the simulation: the double-reset window and the 100 ms
 * before a SoftDevice or bootloader swap. */
#undef NRFX_DELAY_MS
#define NRFX_DELAY_MS(ms) ((void) (ms))

#endif
