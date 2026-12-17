/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Power-fail warning simulation of a UF2 copy to the nano bootloader.
 *
 * The bootloader's own src/usb/uf2/ghostfat.c, src/usb/msc_uf2.c,
 * src/flash_nrf5x.c and bootloader_dfu/bootloader.c are compiled for the build
 * host and linked with this file, which stands in for the hardware they touch:
 *
 *   flash  0x8000-0x100000 mapped at the same addresses and loaded from a file.
 *          Linux maps nothing below vm.mmap_min_addr (0x8000 in the build
 *          container); sim.h answers the two reads the bootloader makes there.
 *   NVMC   nrfx_nvmc_page_erase() and nrfx_nvmc_words_write() change that
 *          memory and print one line per call.
 *   POWER  sim.h turns NRF_POWER into sim_power(), which applies the rule of
 *          PS v1.11 5.3.1.6 before every register access: while POFCON.POF is
 *          set and the supply is below the threshold, EVENTS_POFWARN is 1.
 *   MBR    sd_mbr_command() prints the command. COPY_BL copies the staged
 *          image over the bootloader and, as on the chip, does not return: the
 *          new bootloader starts, which ends the run.
 *
 * The host writes the UF2 file one 512-byte block per WRITE10 command and the
 * bootloader's write10 callbacks run as TinyUSB would call them. A step is
 * counted before each block and after each NVMC or MBR call. With --drop N the
 * supply falls below the threshold at step N and stays there. The run ends
 * when the bootloader leaves DFU mode (update complete, reset requested) or
 * when COPY_BL starts the new bootloader.
 *
 *   pof_sim <flash.bin> <file.uf2> [--drop N] [--out flash.bin] [--states]
 *
 * Output, one record per line:
 *   op <step> <erase|write|copy_bl|mbr> 0x<address> <words> <warned> <hazard>
 *      warned: EVENTS_POFWARN was 1 when the call started
 *      hazard: POF was on while the supply was below the threshold, the
 *              condition of errata 242 (the CPU may hang)
 *   state <step> <app_valid> <old_changed> <new_complete>   (with --states)
 *      what the next start would find if the power were lost before <step>
 *   end <how> steps=<n> warned_at=<step|-1> app_valid=<0|1> old_changed=<0|1>
 *       new_complete=<0|1> bootloader_changed=<0|1> bootloader_new=<0|1>
 *       staged_complete=<0|1>
 *      old_changed: the application already in flash has changed
 *      new_complete: the application blocks of the file are all in flash
 *      bootloader_new: the bootloader region holds the bootloader of the file
 *      staged_complete: COPY_BL ran with the whole staged image in place
 */

#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#include "nrf.h"
#include "nrf_error.h"
#include "nrf_mbr.h"
#include "nrfx_nvmc.h"

/* --- the bootloader functions the host side calls --------------------------- */
int32_t tud_msc_write10_cb(uint8_t lun, uint32_t lba, uint32_t offset, uint8_t *buffer, uint32_t bufsize);
void tud_msc_write10_complete_cb(uint8_t lun);
bool bootloader_app_is_valid(void);
const char *sim_update_status(void); /* sim_bootloader.c */

/* --- flash map of the nano bootloader (README.md, フラッシュの配置) --------- */
#define MAP_START      0x8000u
#define FLASH_END      0x100000u
#define PAGE           0x1000u
#define APP_START      0x26000u
#define USER_FLASH_END 0xEA000u   /* BOOTLOADER_REGION_START - DFU_APP_DATA_RESERVED */
#define BL_START       0xF4000u
#define BL_END         0xFE000u   /* BOOTLOADER_MBR_PARAMS_PAGE_ADDRESS */
#define STAGED         (USER_FLASH_END - (BL_END - BL_START)) /* BOOTLOADER_ADDR_NEW_RECIEVED */
#define FAMILY_APP     0xADA52840u
#define FAMILY_BOOT    0xD663823Cu

static uint8_t *flash = (uint8_t *) (uintptr_t) MAP_START;
static uint8_t initial[FLASH_END];   /* flash as loaded */
static uint8_t expect[FLASH_END];    /* what a complete copy of the file leaves */
static uint8_t covered[FLASH_END];   /* 1 where the file writes the application */
static uint8_t staged[FLASH_END];    /* 1 where it stages the new bootloader */
static uint32_t old_end;             /* end of the application already in flash */

/* --- supply, comparator and steps ----------------------------------------- */
static NRF_POWER_Type power;
static bool supply_low;
static long steps, drop_at = -1, warned_at = -1;
static bool print_states;

