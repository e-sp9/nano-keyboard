/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Power-fail simulation of the nano bootloader: UF2 copies with the supply
 * falling below the threshold, and starts from a settings page that an erase
 * or a write left half done.
 *
 * The bootloader's own src/main.c, bootloader_dfu/bootloader.c,
 * dfu_single_bank.c, src/dfu_init.c, src/usb/msc_uf2.c, src/usb/uf2/ghostfat.c,
 * src/flash_nrf5x.c and crc16.c are compiled for the build host and linked
 * with this file, which stands in for the hardware they touch and for the
 * parts of the bootloader that talk to it:
 *
 *   flash   0x8000-0x100000 mapped at the same addresses and loaded from a
 *           file. Linux maps nothing below vm.mmap_min_addr (0x8000 in the
 *           build container); sim.h answers the reads the bootloader makes
 *           there. A read past the end of flash is a bus fault on the chip;
 *           here it ends the start as "fault".
 *   RAM and RAM (0x20000000-0x20040000; the double-reset word) and the
 *   others  peripherals that start-up writes (TIMER2, WDT, NVIC, SCB) are
 *           plain memory.
 *   NVMC    nrfx_nvmc_page_erase() and nrfx_nvmc_words_write() change the
 *           flash and print one line per call.
 *   POWER   sim.h turns NRF_POWER into sim_power(), which applies the rule of
 *           PS v1.11 5.3.1.6 before every register access: while POFCON.POF
 *           is set and the supply is below the threshold, EVENTS_POFWARN is 1.
 *           GPREGRET and RESETREAS tell main() how the chip started.
 *   MBR     COMPARE compares. COPY_BL copies the words over the bootloader and
 *           erases the rest of the last page (nrf_mbr.h); then the chip starts
 *           the bootloader again. COPY_SD would write below 0x8000 and ends
 *           the run.
 *   USB     usb_init() attaches. Each tud_task() hands the host's next
 *           512-byte block of the file being copied to the MSC write
 *           callbacks, as TinyUSB would. With no file left, the bootloader
 *           waits as NANOBOOT, which ends the start.
 *   reset   NVIC_SystemReset() ends the start; the chip starts again. Each
 *           start runs in its own child process, so the bootloader's
 *           variables start from their initial values as after a reset.
 *
 * pof_sim <flash.bin> copy <file.uf2> [--drop N] [--out flash.bin] [--states]
 *
 *   Start in DFU mode (GPREGRET 0x57, which the ZMK key writes) and copy the
 *   file. A step is counted before each block and after each NVMC or MBR
 *   call. With --drop N the supply falls below the threshold at step N and
 *   stays there. The run ends when the bootloader leaves DFU mode, when
 *   COPY_BL starts the new bootloader, or when the file ends.
 *
 *   op <step> <erase|write|copy_bl|copy_sd> 0x<address> <words> <warned> <hazard>
 *      warned: EVENTS_POFWARN was 1 when the call started
 *      hazard: POF was on while the supply was below the threshold, the
 *              condition of errata 242 (the CPU may hang)
 *   state <step> <app_valid> <old_changed> <new_complete>   (with --states)
 *      what the next start would find if the power were lost before <step>
 *   end <how> steps=<n> warned_at=<step|-1> app_valid=<0|1> old_changed=<0|1>
 *       new_complete=<0|1> bootloader_changed=<0|1> bootloader_new=<0|1>
 *       staged_complete=<0|1>
 *
 * pof_sim <flash.bin> start --zmk <zmk.uf2> [--update <update.uf2>]
 *         [--expect old|new] [--serial] [--or 0xADDR=0xBITS]... [--xor 0xADDR=0xBITS]...
 *         [--recover] [--ops] [--out flash.bin]
 *
 *   With --serial, first end a serial transfer of the bootloader of
 *   <update.uf2> as dfu_single_bank.c does: the image at the start of the
 *   application region, then the settings of a finished bootloader transfer.
 *   Then set (--or, as an erase cut short does) or flip (--xor) the given bits
 *   of flash, power on, and let the bootloader start until it runs the
 *   application, waits as NANOBOOT, or cannot go on. With --ops, print the
 *   NVMC and MBR calls. With --recover, then do what the user would: copy
 *   <update.uf2> while the bootloader is not the expected one (--expect),
 *   else copy <zmk.uf2> while it does not start; enter DFU mode by a double
 *   reset when ZMK runs. At most three copies, and no SWD.
 *
 *   start <n> <power-on|pin|soft> -> <outcome>
 *   copy_bl 0x<source> <words> verified=<0|1>
 *   result first=<outcome> final=<outcome> starts=<n> copies=<n> copy_bl=<n>
 *          unverified_copy_bl=<n> copy_sd=<n> half_app=<0|1>
 *          bootloader=<old|new|other> app=<zmk|other|none> goal=<0|1>
 *      outcome: app, nanoboot, copy_sd, fault, hang, bricked or reset-loop;
 *               first is how the starts ended before any copy, final after
 *      verified: the copy puts the bootloader of <update.uf2> in place
 *      half_app: ZMK started while it was neither the whole image of
 *                <zmk.uf2> nor the application flash began with
 *      goal: ZMK of <zmk.uf2> starts under the expected bootloader
 *
 * pof_sim <flash.bin> sweep <file.uf2|serial> --zmk <zmk.uf2> [--update <update.uf2>]
 *         [--expect old|new] [--random N] [--seed S] [--jobs J]
 *
 *   Copy the file once (serial: --serial above, then one start). At each
 *   erase or write of the settings page, take the flash as it was, with that
 *   page half done: each bit that the call changes has its old value or its
 *   new one, and the other bits are as they were. Start from each such page
 *   and recover as with --recover. The pages tried: every combination of the
 *   changed bits of bank_0, with the other words as before the call, and as
 *   before the call with bit 2 of bl_image_size set if the call changes it
 *   (the review's case, bank_0 0xA5 and bl_image_size 4); then N pages at
 *   random, with each changed bit taking its new value at one of five rates,
 *   half of them with bank_0 or bank_1 forced to the value that starts a swap
 *   (0xA5, 0xAA) when the call can leave it there.
 *
 *   sweep <file> first=<outcome> settings_calls=<n> copy_bl=<n> unverified_copy_bl=<n>
 *         bootloader=<old|new|other>                   (the copy itself)
 *   sweep <k> <erase|write> exhaustive=<n> pages=<n> app=<n> nanoboot=<n> copy_sd=<n>
 *         fault=<n> hang=<n> bricked=<n> reset-loop=<n> copy_bl=<n>
 *         unverified_copy_bl=<n> half_app=<n> recovered=<n> swap_values=<n>
 *      one line per call; app ... reset-loop count the pages by the first
 *      outcome; recovered: pages that reached the goal
 *      swap_values: pages with bank_0 0xA5 or bank_1 0xAA
 */

#include <setjmp.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#include "nrf.h"
#include "nrf_error.h"
#include "nrf_mbr.h"
#include "nrfx_nvmc.h"
#include "dfu_types.h"
#include "bootloader.h"

/* --- the bootloader functions this file calls -------------------------------- */
int bootloader_main(void); /* sim_main.c */
int32_t tud_msc_write10_cb(uint8_t lun, uint32_t lba, uint32_t offset, uint8_t *buffer, uint32_t bufsize);
void tud_msc_write10_complete_cb(uint8_t lun);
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
#define SETTINGS       0xFF000u
#define RECORD_WORDS   16u        /* settings, image CRC and the complement of both */
#define FAMILY_APP     0xADA52840u
#define FAMILY_BOOT    0xD663823Cu
#define RAM_START      0x20000000u
#define RAM_SIZE       0x40000u
#define DBL_RESET_MEM  0x20007F7Cu /* main.c */
#define DBL_RESET_MAGIC 0x5A1AD5u
#define GPREGRET_UF2   0x57u
#define SHARED_ADDR    0x30000000u

enum how { POWER_ON, PIN, SOFT };
static char const *const how_name[] = { "power-on", "pin", "soft" };

enum outcome { OUT_NONE, OUT_APP, OUT_NANOBOOT, OUT_RESET, OUT_COPY_BL, OUT_COPY_SD, OUT_FAULT, OUT_HANG, OUT_BRICKED,
               OUT_RESET_LOOP, OUT_COPY_ENDED, OUT_COUNT };
static char const *const outcome_name[] = { "none", "app", "nanoboot", "reset", "copy_bl", "copy_sd", "fault", "hang",
                                            "bricked", "reset-loop", "copy-ended" };

/* A file as it would leave flash: bytes and which addresses it writes. */
struct image
{
  uint8_t *data;
  uint8_t *mask;
  bool loaded;
};

/* What one start leaves for the next, and for the process that started it:
 * shared with the child process that runs the start. */
struct shared
{
  NRF_POWER_Type power;
  bool supply_low;
  long steps, drop_at, warned_at;
  bool print_states, print_ops, counting;
  /* the file the host copies */
  uint8_t const *host_file;
  long host_size, host_off;
  bool copy_mode;
  char copy_how[16];
  /* this start */
  int outcome;
  uintptr_t fault_addr;
  /* this run of starts */
  int copy_bl, unverified, copy_sd, copies, first;
  bool staged_ok, recover, half_app;
};
#define S ((struct shared *) (uintptr_t) SHARED_ADDR)

static uint8_t *initial;  /* flash as loaded */
static uint8_t *expect;   /* what a complete copy of the file leaves (copy) */
static uint8_t *covered;  /* 1 where the file writes the application */
static uint8_t *staged;   /* 1 where it stages the new bootloader */
static uint32_t old_end;  /* end of the application already in flash */
static struct image zmk, update;
static bool quiet;

static uint8_t *at(uint32_t address) { return (uint8_t *) (uintptr_t) address; }
static uint32_t u32(uint8_t const *p) { uint32_t v; memcpy(&v, p, 4); return v; }

static void *map(uintptr_t address, size_t size, bool shared)
{
  void *p = mmap((void *) address, size, PROT_READ | PROT_WRITE,
                 (shared ? MAP_SHARED : MAP_PRIVATE) | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  if ( p != (void *) address ) { perror("mmap"); exit(2); }
  return p;
}

/* Flash, RAM and the shared state are shared between a process and the
 * starts it runs. A job of a sweep moves them to memory of its own. */
static void map_chip(bool fresh)
{
  struct { uintptr_t address; size_t size; } const areas[] = {
    { MAP_START, FLASH_END - MAP_START }, { RAM_START, RAM_SIZE }, { SHARED_ADDR, sizeof(struct shared) } };
  for ( unsigned i = 0; i < 3; i++ )
  {
    void *copy = NULL;
    if ( !fresh )
    {
      copy = malloc(areas[i].size);
      memcpy(copy, (void *) areas[i].address, areas[i].size);
      munmap((void *) areas[i].address, areas[i].size);
    }
    map(areas[i].address, areas[i].size, true);
    if ( copy ) { memcpy((void *) areas[i].address, copy, areas[i].size); free(copy); }
  }
}

/* --- supply, comparator and steps ----------------------------------------- */
static void comparator(void)
{
  if ( S->supply_low && (S->power.POFCON & POWER_POFCON_POF_Msk) && !S->power.EVENTS_POFWARN )
  {
    S->power.EVENTS_POFWARN = 1;
    S->warned_at = S->steps;
  }
}

NRF_POWER_Type *sim_power(void)
{
  comparator();
  return &S->power;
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

static uint8_t *flash0(void) { return at(MAP_START) - MAP_START; } /* indexed by address */

static bool old_changed(void) { return !region_equal(flash0(), initial, NULL, APP_START, old_end); }
static bool new_complete(void) { return region_equal(flash0(), expect, covered, APP_START, USER_FLASH_END); }

/* the bootloader region holds what the file stages */
static bool bootloader_new_staged(void)
{
  uint32_t const shift = BL_END - USER_FLASH_END;
  for ( uint32_t a = STAGED; a < USER_FLASH_END; a++ )
  {
    if ( staged[a] && *at(a + shift) != expect[a] ) return false;
  }
  return true;
}

static void step(void)
{
  if ( !S->counting ) return;
  if ( S->print_states )
  {
    printf("state %ld %d %d %d\n", S->steps, bootloader_app_is_valid(), old_changed(), new_complete());
  }
  if ( S->steps == S->drop_at ) S->supply_low = true;
  comparator();
  S->steps++;
}

/* --- NVMC and MBR ------------------------------------------------------------ */
static void op(char const *kind, uint32_t address, uint32_t words)
{
  comparator();
  bool const hazard = S->supply_low && (S->power.POFCON & POWER_POFCON_POF_Msk);
  if ( S->print_ops )
  {
    printf("op %ld %s 0x%05X %u %d %d\n", S->steps, kind, address, words, S->power.EVENTS_POFWARN ? 1 : 0, hazard);
  }
}

static void check_flash(uint32_t address, uint32_t bytes)
{
  if ( address < MAP_START || address + bytes > FLASH_END || (address & 3) )
  {
    printf("error flash access 0x%X+0x%X\n", address, bytes);
    fflush(stdout);
    _exit(2);
  }
}

/* the settings page before and after each erase or write of it (sweep) */
#define MAX_SETTINGS_OPS 8
struct settings_op
{
  int erase;
  uint8_t before[RECORD_WORDS * 4];
  uint8_t after[RECORD_WORDS * 4];
  uint8_t *flash; /* the whole flash before the call */
};
static struct settings_op *settings_ops; /* shared, MAX_SETTINGS_OPS entries */
static int *settings_op_count;           /* shared */
static bool record_settings_ops;

static void settings_op_begin(uint32_t address, int erase)
{
  if ( !record_settings_ops || (address & ~(PAGE - 1)) != SETTINGS ) return;
  if ( *settings_op_count >= MAX_SETTINGS_OPS ) { printf("error too many settings operations\n"); fflush(stdout); _exit(2); }
  struct settings_op *o = &settings_ops[*settings_op_count];
  o->erase = erase;
  memcpy(o->before, at(SETTINGS), sizeof(o->before));
  memcpy(o->flash + MAP_START, at(MAP_START), FLASH_END - MAP_START);
  /* nothing past the record may change, or the sweep would not cover it */
  for ( uint32_t a = SETTINGS + sizeof(o->before); a < SETTINGS + PAGE; a++ )
  {
    if ( *at(a) != 0xFF ) { printf("error settings page used past the record at 0x%X\n", a); fflush(stdout); _exit(2); }
  }
}

static void settings_op_end(uint32_t address)
{
  if ( !record_settings_ops || (address & ~(PAGE - 1)) != SETTINGS ) return;
  memcpy(settings_ops[*settings_op_count].after, at(SETTINGS), RECORD_WORDS * 4);
  (*settings_op_count)++;
}

nrfx_err_t nrfx_nvmc_page_erase(uint32_t address)
{
  check_flash(address, PAGE);
  op("erase", address, 0);
  settings_op_begin(address, 1);
  memset(at(address), 0xFF, PAGE);
  settings_op_end(address);
  step();
  return NRFX_SUCCESS;
}

void nrfx_nvmc_words_write(uint32_t address, void const *src, uint32_t num_words)
{
  check_flash(address, num_words * 4);
  if ( address >= SETTINGS && address + num_words * 4 > SETTINGS + RECORD_WORDS * 4 && record_settings_ops )
  {
    printf("error settings record longer than %u words\n", RECORD_WORDS);
    fflush(stdout);
    _exit(2);
  }
  op("write", address, num_words);
  settings_op_begin(address, 0);
  uint8_t *dst = at(address);
  uint8_t const *from = src;
  for ( uint32_t i = 0; i < num_words * 4; i++ ) dst[i] &= from[i]; /* a write only clears bits */
  settings_op_end(address);
  step();
}

void nrfx_nvmc_word_write(uint32_t address, uint32_t value)
{
  nrfx_nvmc_words_write(address, &value, 1);
}

static sigjmp_buf start_env;
static bool in_start; /* start_env is set */

static void end_start(int outcome)
{
  siglongjmp(start_env, outcome);
}

enum { BL_OLD, BL_NEW, BL_OTHER };
static char const *const bl_name[] = { "old", "new", "other" };

/* Which bootloader the region holds, over the bytes the update writes (or
 * the whole region when there is no update): the update's (new), the one in
 * flash when the run began (old), or neither. When the two are the same, new. */
static int bootloader_state(void)
{
  uint8_t const *mask = update.loaded ? update.mask : NULL;
  if ( update.loaded && region_equal(flash0(), update.data, update.mask, BL_START, BL_END) ) return BL_NEW;
  if ( region_equal(flash0(), initial, mask, BL_START, BL_END) ) return BL_OLD;
  return BL_OTHER;
}

/* The bootloader the run should end with: the update's (--expect new) or the
 * one in flash when the run began (--expect old). */
static int expect_bl;
static bool bootloader_expected(void)
{
  if ( expect_bl == BL_NEW ) return region_equal(flash0(), update.data, update.mask, BL_START, BL_END);
  return region_equal(flash0(), initial, update.loaded ? update.mask : NULL, BL_START, BL_END);
}

/* COPY_BL: the MBR erases the bootloader pages it writes, copies the words
 * and starts the bootloader (nrf_mbr.h). It refuses a copy that reads or
 * writes outside flash. */
static uint32_t copy_bl(uint32_t src, uint32_t words)
{
  uint32_t const bytes = words * 4;
  bool const in_flash = words <= (FLASH_END - BL_START) / 4 && src < FLASH_END && bytes <= FLASH_END - src;

  op("copy_bl", src, words);
  /* verified: the copy puts the whole bootloader of the update in place */
  bool verified = update.loaded && in_flash && src >= MAP_START;
  for ( uint32_t a = BL_START; verified && a < BL_END; a++ )
  {
    if ( update.mask[a] && (a - BL_START >= bytes || *at(src + a - BL_START) != update.data[a]) ) verified = false;
  }
  S->copy_bl++;
  if ( !verified ) S->unverified++;
  if ( !quiet ) printf("copy_bl 0x%05X %u verified=%d\n", src, words, verified);
  S->staged_ok = src == STAGED && bytes == BL_END - BL_START &&
                 region_equal(flash0(), expect, staged, STAGED, STAGED + bytes);

  if ( !in_flash ) return NRF_ERROR_INVALID_LENGTH;
  if ( src < MAP_START ) end_start(OUT_BRICKED); /* the SoftDevice over the bootloader */

  uint8_t *copy = malloc(bytes ? bytes : 1);
  memcpy(copy, at(src), bytes);
  uint32_t const end = (BL_START + bytes + PAGE - 1) & ~(PAGE - 1);
  memset(at(BL_START), 0xFF, end - BL_START);
  memcpy(at(BL_START), copy, bytes);
  free(copy);
  step();
  if ( S->copy_mode ) { strcpy(S->copy_how, "copy_bl"); end_start(OUT_COPY_ENDED); }
  end_start(bootloader_state() == BL_OTHER ? OUT_BRICKED : OUT_COPY_BL);
}

static bool readable(uintptr_t a, uint32_t bytes)
{
  return a >= MAP_START && a <= FLASH_END && bytes <= FLASH_END - a;
}

uint32_t sd_mbr_command(sd_mbr_command_t *param)
{
  switch ( param->command )
  {
    case SD_MBR_COMMAND_COPY_BL:
      return copy_bl((uint32_t) (uintptr_t) param->params.copy_bl.bl_src, param->params.copy_bl.bl_len);

    case SD_MBR_COMMAND_COPY_SD:
      op("copy_sd", (uint32_t) (uintptr_t) param->params.copy_sd.src, param->params.copy_sd.len);
      S->copy_sd++;
      if ( !quiet ) printf("copy_sd 0x%05X 0x%05X %u\n", (uint32_t) (uintptr_t) param->params.copy_sd.src,
                           (uint32_t) (uintptr_t) param->params.copy_sd.dst, param->params.copy_sd.len);
      end_start(OUT_COPY_SD);

    case SD_MBR_COMMAND_COMPARE:
    {
      uintptr_t const a = (uintptr_t) param->params.compare.ptr1, b = (uintptr_t) param->params.compare.ptr2;
      uint32_t const bytes = param->params.compare.len * 4;
      if ( param->params.compare.len > FLASH_END / 4 ) end_start(OUT_FAULT);
      /* below 0x8000 is the SoftDevice, which no image in the application
       * region holds at the same place: count it as different */
      if ( !readable(a, bytes) || !readable(b, bytes) )
      {
        if ( a + bytes > FLASH_END || b + bytes > FLASH_END ) end_start(OUT_FAULT);
        return NRF_ERROR_NULL;
      }
      return memcmp((void *) a, (void *) b, bytes) ? NRF_ERROR_NULL : NRF_SUCCESS;
    }

    default: /* INIT_SD, IRQ_FORWARD_ADDRESS_SET */
      return NRF_SUCCESS;
  }
}

/* --- the rest of the bootloader ---------------------------------------------- */
void board_init(void)
{
  /* board_init2() in pinconfig.c: clear the event, then enable POF at 2.2 V */
  S->power.EVENTS_POFWARN = 0;
  S->power.POFCON = (POWER_POFCON_THRESHOLD_V22 << POWER_POFCON_THRESHOLD_Pos) |
                    (POWER_POFCON_POF_Enabled << POWER_POFCON_POF_Pos);
}

static bool usb_up;
void usb_init(bool cdc_only) { (void) cdc_only; usb_up = true; }
void usb_teardown(void) { usb_up = false; }
bool tusb_inited(void) { return usb_up; }

static struct file { uint8_t *data; long size; } zmk_file, update_file;

static void host_copies(struct file f)
{
  S->host_file = f.data;
  S->host_size = f.size;
  S->host_off = 0;
}

/* The host writes the file one 512-byte block per WRITE10 command. With no
 * file left the bootloader waits as NANOBOOT; when recovering, the user then
 * copies the bootloader update while the bootloader is not the expected one,
 * else the ZMK file. */
void tud_task(void)
{
  if ( !S->host_file || S->host_off + 512 > S->host_size )
  {
    S->host_file = NULL;
    if ( S->copy_mode ) { strcpy(S->copy_how, "files-ended"); end_start(OUT_COPY_ENDED); }
    if ( S->first == OUT_NONE ) S->first = OUT_NANOBOOT;
    if ( !S->recover || S->copies >= 3 ) end_start(OUT_NANOBOOT);
    host_copies(update.loaded && !bootloader_expected() ? update_file : zmk_file);
    S->copies++;
  }
  /* the block is sent even if the bootloader resets before it returns */
  long const off = S->host_off;
  uint8_t block[512];
  memcpy(block, S->host_file + off, 512);
  S->host_off += 512;
  step();
  tud_msc_write10_cb(0, 64 + off / 512, 0, block, 512);
  tud_msc_write10_complete_cb(0);
  if ( S->copy_mode && strcmp(sim_update_status(), "updating") )
  {
    snprintf(S->copy_how, sizeof(S->copy_how), "%s", sim_update_status());
    end_start(OUT_COPY_ENDED);
  }
}

void bootloader_util_app_start(uint32_t start_addr) { (void) start_addr; end_start(OUT_APP); }
void sim_system_reset(void) { end_start(OUT_RESET); }
uint32_t sd_softdevice_vector_table_base_set(uint32_t address) { (void) address; return NRF_SUCCESS; }
uint32_t sd_softdevice_disable(void) { return NRF_SUCCESS; }

/* APP_ERROR_CHECK: app_error_fault_handler() in main.c resets the chip */
void app_error_handler_bare(uint32_t error_code)
{
  if ( !quiet ) printf("app_error 0x%X\n", error_code);
  sim_system_reset();
}

/* --- starts --------------------------------------------------------------- */
static void fault_handler(int sig, siginfo_t *info, void *context)
{
  (void) context;
  S->fault_addr = (uintptr_t) info->si_addr;
  if ( !in_start )
  {
    static char const msg[] = "error the simulation itself faulted\n";
    if ( write(2, msg, sizeof(msg) - 1) ) {}
    _exit(3);
  }
  end_start(sig == SIGALRM ? OUT_HANG : OUT_FAULT);
}

static void reset_chip(enum how how)
{
  uint32_t const gpregret = S->power.GPREGRET;
  memset(&S->power, 0, sizeof(S->power));
  S->supply_low = false;
  usb_up = false;
  if ( how == POWER_ON )
  {
    memset(at(RAM_START), 0, RAM_SIZE);
  }
  else
  {
    S->power.GPREGRET = gpregret; /* retained over a reset (PS v1.11 5.3.7) */
    S->power.RESETREAS = how == PIN ? POWER_RESETREAS_RESETPIN_Msk : POWER_RESETREAS_SREQ_Msk;
  }
}

/* One start of the bootloader, in this process (copy) */
static int start_here(void)
{
  int r = sigsetjmp(start_env, 1);
  if ( r == 0 )
  {
    in_start = true;
    bootloader_main();
    r = OUT_RESET;
  }
  in_start = false;
  return r;
}

/* One start of the bootloader in a child process, from the initial values of
 * every variable as after a reset */
static int start_child(enum how how, int n)
{
  reset_chip(how);
  S->outcome = OUT_NONE;
  fflush(stdout);
  pid_t pid = fork();
  if ( pid < 0 ) { perror("fork"); exit(2); }
  if ( pid == 0 )
  {
    alarm(20);
    int r = start_here();
    S->outcome = r;
    fflush(stdout);
    _exit(0);
  }
  int status;
  waitpid(pid, &status, 0);
  int r = S->outcome;
  if ( !WIFEXITED(status) || WEXITSTATUS(status) ) { fprintf(stderr, "start %d ended with status 0x%x\n", n, status); exit(2); }
  if ( !quiet )
  {
    printf("start %d %s -> %s", n, how_name[how], outcome_name[r]);
    if ( r == OUT_FAULT ) printf(" at 0x%lX", (unsigned long) S->fault_addr);
    printf("\n");
  }
  return r;
}

static void install_handlers(void)
{
  static uint8_t altstack[1 << 16];
  stack_t ss = { .ss_sp = altstack, .ss_size = sizeof(altstack) };
  sigaltstack(&ss, NULL);
  struct sigaction sa = { .sa_sigaction = fault_handler, .sa_flags = SA_SIGINFO | SA_ONSTACK | SA_NODEFER };
  sigaction(SIGSEGV, &sa, NULL);
  sigaction(SIGBUS, &sa, NULL);
  sigaction(SIGALRM, &sa, NULL);
}

/* --- files ---------------------------------------------------------------- */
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

static struct file load(char const *path)
{
  struct file f;
  f.data = read_file(path, &f.size);
  return f;
}

/* The bytes a UF2 file writes, at their address (the bootloader at its own
 * address, not where it is staged). */
static void load_image(struct image *img, struct file f, uint32_t family, uint32_t lo, uint32_t hi)
{
  img->data = calloc(FLASH_END, 1);
  img->mask = calloc(FLASH_END, 1);
  for ( long off = 0; off + 512 <= f.size; off += 512 )
  {
    uint8_t const *b = f.data + off;
    uint32_t const target = u32(b + 12), bytes = u32(b + 16);
    if ( u32(b + 28) != family ) continue;
    for ( uint32_t i = 0; i < bytes; i++ )
    {
      if ( target + i >= lo && target + i < hi )
      {
        img->data[target + i] = b[32 + i];
        img->mask[target + i] = 1;
      }
    }
  }
  img->loaded = true;
}

static bool is_update(struct file f)
{
  return f.size >= 512 && u32(f.data + 28) == FAMILY_BOOT;
}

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

/* --- copy: one UF2 copy, step by step --------------------------------------- */
static int cmd_copy(struct file uf2, long drop, char const *out, bool states)
{
  plan(uf2.data, uf2.size);
  S->print_ops = true;
  S->print_states = states;
  S->counting = true;
  S->drop_at = drop;
  S->warned_at = -1;
  S->copy_mode = true;
  S->host_file = uf2.data;
  S->host_size = uf2.size;
  S->host_off = 0;
  strcpy(S->copy_how, "files-ended");

  /* DFU mode from the ZMK key: GPREGRET 0x57, then a soft reset */
  reset_chip(POWER_ON);
  S->power.GPREGRET = GPREGRET_UF2;
  reset_chip(SOFT);
  int r = start_here();
  if ( r != OUT_COPY_ENDED )
  {
    printf("error the copy ended in %s\n", outcome_name[r]);
    return 2;
  }
  if ( states ) printf("state %ld %d %d %d\n", S->steps, bootloader_app_is_valid(), old_changed(), new_complete());
  printf("end %s steps=%ld warned_at=%ld app_valid=%d old_changed=%d new_complete=%d bootloader_changed=%d "
         "bootloader_new=%d staged_complete=%d\n",
         S->copy_how, S->steps, S->warned_at, bootloader_app_is_valid(), old_changed(), new_complete(),
         !region_equal(flash0(), initial, NULL, BL_START, BL_END), bootloader_new_staged(),
         !strcmp(S->copy_how, "copy_bl") && S->staged_ok);

  if ( out )
  {
    uint8_t *image = malloc(FLASH_END);
    memcpy(image, initial, MAP_START);
    memcpy(image + MAP_START, at(MAP_START), FLASH_END - MAP_START);
    FILE *f = fopen(out, "wb");
    if ( !f || fwrite(image, 1, FLASH_END, f) != FLASH_END || fclose(f) ) { perror(out); return 2; }
    free(image);
  }
  return 0;
}

/* --- start: power on, and recover the way the user would ------------------------ */
struct result
{
  int first, outcome, starts, copies;
  int copy_bl, unverified, copy_sd;
  int bootloader;
  int app;     /* 0 none, 1 zmk, 2 other */
  bool goal;
  bool half_app;
};


/* zmk: the application region holds the whole ZMK image */
static int app_state(void)
{
  return region_equal(flash0(), zmk.data, zmk.mask, APP_START, USER_FLASH_END) ? 1 : 2;
}

/* Start until the bootloader runs the application or waits as NANOBOOT, or
 * the run cannot go on. A reset or an MBR copy starts it again. */
static int run_starts(enum how how, struct result *res)
{
  for ( int n = 0; n < 8; n++ )
  {
    int const r = start_child(how, res->starts++);
    if ( r == OUT_RESET || r == OUT_COPY_BL ) { how = SOFT; continue; }
    return r;
  }
  return OUT_RESET_LOOP;
}

static void finish(struct result *res, int r)
{
  res->outcome = r;
  res->copy_bl = S->copy_bl;
  res->unverified = S->unverified;
  res->copy_sd = S->copy_sd;
  res->bootloader = bootloader_state();
  res->app = r == OUT_APP ? app_state() : 0;
  if ( r == OUT_APP && res->app != 1 && !region_equal(flash0(), initial, NULL, APP_START, USER_FLASH_END) )
  {
    S->half_app = true; /* neither the ZMK image nor the application before */
  }
  res->goal = r == OUT_APP && res->app == 1 && bootloader_expected();
}

/* Start from power-on. With recover, the user copies files while the
 * bootloader waits (tud_task), and enters DFU mode by a double reset while ZMK
 * runs without being the goal. */
static void run(bool recover, struct result *res)
{
  memset(res, 0, sizeof(*res));
  S->copy_bl = S->unverified = S->copy_sd = S->copies = 0;
  S->first = OUT_NONE;
  S->recover = recover;
  S->half_app = false;
  S->host_file = NULL;
  enum how how = POWER_ON;
  for ( ;; )
  {
    int const r = run_starts(how, res);
    if ( S->first == OUT_NONE ) S->first = r;
    finish(res, r);
    if ( !recover || res->goal || r != OUT_APP || S->copies >= 3 ) break;
    /* the second press of a double reset finds the magic of the first */
    *(volatile uint32_t *) (uintptr_t) DBL_RESET_MEM = DBL_RESET_MAGIC;
    how = PIN;
  }
  res->first = S->first;
  res->copies = S->copies;
  res->half_app = S->half_app;
}

static void print_result(struct result const *res)
{
  static char const *const app_name[] = { "none", "zmk", "other" };
  printf("result first=%s final=%s starts=%d copies=%d copy_bl=%d unverified_copy_bl=%d copy_sd=%d half_app=%d "
         "bootloader=%s app=%s goal=%d\n",
         outcome_name[res->first], outcome_name[res->outcome], res->starts, res->copies, res->copy_bl, res->unverified,
         res->copy_sd, res->half_app, bl_name[res->bootloader], app_name[res->app], res->goal);
}

/* The end of a serial transfer of a bootloader (dfu_single_bank.c): prepare
 * erases bank 0 and the settings mark it erased; the image arrives at the
 * start of bank 0; activate stores the settings of a finished bootloader
 * transfer. Runs in a child process, like a start. */
static void serial_bootloader(void)
{
  fflush(stdout);
  pid_t pid = fork();
  if ( pid == 0 )
  {
    uint32_t end = BL_START;
    for ( uint32_t a = BL_START; a < BL_END; a++ ) if ( update.mask[a] ) end = a + 1;
    uint32_t const size = (end - BL_START + 3) & ~3u;
    dfu_update_status_t status = { .status_code = DFU_BANK_0_ERASED };
    bootloader_dfu_update_process(status);
    for ( uint32_t a = APP_START; a < USER_FLASH_END; a += PAGE ) nrfx_nvmc_page_erase(a);
    uint8_t *image = malloc(size);
    memset(image, 0xFF, size);
    for ( uint32_t a = BL_START; a < end; a++ ) if ( update.mask[a] ) image[a - BL_START] = update.data[a];
    nrfx_nvmc_words_write(APP_START, image, size / 4);
    dfu_update_status_t done = { .status_code = DFU_UPDATE_BOOT_COMPLETE, .bl_size = size };
    bootloader_dfu_update_process(done);
    fflush(stdout);
    _exit(0);
  }
  int status;
  waitpid(pid, &status, 0);
  if ( !WIFEXITED(status) || WEXITSTATUS(status) ) { fprintf(stderr, "serial transfer failed\n"); exit(2); }
}

/* --- sweep: starts from half-done settings pages ------------------------------- */
static uint64_t rng_state;
static uint64_t rng(void)
{
  rng_state ^= rng_state << 13;
  rng_state ^= rng_state >> 7;
  rng_state ^= rng_state << 17;
  return rng_state;
}

/* a halfword of the record can hold v: the bits the call leaves alone match */
static bool reachable(uint8_t const *before, uint8_t const *diff, unsigned offset, uint16_t v)
{
  uint16_t const b = before[offset] | before[offset + 1] << 8;
  uint16_t const d = diff[offset] | diff[offset + 1] << 8;
  return ((b ^ v) & ~d) == 0;
}

static void set16(uint8_t *page, unsigned offset, uint16_t v)
{
  page[offset] = v & 0xFF;
  page[offset + 1] = v >> 8;
}

struct tally
{
  long pages, outcome[OUT_COUNT], copy_bl, unverified, half_app, recovered, swap_values;
};

static void try_page(uint8_t const *page, struct settings_op const *o, struct tally *t)
{
  memcpy(at(MAP_START), o->flash + MAP_START, FLASH_END - MAP_START); /* RAM and POWER start over at power-on */
  memcpy(at(SETTINGS), page, RECORD_WORDS * 4);
  struct result res;
  run(true, &res);
  t->pages++;
  t->outcome[res.first]++;
  t->copy_bl += res.copy_bl;
  t->unverified += res.unverified;
  t->half_app += res.half_app;
  t->recovered += res.goal;
  uint16_t const bank_0 = page[0] | page[1] << 8, bank_1 = page[4] | page[5] << 8;
  t->swap_values += bank_0 == BANK_VALID_SD || bank_1 == BANK_VALID_BOOT;
}

/* page number i of call o: the exhaustive part, then the random part */
static void make_page(struct settings_op const *o, uint8_t const *diff, long i, long exhaustive_count,
                      unsigned bank0_bits[], int nbits, int patterns, uint8_t *page)
{
  memcpy(page, o->before, RECORD_WORDS * 4);
  if ( i < exhaustive_count )
  {
    long const combo = i % (1L << nbits);
    int const pattern = (int) (i >> nbits);
    for ( int k = 0; k < nbits; k++ )
    {
      if ( combo >> k & 1 ) page[bank0_bits[k] / 8] ^= 1 << (bank0_bits[k] % 8);
    }
    if ( pattern == 1 && patterns > 1 ) page[0x10] |= 0x04; /* bl_image_size 4: the review's case */
    return;
  }
  /* random: one of five rates; half the pages put a swap value in place */
  static unsigned const rates[] = { 2, 8, 32, 56, 62 }; /* out of 64 */
  unsigned const rate = rates[rng() % 5];
  for ( unsigned b = 0; b < RECORD_WORDS * 32; b++ )
  {
    if ( (diff[b / 8] >> (b % 8) & 1) && rng() % 64 < rate ) page[b / 8] ^= 1 << (b % 8);
  }
  if ( rng() & 1 )
  {
    if ( reachable(o->before, diff, 0, BANK_VALID_SD) ) set16(page, 0, BANK_VALID_SD);
    else if ( reachable(o->before, diff, 4, BANK_VALID_BOOT) ) set16(page, 4, BANK_VALID_BOOT);
  }
}

static int cmd_sweep(char const *what, long random_pages, uint64_t seed, int jobs)
{
  /* the calls of one copy (or serial transfer and start), recorded in a child */
  settings_ops = mmap(NULL, sizeof(struct settings_op) * MAX_SETTINGS_OPS + sizeof(int), PROT_READ | PROT_WRITE,
                      MAP_SHARED | MAP_ANONYMOUS, -1, 0);
  settings_op_count = (int *) (settings_ops + MAX_SETTINGS_OPS);
  for ( int k = 0; k < MAX_SETTINGS_OPS; k++ )
  {
    settings_ops[k].flash = mmap(NULL, FLASH_END, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    memcpy(settings_ops[k].flash, initial, MAP_START);
  }
  record_settings_ops = true;
  quiet = true;
  struct result first;
  if ( !strcmp(what, "serial") )
  {
    serial_bootloader();
    run(false, &first);
  }
  else
  {
    struct file f = load(what);
    memset(&first, 0, sizeof(first));
    S->copy_bl = S->unverified = S->copy_sd = S->copies = 0;
    S->recover = false;
    host_copies(f);
    /* DFU mode from the ZMK key: GPREGRET 0x57, then a soft reset */
    S->power.GPREGRET = GPREGRET_UF2;
    int r = run_starts(SOFT, &first);
    finish(&first, r);
    first.first = r;
  }
  record_settings_ops = false;
  printf("sweep %s first=%s settings_calls=%d copy_bl=%d unverified_copy_bl=%d bootloader=%s\n",
         strrchr(what, '/') ? strrchr(what, '/') + 1 : what,
         outcome_name[first.outcome], *settings_op_count, first.copy_bl, first.unverified, bl_name[first.bootloader]);

  for ( int k = 0; k < *settings_op_count; k++ )
  {
    struct settings_op const *o = &settings_ops[k];
    uint8_t diff[RECORD_WORDS * 4];
    for ( unsigned i = 0; i < sizeof(diff); i++ ) diff[i] = o->before[i] ^ o->after[i];
    unsigned bank0_bits[16];
    int nbits = 0;
    for ( unsigned b = 0; b < 16; b++ ) if ( diff[b / 8] >> (b % 8) & 1 ) bank0_bits[nbits++] = b;
    int const patterns = (diff[0x10] & 0x04) ? 2 : 1;
    long const exhaustive_count = (1L << nbits) * patterns;
    long const total = exhaustive_count + random_pages;

    int pipes[64][2];
    for ( int j = 0; j < jobs; j++ )
    {
      if ( pipe(pipes[j]) ) { perror("pipe"); return 2; }
      fflush(stdout);
      pid_t pid = fork();
      if ( pid == 0 )
      {
        map_chip(false); /* flash, RAM and POWER of this job only */
        struct tally t = { 0 };
        uint8_t page[RECORD_WORDS * 4];
        rng_state = seed * 0x9E3779B97F4A7C15ull + (uint64_t) k * 0x100000001B3ull + 1;
        for ( long i = 0; i < total; i++ )
        {
          make_page(o, diff, i, exhaustive_count, bank0_bits, nbits, patterns, page); /* same rng sequence in every job */
          if ( i % jobs == j ) try_page(page, o, &t);
        }
        if ( write(pipes[j][1], &t, sizeof(t)) != sizeof(t) ) _exit(2);
        _exit(0);
      }
      close(pipes[j][1]);
    }
    struct tally sum = { 0 };
    for ( int j = 0; j < jobs; j++ )
    {
      struct tally t;
      if ( read(pipes[j][0], &t, sizeof(t)) != sizeof(t) ) { fprintf(stderr, "job %d failed\n", j); return 2; }
      close(pipes[j][0]);
      sum.pages += t.pages;
      for ( int x = 0; x < OUT_COUNT; x++ ) sum.outcome[x] += t.outcome[x];
      sum.copy_bl += t.copy_bl;
      sum.unverified += t.unverified;
      sum.half_app += t.half_app;
      sum.recovered += t.recovered;
      sum.swap_values += t.swap_values;
    }
    for ( int j = 0; j < jobs; j++ )
    {
      int status;
      wait(&status);
      if ( !WIFEXITED(status) || WEXITSTATUS(status) ) { fprintf(stderr, "a job failed\n"); return 2; }
    }
    printf("sweep %d %s exhaustive=%ld pages=%ld", k, o->erase ? "erase" : "write", exhaustive_count, sum.pages);
    for ( int x = OUT_APP; x < OUT_COUNT; x++ )
    {
      if ( x == OUT_RESET || x == OUT_COPY_BL || x == OUT_COPY_ENDED ) continue;
      printf(" %s=%ld", outcome_name[x], sum.outcome[x]);
    }
    printf(" copy_bl=%ld unverified_copy_bl=%ld half_app=%ld recovered=%ld swap_values=%ld\n", sum.copy_bl,
           sum.unverified, sum.half_app, sum.recovered, sum.swap_values);
  }
  return 0;
}

/* --- main ------------------------------------------------------------------- */
static void usage(void)
{
  fprintf(stderr, "usage: pof_sim <flash.bin> copy <file.uf2> [--drop N] [--out flash.bin] [--states]\n"
                  "       pof_sim <flash.bin> start --zmk <zmk.uf2> [--update <update.uf2>] [--expect old|new]\n"
                  "               [--serial] [--or|--xor 0xADDR=0xBITS]... [--recover] [--ops] [--out flash.bin]\n"
                  "       pof_sim <flash.bin> sweep <file.uf2|serial> --zmk <zmk.uf2> [--update <update.uf2>]\n"
                  "               [--expect old|new] [--random N] [--seed S] [--jobs J]\n");
  exit(2);
}

int main(int argc, char **argv)
{
  if ( argc < 3 ) usage();
  setvbuf(stdout, NULL, _IOLBF, 0);
  map_chip(true);
  map(0x40000000u, 0x30000, false);  /* peripherals */
  map(0xE000E000u, 0x1000, false);   /* NVIC, SCB */
  install_handlers();

  initial = calloc(FLASH_END, 1);
  expect = calloc(FLASH_END, 1);
  covered = calloc(FLASH_END, 1);
  staged = calloc(FLASH_END, 1);
  long size;
  uint8_t *image = read_file(argv[1], &size);
  if ( size != FLASH_END ) { fprintf(stderr, "%s: not 1 MB\n", argv[1]); return 2; }
  memcpy(initial, image, FLASH_END);
  memcpy(at(MAP_START), image + MAP_START, FLASH_END - MAP_START);
  old_end = APP_START;
  for ( uint32_t a = APP_START; a < USER_FLASH_END; a++ ) if ( initial[a] != 0xFF ) old_end = a + 1;
  S->drop_at = -1;
  S->warned_at = -1;

  char const *cmd = argv[2];
  if ( !strcmp(cmd, "copy") )
  {
    if ( argc < 4 ) usage();
    struct file uf2 = load(argv[3]);
    long drop = -1;
    char const *out = NULL;
    bool states = false;
    for ( int i = 4; i < argc; i++ )
    {
      if ( !strcmp(argv[i], "--drop") && i + 1 < argc ) drop = strtol(argv[++i], NULL, 0);
      else if ( !strcmp(argv[i], "--out") && i + 1 < argc ) out = argv[++i];
      else if ( !strcmp(argv[i], "--states") ) states = true;
      else usage();
    }
    if ( is_update(uf2) ) load_image(&update, uf2, FAMILY_BOOT, BL_START, BL_END);
    return cmd_copy(uf2, drop, out, states);
  }

  char const *what = NULL, *out = NULL;
  bool serial = false, recover = false;
  long random_pages = 0;
  uint64_t seed = 1;
  struct { uint32_t address; uint8_t bits; bool xor; } changes[16];
  int nchanges = 0;
  int jobs = 1;
  int i = 3;
  if ( !strcmp(cmd, "sweep") )
  {
    if ( argc < 4 ) usage();
    what = argv[i++];
  }
  else if ( strcmp(cmd, "start") ) usage();
  for ( ; i < argc; i++ )
  {
    if ( !strcmp(argv[i], "--zmk") && i + 1 < argc ) zmk_file = load(argv[++i]);
    else if ( !strcmp(argv[i], "--update") && i + 1 < argc ) update_file = load(argv[++i]);
    else if ( !strcmp(argv[i], "--expect") && i + 1 < argc ) expect_bl = !strcmp(argv[++i], "new") ? BL_NEW : BL_OLD;
    else if ( (!strcmp(argv[i], "--or") || !strcmp(argv[i], "--xor")) && i + 1 < argc && nchanges < 16 )
    {
      char *eq;
      changes[nchanges].xor = argv[i][2] == 'x';
      changes[nchanges].address = strtoul(argv[++i], &eq, 0);
      if ( *eq != '=' || changes[nchanges].address < MAP_START || changes[nchanges].address >= FLASH_END ) usage();
      changes[nchanges++].bits = (uint8_t) strtoul(eq + 1, NULL, 0);
    }
    else if ( !strcmp(argv[i], "--serial") ) serial = true;
    else if ( !strcmp(argv[i], "--ops") ) S->print_ops = true;
    else if ( !strcmp(argv[i], "--recover") ) recover = true;
    else if ( !strcmp(argv[i], "--out") && i + 1 < argc ) out = argv[++i];
    else if ( !strcmp(argv[i], "--random") && i + 1 < argc ) random_pages = strtol(argv[++i], NULL, 0);
    else if ( !strcmp(argv[i], "--seed") && i + 1 < argc ) seed = strtoull(argv[++i], NULL, 0);
    else if ( !strcmp(argv[i], "--jobs") && i + 1 < argc ) jobs = (int) strtol(argv[++i], NULL, 0);
    else usage();
  }
  if ( !zmk_file.data || jobs < 1 || jobs > 64 ) usage();
  load_image(&zmk, zmk_file, FAMILY_APP, APP_START, USER_FLASH_END);
  if ( update_file.data ) load_image(&update, update_file, FAMILY_BOOT, BL_START, BL_END);
  if ( (serial || expect_bl == BL_NEW) && !update.loaded ) usage();

  if ( what ) return cmd_sweep(what, random_pages, seed, jobs);

  if ( serial ) serial_bootloader();
  for ( int c = 0; c < nchanges; c++ )
  {
    if ( changes[c].xor ) *at(changes[c].address) ^= changes[c].bits;
    else *at(changes[c].address) |= changes[c].bits;
  }
  struct result res;
  run(recover, &res);
  print_result(&res);
  if ( out )
  {
    memcpy(image + MAP_START, at(MAP_START), FLASH_END - MAP_START);
    FILE *f = fopen(out, "wb");
    if ( !f || fwrite(image, 1, FLASH_END, f) != FLASH_END || fclose(f) ) { perror(out); return 2; }
  }
  return 0;
}
