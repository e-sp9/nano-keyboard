/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: the kernel ZMK's keymap code sees. Time is the simulated clock of
 * keysim.c; delayed work runs when keysim.c reaches its deadline.
 */
#pragma once

#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <zephyr/types.h>
#include <zephyr/sys/util.h>

typedef struct {
    int64_t delay_ms;
} k_timeout_t;
#define K_MSEC(t) ((k_timeout_t){.delay_ms = (t)})
#define K_NO_WAIT K_MSEC(0)

struct k_work;
typedef void (*k_work_handler_t)(struct k_work *work);
struct k_work {
    k_work_handler_t handler;
};
struct k_work_delayable {
    struct k_work work;
    bool pending;
    int64_t deadline;
    uint64_t seq;
};

int64_t k_uptime_get(void);
int32_t k_msleep(int32_t ms);
void k_work_init_delayable(struct k_work_delayable *dwork, k_work_handler_t handler);
int k_work_schedule(struct k_work_delayable *dwork, k_timeout_t delay);
int k_work_reschedule(struct k_work_delayable *dwork, k_timeout_t delay);
int k_work_cancel_delayable(struct k_work_delayable *dwork);
static inline struct k_work_delayable *k_work_delayable_from_work(struct k_work *work) {
    return CONTAINER_OF(work, struct k_work_delayable, work);
}

struct k_sem {
    unsigned int count;
};
#define K_SEM_DEFINE(name, initial, limit) struct k_sem name = {.count = (initial)}
static inline int k_sem_take(struct k_sem *sem, k_timeout_t timeout) {
    if (sem->count == 0) {
        return -EBUSY;
    }
    sem->count--;
    return 0;
}
static inline void k_sem_give(struct k_sem *sem) { sem->count++; }

/* SYS_INIT functions run before the scenarios (keysim.c). */
void keysim_sys_init(int (*init)(void));
#define SYS_INIT(fn, level, prio)                                                                  \
    __attribute__((constructor)) static void _CONCAT(keysim_init_, fn)(void) {                     \
        keysim_sys_init(fn);                                                                       \
    }

typedef uintptr_t mem_addr_t;
static inline void sys_bitfield_set_bit(mem_addr_t addr, unsigned int bit) {
    ((uint32_t *)addr)[bit / 32] |= 1U << (bit % 32);
}
static inline void sys_bitfield_clear_bit(mem_addr_t addr, unsigned int bit) {
    ((uint32_t *)addr)[bit / 32] &= ~(1U << (bit % 32));
}
static inline int sys_bitfield_test_bit(mem_addr_t addr, unsigned int bit) {
    return (((uint32_t *)addr)[bit / 32] >> (bit % 32)) & 1;
}