static void comparator(void)
{
  if ( supply_low && (power.POFCON & POWER_POFCON_POF_Msk) && !power.EVENTS_POFWARN )
  {
    power.EVENTS_POFWARN = 1;
    warned_at = steps;
  }
}

NRF_POWER_Type *sim_power(void)
{
  comparator();
  return &power;
}

uint32_t sim_sd_info[4] = { 0, 0x51B1E5DB, 0x26000, 0 }; /* SD_MAGIC_NUMBER */

static bool region_equal(uint8_t const *a, uint8_t const *b, uint8_t const *mask, uint32_t start, uint32_t end)
{
  for ( uint32_t i = start; i < end; i++ )
  {
    if ( (!mask || mask[i]) && a[i] != b[i] ) return false;
  }
  return true;
}

static bool old_changed(void)
{
  return !region_equal(flash - MAP_START, initial, NULL, APP_START, old_end);
}

static bool new_complete(void)
{
  return region_equal(flash - MAP_START, expect, covered, APP_START, USER_FLASH_END);
}

/* the bootloader region holds what the file stages */
static bool bootloader_new(void)
{
  uint32_t const shift = BL_END - USER_FLASH_END;
  for ( uint32_t a = STAGED; a < USER_FLASH_END; a++ )
  {
    if ( staged[a] && flash[a + shift - MAP_START] != expect[a] ) return false;
  }
  return true;
}

static void step(void)
{
  if ( print_states )
  {
    printf("state %ld %d %d %d\n", steps, bootloader_app_is_valid(), old_changed(), new_complete());
  }
  if ( steps == drop_at ) supply_low = true;
  comparator();
  steps++;
}

/* --- NVMC and MBR ------------------------------------------------------------ */
static void op(char const *kind, uint32_t address, uint32_t words)
{
  comparator();
  bool const hazard = supply_low && (power.POFCON & POWER_POFCON_POF_Msk);
  printf("op %ld %s 0x%05X %u %d %d\n", steps, kind, address, words, power.EVENTS_POFWARN ? 1 : 0, hazard);
}

static void check_flash(uint32_t address, uint32_t bytes)
{
  if ( address < MAP_START || address + bytes > FLASH_END || (address & 3) )
  {
    printf("error flash access 0x%X+0x%X\n", address, bytes);
    exit(2);
  }
}

nrfx_err_t nrfx_nvmc_page_erase(uint32_t address)
{
  check_flash(address, PAGE);
  op("erase", address, 0);
  memset((void *) (uintptr_t) address, 0xFF, PAGE);
  step();
  return NRFX_SUCCESS;
}

void nrfx_nvmc_words_write(uint32_t address, void const *src, uint32_t num_words)
{
  check_flash(address, num_words * 4);
  op("write", address, num_words);
  uint8_t *dst = (uint8_t *) (uintptr_t) address;
  uint8_t const *from = src;
  for ( uint32_t i = 0; i < num_words * 4; i++ ) dst[i] &= from[i]; /* a write only clears bits */
  step();
}

void nrfx_nvmc_word_write(uint32_t address, uint32_t value)
{
  nrfx_nvmc_words_write(address, &value, 1);
}

static jmp_buf new_bootloader;
static bool copied_bl, staged_ok;

uint32_t sd_mbr_command(sd_mbr_command_t *param)
{
  if ( param->command != SD_MBR_COMMAND_COPY_BL )
  {
    op("mbr", param->command, 0);
    step();
    return NRF_SUCCESS;
  }
  uint32_t const src = (uint32_t) (uintptr_t) param->params.copy_bl.bl_src;
  uint32_t const bytes = param->params.copy_bl.bl_len * 4;
  check_flash(src, bytes);
  op("copy_bl", src, param->params.copy_bl.bl_len);
  staged_ok = src == STAGED && bytes == BL_END - BL_START &&
              region_equal(flash - MAP_START, expect, staged, STAGED, STAGED + bytes);
  memmove(flash - MAP_START + BL_START, flash - MAP_START + src, bytes);
  copied_bl = true;
  step();
  longjmp(new_bootloader, 1);
}

/* --- the rest of the bootloader ---------------------------------------------- */
void led_state(uint32_t state) { (void) state; }

/* APP_ERROR_CHECK: the chip resets (main.c, app_error_fault_handler) */
void app_error_handler_bare(uint32_t error_code)
{
  printf("error app_error 0x%X\n", error_code);
  exit(3);
}

/* only after a DFU timeout, which a UF2 copy does not start */
uint32_t dfu_transport_serial_close(void)
{
  printf("error dfu_transport_serial_close\n");
  exit(3);
}

