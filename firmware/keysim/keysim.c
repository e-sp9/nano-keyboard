/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * keysim: runs key scenarios through ZMK's own keymap code on the build host
 * and prints what happens. build-keysim.sh compiles the pinned ZMK sources
 * unchanged (the keymap, hold-tap, combos, conditional layers, mod-morph,
 * key press, layers, hid.c and hid_listener.c) and firmware/src/
 * behavior_unshifted_tap.c, with the devicetree and Kconfig of the nano_left
 * build. This file stands in for the kernel: a simulated clock, delayed work
 * that runs at its deadline, and the host end of the reports.
 *
 *   keysim <scenarios.txt>
 *
 * Each scenario runs in a child process, so ZMK's state starts as at boot.
 * The first line names the listeners in the order ZMK calls them. Then, for
 * each scenario, the trace in the format tests/zmk_model.py writes, line for
 * line:
 *
 *   <ms> state layers=... (see below)  where scenarios.txt says trace
 *   <ms> press|release <position>      a key switch, from scenarios.txt
 *   <ms> invoke <behavior> <p1> <p2> down|up
 *   <ms> decide <position> <status>    a hold-tap decision (its LOG_DBG)
 *   <ms> layer <n> on|off [locking]    keymap.c changed the layer state
 *   <ms> report 07 mods=<m> <6 keys>   a keyboard report to the host
 *   <ms> report 0c <6 usages>          a consumer report to the host
 *   <ms> error <text>                  a LOG_ERR of ZMK; the scenario fails
 *   <ms> state layers=<l> locks=<k> mods=<m> explicit=<e> keys=<6 keys>
 */

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

#include <drivers/behavior.h>
#include <zephyr/device.h>
#include <zephyr/kernel.h>
#include <zmk/behavior.h>
#include <zmk/events/position_state_changed.h>
#include <zmk/hid.h>
#include <zmk/keymap.h>
#include <zmk/matrix.h>

/* --- kernel ---------------------------------------------------------------- */

static int64_t now;
static bool tracing;
static uint64_t work_seq;
static struct k_work_delayable *works[64];
static int n_works;
static int errors;

int64_t k_uptime_get(void) { return now; }

/* The keymap's work runs on one queue: sleeping moves the clock, and no
 * other work runs meanwhile. */
int32_t k_msleep(int32_t ms) {
    now += ms;
    return 0;
}

void k_work_init_delayable(struct k_work_delayable *dwork, k_work_handler_t handler) {
    dwork->work.handler = handler;
    dwork->pending = false;
    for (int i = 0; i < n_works; i++) {
        if (works[i] == dwork) {
            return;
        }
    }
    works[n_works++] = dwork;
}

static int schedule(struct k_work_delayable *dwork, k_timeout_t delay, bool replace) {
    if (dwork->pending && !replace) {
        return 0;
    }
    dwork->pending = true;
    dwork->deadline = now + (delay.delay_ms > 0 ? delay.delay_ms : 0);
    dwork->seq = ++work_seq;
    return 1;
}

int k_work_schedule(struct k_work_delayable *dwork, k_timeout_t delay) {
    return schedule(dwork, delay, false);
}

int k_work_reschedule(struct k_work_delayable *dwork, k_timeout_t delay) {
    return schedule(dwork, delay, true);
}

int k_work_cancel_delayable(struct k_work_delayable *dwork) {
    dwork->pending = false;
    return 0;
}

/* Run the delayed work due up to t, earliest deadline first. */
static void run_until(int64_t t) {
    for (;;) {
        struct k_work_delayable *next = NULL;
        for (int i = 0; i < n_works; i++) {
            struct k_work_delayable *w = works[i];
            if (w->pending && w->deadline <= t &&
                (next == NULL || w->deadline < next->deadline ||
                 (w->deadline == next->deadline && w->seq < next->seq))) {
                next = w;
            }
        }
        if (next == NULL) {
            break;
        }
        next->pending = false;
        if (next->deadline > now) {
            now = next->deadline;
        }
        next->work.handler(&next->work);
    }
    if (t > now) {
        now = t;
    }
}

static int (*sys_inits[16])(void);
static int n_sys_inits;

void keysim_sys_init(int (*init)(void)) { sys_inits[n_sys_inits++] = init; }

