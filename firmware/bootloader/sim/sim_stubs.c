/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * The parts of the bootloader that the power-fail simulation (pof_sim.c)
 * leaves out. Kept apart from the bootloader's headers, whose prototypes
 * these do not repeat.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

void board_teardown(void) {}
void led_state(uint32_t state) { (void) state; }
bool button_pressed(uint32_t pin) { (void) pin; return false; } /* both buttons are the reset pin, never read as pressed */
uint32_t tud_cdc_n_write_flush(uint8_t itf) { (void) itf; return 0; }
bool tud_mounted(void) { return true; }

uint32_t pstorage_init(void) { return 0; }
uint32_t pstorage_register(void *param, void *handle) { (void) param; (void) handle; return 0; }
uint32_t app_timer_create(void const *id, int mode, void *handler) { (void) id; (void) mode; (void) handler; return 0; }
uint32_t app_timer_start(void *id, uint32_t ticks, void *context) { (void) id; (void) ticks; (void) context; return 0; }
void app_sched_execute(void) {}
uint32_t dfu_transport_serial_update_start(void) { return 0; }

/* Reached only by BLE OTA, a DFU timeout or SoftDevice events, none of which
 * a UF2 copy or a start without OTA leads to. */
#define UNREACHABLE(name) \
  void name(void) { printf("error unexpected call to %s\n", #name); fflush(stdout); _exit(2); }
UNREACHABLE(dfu_transport_serial_close)
UNREACHABLE(dfu_transport_ble_close)
UNREACHABLE(dfu_transport_ble_update_start)
UNREACHABLE(pstorage_clear)
UNREACHABLE(pstorage_store)
UNREACHABLE(pstorage_sys_event_handler)
UNREACHABLE(app_sched_event_put)
UNREACHABLE(sd_softdevice_enable)
UNREACHABLE(sd_ble_cfg_set)
UNREACHABLE(sd_ble_enable)
UNREACHABLE(sd_ble_evt_get)
UNREACHABLE(sd_evt_get)
UNREACHABLE(ble_evt_dispatch)
UNREACHABLE(tusb_hal_nrf_power_event)

/* Data that only the BLE start-up of main.c names: the SoftDevice's interrupt
 * state and the linker's start of RAM data. */
uint8_t nrf_nvic_state[64];
uint32_t __data_start__[1];
