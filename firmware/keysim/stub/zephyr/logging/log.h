/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: ZMK's log calls go to keysim_log, which records the hold-tap
 * decisions and stops on an error.
 */
#pragma once

void keysim_log(char level, const char *fmt, ...);
#define LOG_MODULE_DECLARE(...)
#define LOG_MODULE_REGISTER(...)
#define LOG_DBG(...) keysim_log('D', __VA_ARGS__)
#define LOG_INF(...) keysim_log('I', __VA_ARGS__)
#define LOG_WRN(...) keysim_log('W', __VA_ARGS__)
#define LOG_ERR(...) keysim_log('E', __VA_ARGS__)