/* A trace line; scenarios.txt turns the trace on after its set-up keys. */
static void out(const char *fmt, ...) {
    if (!tracing) {
        return;
    }
    va_list ap;
    va_start(ap, fmt);
    printf("%lld ", (long long)now);
    vprintf(fmt, ap);
    va_end(ap);
}

/* --- devices and behaviors ----------------------------------------------------- */

static const struct device *devices[64];
static int (*device_inits[64])(const struct device *);
static int n_devices;

void keysim_register_device(const struct device *dev, int (*init)(const struct device *)) {
    devices[n_devices] = dev;
    device_inits[n_devices++] = init;
}

const struct device *keysim_device(const char *name) {
    for (int i = 0; i < n_devices; i++) {
        if (strcmp(devices[i]->name, name) == 0) {
            return devices[i];
        }
    }
    return NULL;
}

const struct device *zmk_behavior_get_binding(const char *name) { return keysim_device(name); }

/* behavior.c: invoke the behavior. A behavior keysim does not build (Bluetooth,
 * outputs, reset, bootloader, macros) is written to the trace and does
 * nothing else here. */
int zmk_behavior_invoke_binding(const struct zmk_behavior_binding *src_binding,
                                struct zmk_behavior_binding_event event, bool pressed) {
    struct zmk_behavior_binding binding = *src_binding;
    out("invoke %s 0x%x 0x%x %s\n", binding.behavior_dev, (unsigned)binding.param1,
        (unsigned)binding.param2, pressed ? "down" : "up");
    const struct device *dev = keysim_device(binding.behavior_dev);
    if (dev == NULL) {
        return ZMK_BEHAVIOR_OPAQUE;
    }
    const struct behavior_driver_api *api = dev->api;
    return pressed ? api->binding_pressed(&binding, event)
                   : api->binding_released(&binding, event);
}

int zmk_physical_layouts_get_selected_to_stock_position_map(uint32_t const **map) {
    static uint32_t identity[ZMK_KEYMAP_LEN];
    for (int i = 0; i < ZMK_KEYMAP_LEN; i++) {
        identity[i] = i;
    }
    *map = identity;
    return ZMK_KEYMAP_LEN;
}

/* --- the host end ------------------------------------------------------------ */

static const char *keys(void) {
    static char text[3 * CONFIG_ZMK_HID_KEYBOARD_REPORT_SIZE + 1];
    struct zmk_hid_keyboard_report *r = zmk_hid_get_keyboard_report();
    char *p = text;
    for (int i = 0; i < CONFIG_ZMK_HID_KEYBOARD_REPORT_SIZE; i++) {
        p += sprintf(p, "%s%02x", i ? "." : "", r->body.keys[i]);
    }
    return text;
}

int zmk_endpoint_send_report(uint16_t usage_page) {
    if (usage_page == HID_USAGE_KEY) {
        out("report 07 mods=%02x %s\n", zmk_hid_get_keyboard_report()->body.modifiers, keys());
    } else {
        struct zmk_hid_consumer_report *r = zmk_hid_get_consumer_report();
        char text[5 * CONFIG_ZMK_HID_CONSUMER_REPORT_SIZE + 1];
        char *p = text;
        for (int i = 0; i < CONFIG_ZMK_HID_CONSUMER_REPORT_SIZE; i++) {
            p += sprintf(p, "%s%04x", i ? "." : "", r->body.keys[i]);
        }
        out("report 0c %s\n", text);
    }
    return 0;
}

/* --- logging ------------------------------------------------------------------- */

void keysim_log(char level, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    if (level == 'D' && strcmp(fmt, "%d decided %s (%s decision moment %s)") == 0) {
        int position = va_arg(ap, int);
        const char *status = va_arg(ap, const char *);
        out("decide %d %s\n", position, status);
    } else if (level == 'D' && strcmp(fmt, "layer_changed: layer %d state %d locked %d") == 0) {
        int layer = va_arg(ap, int);
        int state = va_arg(ap, int);
        int locked = va_arg(ap, int);
        out("layer %d %s%s\n", layer, state ? "on" : "off", locked ? " locking" : "");
    } else if (level == 'E') {
        char text[256];
        vsnprintf(text, sizeof(text), fmt, ap);
        fprintf(stderr, "ZMK error at %lld ms: %s\n", (long long)now, text);
        out("error %s\n", text);
        errors++;
    }
    va_end(ap);
}

