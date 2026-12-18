/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: the attributes and helpers ZMK uses from Zephyr's toolchain
 * headers, for a program on the build host.
 */
#pragma once

#define __used __attribute__((__used__))
#define __unused __attribute__((__unused__))
#define __maybe_unused __attribute__((__unused__))
#define __packed __attribute__((__packed__))
#define __aligned(x) __attribute__((__aligned__(x)))
#define __subsystem
#define __syscall
#define __printf_like(f, a) __attribute__((format(printf, f, a)))
#define __deprecated
#define ALWAYS_INLINE inline __attribute__((always_inline))
#define likely(x) __builtin_expect((bool)!!(x), true)
#define unlikely(x) __builtin_expect((bool)!!(x), false)
#define ARG_UNUSED(x) (void)(x)
#define BUILD_ASSERT(EXPR, ...) _Static_assert((EXPR), "" __VA_ARGS__)
#define Z_DECL_ALIGN(type) __aligned(__alignof(type)) type
#define _STRINGIFY(x) #x
#define STRINGIFY(s) _STRINGIFY(s)
#define _DO_CONCAT(x, y) x##y
#define _CONCAT(x, y) _DO_CONCAT(x, y)
#define FUNC_NORETURN __attribute__((__noreturn__))
#define CODE_UNREACHABLE __builtin_unreachable()
