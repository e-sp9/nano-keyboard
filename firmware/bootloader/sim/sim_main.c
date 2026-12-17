/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * main.c as the bootloader builds it, under another name so that the
 * simulation (pof_sim.c) can start it as the chip does after a reset.
 * app_error_fault_handler() stops at a breakpoint when a debugger is attached
 * (an Arm instruction the build host cannot assemble); no debugger is
 * attached here, so the instruction goes and the handler only resets.
 */
#define main bootloader_main
#define __asm(...) ((void) 0)
#include "main.c"