/* --- listeners ------------------------------------------------------------------ */

extern const struct zmk_listener zmk_listener_behavior_hold_tap, zmk_listener_combo,
    zmk_listener_conditional_layer, zmk_listener_hid_listener, zmk_listener_keymap;
extern struct zmk_event_subscription __event_subscriptions_start[];
extern struct zmk_event_subscription __event_subscriptions_end[];

/* The order event_manager.c hands an event to the listeners: the link order,
 * which tests/test_keysim.py compares with the firmware's link map. */
static void print_listeners(void) {
    static const struct {
        const struct zmk_listener *listener;
        const char *name;
    } names[] = {
        {&zmk_listener_behavior_hold_tap, "behavior_hold_tap"},
        {&zmk_listener_combo, "combo"},
        {&zmk_listener_conditional_layer, "conditional_layer"},
        {&zmk_listener_hid_listener, "hid_listener"},
        {&zmk_listener_keymap, "keymap"},
    };
    printf("listeners");
    for (struct zmk_event_subscription *sub = __event_subscriptions_start;
         sub < __event_subscriptions_end; sub++) {
        const char *name = "?";
        for (size_t i = 0; i < ARRAY_SIZE(names); i++) {
            if (names[i].listener == sub->listener) {
                name = names[i].name;
            }
        }
        printf(" %s/%s", name, sub->event_type->name);
    }
    printf("\n");
}

/* --- scenarios ----------------------------------------------------------------- */

static void print_state(void) {
    printf("%lld state layers=%x locks=%x mods=%02x explicit=%02x keys=%s\n", (long long)now,
           (unsigned)zmk_keymap_layer_state(), (unsigned)zmk_keymap_layer_locks(),
           zmk_hid_get_keyboard_report()->body.modifiers, zmk_hid_get_explicit_mods(), keys());
}

static void run(FILE *in) {
    char line[256];
    while (fgets(line, sizeof(line), in)) {
        char word[32];
        long long t;
        int position;
        if (sscanf(line, "%31s", word) != 1 || word[0] == '#') {
            continue;
        }
        if (strcmp(word, "end") == 0) {
            break;
        }
        if (strcmp(word, "wait") == 0 && sscanf(line, "%*s %lld", &t) == 1) {
            run_until(t);
            continue;
        }
        if (strcmp(word, "trace") == 0 && sscanf(line, "%*s %lld", &t) == 1) {
            run_until(t);
            tracing = true;
            print_state();
            continue;
        }
        if (sscanf(line, "%31s %d %lld", word, &position, &t) != 3) {
            fprintf(stderr, "bad line: %s", line);
            exit(2);
        }
        bool pressed = strcmp(word, "press") == 0;
        if (!pressed && strcmp(word, "release") != 0) {
            fprintf(stderr, "bad line: %s", line);
            exit(2);
        }
        run_until(t);
        out("%s %d\n", word, position);
        raise_zmk_position_state_changed((struct zmk_position_state_changed){
            .source = position % 12 < 6 ? ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL : 0,
            .position = position,
            .state = pressed,
            .timestamp = now,
        });
    }
    print_state();
}

int main(int argc, char **argv) {
    if (argc != 2) {
        fprintf(stderr, "usage: keysim <scenarios.txt>\n");
        return 2;
    }
    FILE *in = fopen(argv[1], "r");
    if (in == NULL) {
        perror(argv[1]);
        return 2;
    }
    for (int i = 0; i < n_devices; i++) {
        if (device_inits[i] != NULL) {
            device_inits[i](devices[i]);
        }
    }
    for (int i = 0; i < n_sys_inits; i++) {
        sys_inits[i]();
    }
    print_listeners();
    int failed = 0;
    char line[256];
    while (fgets(line, sizeof(line), in)) {
        char name[128];
        if (sscanf(line, "scenario %127s", name) != 1) {
            continue;
        }
        printf("scenario %s\n", name);
        fflush(stdout);
        long offset = ftell(in);
        pid_t pid = fork();
        if (pid == 0) {
            run(in);
            fflush(stdout);
            _exit(errors ? 1 : 0);
        }
        int status;
        waitpid(pid, &status, 0);
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
            fprintf(stderr, "scenario %s failed\n", name);
            failed = 1;
        }
        fseek(in, offset, SEEK_SET);
    }
    return failed;
}
