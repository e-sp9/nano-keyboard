/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Adafruit nRF52 Bootloader board definition for the nano keyboard
 * (Raytac MDBT50Q-1MV2, one board for both halves). Pins follow
 * pcb/pinmap.toml; firmware/tests check this file against it.
 */

#ifndef _NANO_H
#define _NANO_H

#define _PINNUM(port, pin) ((port) * 32 + (pin))

/* VDD and VDDH are both fed 3.3 V by the XC6206 (normal voltage mode), so
 * REG0 is bypassed and UICR.REGOUT0 is left erased. REG1 runs as DC/DC on
 * the inductor inside the module. */
#define ENABLE_DCDC_0 0
#define ENABLE_DCDC_1 1

/* STAT_LED: land only (R12 and D26 are not fitted). Active high through
 * R12 and D26 to GND. Harmless when the land is empty. */
#define LEDS_NUMBER     1
#define LED_PRIMARY_PIN _PINNUM(0, 15)
#define LED_STATE_ON    1

/* There is no DFU button. Both entries point at the reset pin, which reads
 * high whenever code runs, so neither the DFU nor the OTA combination can
 * be selected by a pin. DFU is entered by a double press of SW25, by the
 * ZMK &bootloader key (GPREGRET 0x57) or when no valid application exists.
 * Using P0.18 leaves every unused GPIO untouched. */
#define BUTTONS_NUMBER 2
#define BUTTON_1       _PINNUM(0, 18)
#define BUTTON_2       _PINNUM(0, 18)
#define BUTTON_PULL    NRF_GPIO_PIN_PULLUP

/* Power-fail comparator threshold, the same value as CONFIG_NANO_POF_THRESHOLD
 * in the ZMK firmware: POWER_POFCON_THRESHOLD_V22 = 2.2 V. */
#define NANO_POF_THRESHOLD POWER_POFCON_THRESHOLD_V22

#define BLEDIS_MANUFACTURER "e-sp9"
#define BLEDIS_MODEL        "nano"

/* pid.codes test VID/PID. Reserved for private testing: it is not unique
 * and MUST NOT be used on a device that is redistributed, sold or
 * manufactured. Apply for a pid.codes PID before sharing the board. */
#define USB_DESC_VID          0x1209
#define USB_DESC_UF2_PID      0x0001
#define USB_DESC_CDC_ONLY_PID 0x0001

#define UF2_PRODUCT_NAME "nano"
#define UF2_VOLUME_LABEL "NANOBOOT"
#define UF2_BOARD_ID     "nRF52840-nano-e-sp9"
#define UF2_INDEX_URL    "https://github.com/e-sp9/nano-keyboard"

#endif // _NANO_H