/* --- UF2 file --------------------------------------------------------------- */
static uint8_t *read_file(char const *path, long *size)
{
  FILE *f = fopen(path, "rb");
  if ( !f ) { perror(path); exit(2); }
  fseek(f, 0, SEEK_END);
  *size = ftell(f);
  fseek(f, 0, SEEK_SET);
  uint8_t *data = malloc(*size);
  if ( fread(data, 1, *size, f) != (size_t) *size ) { perror(path); exit(2); }
  fclose(f);
  return data;
}

static uint32_t u32(uint8_t const *p) { uint32_t v; memcpy(&v, p, 4); return v; }

/* What a complete copy leaves: application blocks at their address, bootloader
 * blocks at the staging address (ghostfat.c, write_block). */
static void plan(uint8_t const *uf2, long size)
{
  memcpy(expect, initial, FLASH_END);
  for ( long off = 0; off + 512 <= size; off += 512 )
  {
    uint8_t const *b = uf2 + off;
    uint32_t const target = u32(b + 12), bytes = u32(b + 16), family = u32(b + 28);
    for ( uint32_t i = 0; i < bytes; i++ )
    {
      uint32_t a = target + i;
      if ( family == FAMILY_APP && a >= APP_START && a < USER_FLASH_END )
      {
        expect[a] = b[32 + i];
        covered[a] = 1;
      }
      else if ( family == FAMILY_BOOT && a >= BL_START && a < BL_END )
      {
        a -= BL_END - USER_FLASH_END;
        expect[a] = b[32 + i];
        staged[a] = 1;
      }
    }
  }
}

int main(int argc, char **argv)
{
  char const *out = NULL;
  if ( argc < 3 ) { fprintf(stderr, "usage: pof_sim flash.bin file.uf2 [--drop N] [--out flash.bin] [--states]\n"); return 2; }
  for ( int i = 3; i < argc; i++ )
  {
    if ( !strcmp(argv[i], "--drop") && i + 1 < argc ) drop_at = strtol(argv[++i], NULL, 0);
    else if ( !strcmp(argv[i], "--out") && i + 1 < argc ) out = argv[++i];
    else if ( !strcmp(argv[i], "--states") ) print_states = true;
    else { fprintf(stderr, "unknown argument %s\n", argv[i]); return 2; }
  }

  if ( mmap(flash, FLASH_END - MAP_START, PROT_READ | PROT_WRITE,
            MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) != flash )
  {
    perror("mmap 0x8000");
    return 2;
  }
  long size;
  uint8_t *image = read_file(argv[1], &size);
  if ( size != FLASH_END ) { fprintf(stderr, "%s: not 1 MB\n", argv[1]); return 2; }
  memcpy(initial, image, FLASH_END);
  memcpy(flash, image + MAP_START, FLASH_END - MAP_START);
  old_end = APP_START;
  for ( uint32_t a = APP_START; a < USER_FLASH_END; a++ ) if ( initial[a] != 0xFF ) old_end = a + 1;

  uint8_t *uf2 = read_file(argv[2], &size);
  plan(uf2, size);

  /* board_init2() in pinconfig.c: clear the event, then enable POF at 2.2 V */
  power.EVENTS_POFWARN = 0;
  power.POFCON = (POWER_POFCON_THRESHOLD_V22 << POWER_POFCON_THRESHOLD_Pos) |
                 (POWER_POFCON_POF_Enabled << POWER_POFCON_POF_Pos);

  char const *how = "files-ended";
  if ( setjmp(new_bootloader) )
  {
    how = "copy_bl";
  }
  else
  {
    for ( long off = 0; off + 512 <= size; off += 512 )
    {
      step();
      tud_msc_write10_cb(0, 64 + off / 512, 0, uf2 + off, 512);
      tud_msc_write10_complete_cb(0);
      if ( strcmp(sim_update_status(), "updating") ) { how = sim_update_status(); break; }
    }
  }
  if ( print_states ) printf("state %ld %d %d %d\n", steps, bootloader_app_is_valid(), old_changed(), new_complete());

  printf("end %s steps=%ld warned_at=%ld app_valid=%d old_changed=%d new_complete=%d bootloader_changed=%d "
         "bootloader_new=%d staged_complete=%d\n",
         how, steps, warned_at, bootloader_app_is_valid(), old_changed(), new_complete(),
         !region_equal(flash - MAP_START, initial, NULL, BL_START, BL_END), bootloader_new(), copied_bl && staged_ok);

  if ( out )
  {
    memcpy(image + MAP_START, flash, FLASH_END - MAP_START);
    FILE *f = fopen(out, "wb");
    if ( !f || fwrite(image, 1, FLASH_END, f) != FLASH_END || fclose(f) ) { perror(out); return 2; }
  }
  return 0;
}
