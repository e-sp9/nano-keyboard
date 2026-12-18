# SPDX-License-Identifier: MIT
"""The keymap in the devicetree the build compiled (firmware/record/<image>.dts),
and a model of what ZMK does with it, event by event.

The model is a line-by-line port of the pinned ZMK (603bc3c), app/src, for the
parts the keymap uses on the left half (the central):

  event_manager.c        listeners run in link order (Board.SUBSCRIPTIONS, from
                         the link map); a listener bubbles, handles or captures;
                         ZMK_EVENT_RAISE_AT and ZMK_EVENT_RELEASE restart the
                         chain at a listener
  behavior_hold_tap.c    decisions, the tapping-term timer, quick-tap,
                         retro-tap, the captured events and their re-raise
                         from the hold-tap listener, k_msleep(10) between
                         re-raised events while another hold-tap is undecided
  combo.c                candidates, the timeout (first press + timeout-ms >
                         timestamp), capture and release of the pressed keys
  keymap.c               the highest active layer whose binding is not
                         transparent takes a press; the release goes to the
                         layers that were active at the press
  conditional_layer.c    then-layer is on while all if-layers are on
  behavior_toggle_layer.c, behavior_momentary_layer.c, behavior_key_press.c
  behavior_mod_morph.c   with a mods bit held, the second binding, and the
                         mods less keep-mods masked until the release; one
                         pressed binding per instance, so a second press of
                         the same instance is refused with an error
  hid.c, hid_listener.c  explicit modifier counts, the implicit modifiers of
                         the last key, the global mask, HKRO with 6 keys; a
                         report goes to the host exactly where hid_listener.c
                         and the behaviors send one
and firmware/src/behavior_unshifted_tap.c.

Time is in milliseconds. Board.press and Board.release run the timers that
are due first; Board.wait runs them up to a time. firmware/keysim runs the
same scenarios through the C sources and the build records what they send
(firmware/record/keysim.txt); tests/test_keysim.py compares the two.
"""

import dataclasses
from dataclasses import dataclass, field

KEYBOARD_PAGE = 0x07
CONSUMER_PAGE = 0x0C
SHIFT_BITS = 0x22  # MOD_LSFT | MOD_RSFT
LOCAL = 0xFF  # ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL
INT32_MIN = -(2**31)
LONG_MAX = 2**31 - 1  # 32-bit ARM
HKRO_SIZE = 6
CONSUMER_SIZE = 6
HOLD_TAP_MAX_HELD = 10
HOLD_TAP_MAX_CAPTURED = 40
COMBO_MAX_PRESSED = 4

# return values (event_manager.h, behavior.h)
BUBBLE, HANDLED, CAPTURED = 0, 1, 2
OPAQUE, TRANSPARENT = 0, 1


@dataclass
class Node:
    name: str
    labels: list
    props: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def child(self, name):
        found = [c for c in self.children if c.name == name]
        assert len(found) == 1, name
        return found[0]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def parse(text):
    root = Node("", [])
    stack = [root]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line == "/dts-v1/;":
            continue
        if line.endswith("{"):
            *labels, name = (part.strip() for part in line[:-1].split(": "))
            node = Node(name, labels)
            stack[-1].children.append(node)
            stack.append(node)
        elif line == "};":
            stack.pop()
        else:
            assert line.endswith(";"), line
            name, _, value = line[:-1].partition(" = ")
            stack[-1].props[name] = value if value else True
    assert stack == [root]
    return root


def numbers(value):
    """'< 0x1 0x2 >' -> [1, 2]"""
    return [int(t, 0) for t in value.replace("<", " ").replace(">", " ").split()]


@dataclass(frozen=True)
class Binding:
    behavior: str
    params: tuple = ()

    @property
    def param1(self):
        return self.params[0] if self.params else 0

    @property
    def param2(self):
        return self.params[1] if len(self.params) > 1 else 0


def bindings(value):
    """'< &kp 0x70004 &mo 0x1 >' or '< &kp 0x1 >, < &kp 0x2 >' -> [Binding, ...]"""
    out = []
    for token in value.replace("<", " ").replace(">", " ").replace(",", " ").split():
        if token.startswith("&"):
            out.append(Binding(token[1:]))
        else:
            last = out.pop()
            out.append(Binding(last.behavior, (*last.params, int(token, 0))))
    return out


class Keymap:
    def __init__(self, text):
        root = parse(text)
        self.root = root
        self.behaviors = {}
        for node in root.walk():
            compatible = node.props.get("compatible", "")
            if "behavior-" in compatible:
                for label in node.labels:
                    self.behaviors[label] = node
        keymap = next(
            n for n in root.walk() if n.props.get("compatible") == '"zmk,keymap"'
        )
        self.layer_names = [n.props["display-name"].strip('"') for n in keymap.children]
        self.layers = [bindings(n.props["bindings"]) for n in keymap.children]
        self.layer = {name: i for i, name in enumerate(self.layer_names)}
        cond = next(
            n
            for n in root.walk()
            if n.props.get("compatible") == '"zmk,conditional-layers"'
        )
        self.conditional = [
            (
                frozenset(numbers(c.props["if-layers"])),
                numbers(c.props["then-layer"])[0],
            )
            for c in cond.children
        ]
        combos = next(
            n for n in root.walk() if n.props.get("compatible") == '"zmk,combos"'
        )
        self.combos = combos.children

    def compatible(self, behavior):
        return self.behaviors[behavior].props["compatible"].strip('"')

    def device(self, behavior):
        """The device name ZMK gives a behavior: its node name."""
        return self.behaviors[behavior].name

    def find(self, layer, behavior, *params):
        """Positions on a layer bound to the behavior and parameters."""
        return [
            i
            for i, b in enumerate(self.layers[self.layer[layer]])
            if b.behavior == behavior and b.params[: len(params)] == params
        ]


def usage(code):
    return (code >> 16) & 0xFF, code & 0xFFFF, code >> 24


def is_mod(page, use):
    return page == KEYBOARD_PAGE and 0xE0 <= use <= 0xE7


# --- events (app/include/zmk/events) ----------------------------------------


@dataclass
class PositionEvent:
    source: int
    position: int
    state: bool
    timestamp: int
    last: int = 0  # zmk_event_t.last_listener_index


@dataclass
class KeycodeEvent:
    page: int
    keycode: int
    implicit: int
    explicit: int
    state: bool
    timestamp: int
    last: int = 0


@dataclass
class LayerEvent:
    layer: int
    state: bool
    locked: bool
    timestamp: int
    last: int = 0


def keycode_event(encoded, pressed, timestamp):
    """zmk_keycode_state_changed_from_encoded"""
    page, use, mods = usage(encoded)
    if not page:
        page = KEYBOARD_PAGE
    if is_mod(page, use):
        return KeycodeEvent(page, use, 0, mods, pressed, timestamp)
    return KeycodeEvent(page, use, mods, 0, pressed, timestamp)


# --- hold-tap (behavior_hold_tap.c) -------------------------------------------

UNDECIDED, TAP, HOLD_INTERRUPT, HOLD_TIMER = range(4)
KEY_DOWN, KEY_UP, OTHER_KEY_DOWN, OTHER_KEY_UP, TIMER_EVENT, QUICK_TAP = range(6)
NOT_USED = 9999


@dataclass
class HoldTapConfig:
    tapping_term_ms: int
    hold: str
    tap: str
    quick_tap_ms: int
    require_prior_idle_ms: int
    flavor: str
    retro_tap: bool
    hold_trigger_key_positions: tuple


@dataclass
class ActiveHoldTap:
    index: int
    position: int = NOT_USED
    source: int = LOCAL
    param_hold: int = 0
    param_tap: int = 0
    timestamp: int = 0
    status: int = UNDECIDED
    config: HoldTapConfig = None
    work_is_cancelled: bool = False
    first_other: int = -1


def hold_tap_config(node):
    p = node.props
    hold, tap = bindings(p["bindings"])
    quick = numbers(p.get("quick-tap-ms", "< 0xffffffff >"))[0]
    quick = quick - 2**32 if quick >= 2**31 else quick
    idle = numbers(p.get("require-prior-idle-ms", "< 0xffffffff >"))[0]
    idle = idle - 2**32 if idle >= 2**31 else idle
    if "global-quick-tap" in p:
        idle = quick
    return HoldTapConfig(
        tapping_term_ms=numbers(p["tapping-term-ms"])[0],
        hold=hold.behavior,
        tap=tap.behavior,
        quick_tap_ms=quick,
        require_prior_idle_ms=idle,
        flavor=p.get("flavor", '"hold-preferred"').strip('"'),
        retro_tap="retro-tap" in p,
        hold_trigger_key_positions=tuple(
            numbers(p["hold-trigger-key-positions"])
            if "hold-trigger-key-positions" in p
            else ()
        ),
    )


DECIDE = {
    "balanced": {
        KEY_UP: TAP,
        OTHER_KEY_UP: HOLD_INTERRUPT,
        TIMER_EVENT: HOLD_TIMER,
        QUICK_TAP: TAP,
    },
    "tap-preferred": {KEY_UP: TAP, TIMER_EVENT: HOLD_TIMER, QUICK_TAP: TAP},
    "tap-unless-interrupted": {
        KEY_UP: TAP,
        OTHER_KEY_DOWN: HOLD_INTERRUPT,
        TIMER_EVENT: TAP,
        QUICK_TAP: TAP,
    },
    "hold-preferred": {
        KEY_UP: TAP,
        OTHER_KEY_DOWN: HOLD_INTERRUPT,
        TIMER_EVENT: HOLD_TIMER,
        QUICK_TAP: TAP,
    },
}


class Board:
    """The left half running the keymap. reports holds every HID report sent
    to the host: (page, modifiers, keys) with the 6 HKRO slots as sent."""

    # event_manager.c walks the subscriptions in link order (record/*.linked)
    SUBSCRIPTIONS = (
        ("behavior_hold_tap", KeycodeEvent),
        ("behavior_hold_tap", PositionEvent),
        ("combo", KeycodeEvent),
        ("combo", PositionEvent),
        ("conditional_layer", LayerEvent),
        ("hid_listener", KeycodeEvent),
        ("keymap", PositionEvent),
    )

    def __init__(self, keymap, start=0):
        self.km = keymap
        self.now = start
        self.timers = {}  # name -> deadline
        self.timer_seq = {}
        self.seq = 0
        self.trace = []
        self.actions = []  # behaviors outside the model: (device, params, pressed, source)
        # keymap.c
        self.layer_state = 0
        self.layer_locks = 0
        self.active_behavior_layer = [0] * len(keymap.layers[0])
        # conditional_layer.c
        self.locked_by_conditional = 0
        self.cond_busy = False
        self.cond_needed = False
        # hid.c
        self.explicit_counts = [0] * 8
        self.explicit = self.implicit = self.masked = 0
        self.modifiers = 0
        self.kbd = [0] * HKRO_SIZE
        self.consumer = [0] * CONSUMER_SIZE
        self.reports = []
        # behavior_hold_tap.c
        self.ht_configs = {}
        self.active = [ActiveHoldTap(i) for i in range(HOLD_TAP_MAX_HELD)]
        self.undecided = None
        self.captured = [None] * HOLD_TAP_MAX_CAPTURED
        self.last_tapped = (INT32_MIN, INT32_MIN)  # position, timestamp
        # behavior_mod_morph.c
        self.morph_pressed = {}
        self.errors = []  # LOG_ERR, which keysim writes to the trace
        # combo.c
        self._combo_init()

    # --- the outside: key switches and time ---------------------------------

    def wait(self, t):
        """Run the work items due up to t, in the order of their deadlines."""
        while True:
            due = [(d, self.timer_seq[n], n) for n, d in self.timers.items() if d <= t]
            if not due:
                break
            deadline, _, name = min(due)
            del self.timers[name]
            self.now = max(self.now, deadline)
            if name == "combo":
                self._combo_timeout_handler()
            else:
                self._ht_timer_handler(self.active[int(name[2:])])
        self.now = max(self.now, t)

    def press(self, position, t=None):
        self._switch(position, True, t)

    def release(self, position, t=None):
        self._switch(position, False, t)

    def _switch(self, position, state, t):
        t = self.now if t is None else t
        self.wait(t)
        source = LOCAL if position % 12 < 6 else 0
        self.trace.append(f"{self.now} {'press' if state else 'release'} {position}")
        self.raise_event(PositionEvent(source, position, state, self.now))

    def state_line(self):
        keys = ".".join(f"{k:02x}" for k in self.kbd)
        return (
            f"{self.now} state layers={self.layer_state:x} locks={self.layer_locks:x}"
            f" mods={self.modifiers:02x} explicit={self.explicit:02x} keys={keys}"
        )

    def mark(self, t):
        """Start the trace at t, as keysim does where scenarios.txt says trace."""
        self.wait(t)
        self.trace = [self.state_line()]

    def run(self, steps):
        """The steps of a scenario (keysim/gen_scenarios.py); the trace, with the
        state at the end."""
        for kind, position, t in steps:
            if kind == "trace":
                self.mark(t)
            elif kind == "wait":
                self.wait(t)
            else:
                getattr(self, kind)(position, t)
        return [*self.trace, self.state_line()]

    def tap(self, position, t=None, hold=10):
        """Press and release; the report the press sent, None for none."""
        t = self.now if t is None else t
        before = len(self.reports)
        self.press(position, t)
        pressed = self.reports[before:]
        self.release(position, t + hold)
        return pressed[0][1:] if pressed else None

    # --- kernel ---------------------------------------------------------------

    def _schedule(self, name, deadline, replace):
        if name in self.timers and not replace:
            return  # k_work_schedule leaves a pending item alone
        self.timers[name] = deadline
        self.seq += 1
        self.timer_seq[name] = self.seq

    def _cancel(self, name):
        self.timers.pop(name, None)
        return 0

    def _log_err(self, text, err):
        """LOG_ERR: keysim writes it to the trace, and the scenario fails."""
        self.errors.append(text)
        self.trace.append(f"{self.now} error {text}")
        return err

    # --- event_manager.c -------------------------------------------------------

    def _handle_from(self, ev, start):
        for i in range(start, len(self.SUBSCRIPTIONS)):
            name, kind = self.SUBSCRIPTIONS[i]
            if not isinstance(ev, kind):
                continue
            ev.last = i
            ret = getattr(self, f"_on_{name}")(ev)
            if ret == BUBBLE:
                continue
            if ret in (HANDLED, CAPTURED):
                return 0
            return ret
        return 0

    def raise_event(self, ev):
        return self._handle_from(ev, 0)

    def _raise_at(self, ev, listener):
        for i, (name, kind) in enumerate(self.SUBSCRIPTIONS):
            if name == listener and isinstance(ev, kind):
                return self._handle_from(ev, i)
        raise AssertionError(listener)

    def _release_event(self, ev):
        return self._handle_from(ev, ev.last + 1)

    # --- behavior.c ------------------------------------------------------------

    def invoke(self, binding, position, source, timestamp, pressed):
        """zmk_behavior_invoke_binding, then the behavior's driver."""
        b = binding.behavior
        device = self.km.device(b) if b in self.km.behaviors else b
        self.trace.append(
            f"{self.now} invoke {device} {binding.param1:#x} {binding.param2:#x}"
            f" {'down' if pressed else 'up'}"
        )
        if b == "trans":
            return TRANSPARENT
        if b == "none":
            return OPAQUE
        if b == "kp":
            return self.raise_event(keycode_event(binding.param1, pressed, timestamp))
        if b == "mo":
            if pressed:
                return self.layer_activate(binding.param1, False)
            return self.layer_deactivate(binding.param1, False)
        if b == "tog":
            if pressed:
                return self.layer_toggle(binding.param1, True)
            return OPAQUE
        compatible = self.km.compatible(b) if b in self.km.behaviors else ""
        if compatible == "zmk,behavior-hold-tap":
            if pressed:
                return self._ht_pressed(b, binding, position, source, timestamp)
            return self._ht_released(position, timestamp)
        if compatible == "zmk,behavior-mod-morph":
            return self._morph(b, position, source, timestamp, pressed)
        if compatible == "e-sp9,behavior-unshifted-tap":
            if pressed:
                return self._unshifted_tap(binding.param1, timestamp)
            return OPAQUE
        self.actions.append((device, binding.params, pressed, source))
        return OPAQUE

    # --- keymap.c ----------------------------------------------------------------

    def _on_keymap(self, ev):
        if ev.state:
            self.active_behavior_layer[ev.position] = self.layer_state
        state = self.active_behavior_layer[ev.position]
        for layer in range(len(self.km.layers) - 1, -1, -1):
            if not (state & (1 << layer) or layer == 0):
                continue
            binding = self.km.layers[layer][ev.position]
            ret = self.invoke(binding, ev.position, ev.source, ev.timestamp, ev.state)
            if ret > 0:
                continue
            return ret
        return -1

    def layer_active(self, layer, state=None):
        state = self.layer_state if state is None else state
        return bool(state & (1 << layer)) or layer == 0

    def _set_layer(self, layer, on, locking):
        if layer == 0 and not on:
            return 0
        if not locking and not on and self.layer_locks & (1 << layer):
            return 0
        old = (self.layer_state, self.layer_locks)
        bit = 1 << layer
        self.layer_state = self.layer_state | bit if on else self.layer_state & ~bit
        if locking:
            self.layer_locks = self.layer_locks | bit if on else self.layer_locks & ~bit
        if old != (self.layer_state, self.layer_locks):
            self.trace.append(
                f"{self.now} layer {layer} {'on' if on else 'off'}"
                f"{' locking' if locking else ''}"
            )
            return self.raise_event(LayerEvent(layer, on, locking, self.now))
        return 0

    def layer_activate(self, layer, locking):
        return self._set_layer(layer, True, locking)

    def layer_deactivate(self, layer, locking):
        return self._set_layer(layer, False, locking)

    def layer_toggle(self, layer, locking):
        if self.layer_active(layer) and (
            not locking or self.layer_active(layer, self.layer_locks)
        ):
            return self.layer_deactivate(layer, locking)
        return self.layer_activate(layer, locking)

    @property
    def state(self):
        """The active layers, the default layer included."""
        return {i for i in range(len(self.km.layers)) if self.layer_active(i)}

    @property
    def locks(self):
        return {i for i in range(len(self.km.layers)) if self.layer_locks & (1 << i)}

    def highest(self):
        return max(self.state)

    # --- conditional_layer.c -----------------------------------------------------

    def _on_conditional_layer(self, ev):
        self.cond_needed = True
        if self.cond_busy:
            return 0
        self.cond_busy = True
        while self.cond_needed:
            self.cond_needed = False
            then_layers = then_state = 0
            top = -1
            for mask_layers, then in self.km.conditional:
                mask = sum(1 << m for m in mask_layers)
                then_layers |= 1 << then
                top = max(top, then)
                if self.layer_state & mask == mask:
                    then_state |= 1 << then
                if self.layer_locks & mask == mask:
                    self.locked_by_conditional |= 1 << then
            for layer in range(top + 1):
                if not then_layers & (1 << layer):
                    continue
                locking = bool(self.locked_by_conditional & (1 << layer))
                if then_state & (1 << layer):
                    if not self.layer_active(layer) or (
                        locking and not self.layer_active(layer, self.layer_locks)
                    ):
                        self.layer_activate(layer, locking)
                else:
                    if self.layer_active(layer) and (
                        not self.layer_active(layer, self.layer_locks) or locking
                    ):
                        self.layer_deactivate(layer, locking)
                    self.locked_by_conditional &= ~(1 << layer)
        self.cond_busy = False
        return 0

    # --- hid.c and hid_listener.c --------------------------------------------------

    def _set_modifiers(self):
        before = self.modifiers
        self.modifiers = (self.explicit & ~self.masked) | self.implicit
        return 0 if before == self.modifiers else 1

    def _register_mod(self, mod):
        self.explicit_counts[mod] += 1
        self.explicit |= 1 << mod
        return self._set_modifiers()

    def _unregister_mod(self, mod):
        if self.explicit_counts[mod] <= 0:
            return -22
        self.explicit_counts[mod] -= 1
        if self.explicit_counts[mod] == 0:
            self.explicit &= ~(1 << mod)
        return self._set_modifiers()

    def _register_mods(self, mods):
        return sum(self._register_mod(i) for i in range(8) if mods & (1 << i))

    def _unregister_mods(self, mods):
        return sum(self._unregister_mod(i) for i in range(8) if mods & (1 << i))

    def implicit_press(self, mods):
        self.implicit = mods
        return self._set_modifiers()

    def implicit_release(self):
        self.implicit = 0
        return self._set_modifiers()

    def masked_set(self, mods):
        self.masked = mods
        return self._set_modifiers()

    def masked_clear(self):
        self.masked = 0
        return self._set_modifiers()

    def _hid_press(self, page, use):
        if page == KEYBOARD_PAGE:
            if 0xE0 <= use <= 0xE7:
                return self._register_mod(use - 0xE0)
            for i, k in enumerate(self.kbd):
                if k == 0:
                    self.kbd[i] = use
                    break
            return 0
        if page == CONSUMER_PAGE:
            for i, k in enumerate(self.consumer):
                if k == 0:
                    self.consumer[i] = use
                    break
            return 0
        return -22

    def _hid_release(self, page, use):
        if page == KEYBOARD_PAGE:
            if 0xE0 <= use <= 0xE7:
                return self._unregister_mod(use - 0xE0)
            self.kbd = [0 if k == use else k for k in self.kbd]
            return 0
        if page == CONSUMER_PAGE:
            self.consumer = [0 if k == use else k for k in self.consumer]
            return 0
        return -22

    def _hid_is_pressed(self, page, use):
        if page == KEYBOARD_PAGE:
            if 0xE0 <= use <= 0xE7:
                return bool(self.explicit & (1 << (use - 0xE0)))
            return use in self.kbd
        if page == CONSUMER_PAGE:
            return use in self.consumer
        return False

    def send_report(self, page):
        """zmk_endpoint_send_report"""
        if page == KEYBOARD_PAGE:
            report = (page, self.modifiers, tuple(self.kbd))
            keys = ".".join(f"{k:02x}" for k in self.kbd)
            self.trace.append(f"{self.now} report 07 mods={self.modifiers:02x} {keys}")
        else:
            report = (page, 0, tuple(self.consumer))
            keys = ".".join(f"{k:04x}" for k in self.consumer)
            self.trace.append(f"{self.now} report 0c {keys}")
        self.reports.append(report)
        return 0

    def _on_hid_listener(self, ev):
        if ev.state:
            if not is_mod(ev.page, ev.keycode) and self._hid_is_pressed(
                ev.page, ev.keycode
            ):
                self._hid_release(ev.page, ev.keycode)
                self.send_report(ev.page)
            self._hid_press(ev.page, ev.keycode)
            explicit_changed = self._register_mods(ev.explicit)
            implicit_changed = self.implicit_press(ev.implicit)
        else:
            self._hid_release(ev.page, ev.keycode)
            explicit_changed = self._unregister_mods(ev.explicit)
            implicit_changed = self.implicit_release()
        if ev.page != KEYBOARD_PAGE and (explicit_changed > 0 or implicit_changed > 0):
            self.send_report(KEYBOARD_PAGE)
        self.send_report(ev.page)
        return 0

    # what the host holds: modifiers and keyboard keys of the last report
    @property
    def keys(self):
        return [(KEYBOARD_PAGE, k) for k in self.kbd if k]

    @property
    def held(self):
        return {a.position for a in self.active if a.position != NOT_USED}

    # --- behavior_mod_morph.c ----------------------------------------------------

    def _morph(self, label, position, source, timestamp, pressed):
        node = self.km.behaviors[label]
        normal, morph = bindings(node.props["bindings"])
        mods = numbers(node.props["mods"])[0]
        masked = (
            mods & ~numbers(node.props["keep-mods"])[0]
            if "keep-mods" in node.props
            else mods
        )
        if pressed:
            if label in self.morph_pressed:
                return self._log_err("Can't press the same mod-morph twice", -95)
            if self.explicit & mods:
                self.masked_set(masked)
                self.morph_pressed[label] = morph
            else:
                self.morph_pressed[label] = normal
            return self.invoke(
                self.morph_pressed[label], position, source, timestamp, True
            )
        if label not in self.morph_pressed:
            return self._log_err("Mod-morph already released", -95)
        binding = self.morph_pressed.pop(label)
        err = self.invoke(binding, position, source, timestamp, False)
        self.masked_clear()
        return err

    # --- firmware/src/behavior_unshifted_tap.c -----------------------------------

    def _unshifted_tap(self, code, timestamp):
        self.masked_set(SHIFT_BITS)
        err = self.raise_event(keycode_event(code, True, timestamp))
        if err >= 0:
            err = self.raise_event(keycode_event(code, False, timestamp))
        if self.masked_clear() > 0:
            self.send_report(KEYBOARD_PAGE)
        return err if err < 0 else OPAQUE

    # --- behavior_hold_tap.c -------------------------------------------------------

    def _ht_config(self, label):
        if label not in self.ht_configs:
            self.ht_configs[label] = hold_tap_config(self.km.behaviors[label])
        return self.ht_configs[label]

    def _store_last_tapped(self, timestamp):
        if timestamp > self.last_tapped[1]:
            self.last_tapped = (INT32_MIN, timestamp)

    def _is_quick_tap(self, ht):
        position, timestamp = self.last_tapped
        if timestamp + ht.config.require_prior_idle_ms > ht.timestamp:
            return True
        return (
            position == ht.position
            and timestamp + ht.config.quick_tap_ms > ht.timestamp
        )

    def _capture(self, ev):
        for i, slot in enumerate(self.captured):
            if slot is None:
                self.captured[i] = dataclasses.replace(ev)
                return 0
        return -12

    def _have_captured_keydown(self, position):
        for slot in self.captured:
            if slot is None:
                return False
            if not isinstance(slot, PositionEvent):
                continue
            if slot.position == position and slot.state:
                return True
        return False

    def _release_captured(self):
        if self.undecided is not None:
            return
        for i in range(HOLD_TAP_MAX_CAPTURED):
            ev = self.captured[i]
            if ev is None:
                return
            self.captured[i] = None
            if self.undecided is not None:
                self.now += 10  # k_msleep(10): the clock moves, no work runs
            self._raise_at(ev, "behavior_hold_tap")

    def _ht_find(self, position):
        for ht in self.active:
            if ht.position == position:
                return ht
        return None

    def _ht_store(self, binding, position, source, timestamp, config):
        for ht in self.active:
            if ht.position != NOT_USED:
                continue
            ht.position, ht.source = position, source
            ht.status, ht.config = UNDECIDED, config
            ht.param_hold, ht.param_tap = binding.param1, binding.param2
            ht.timestamp, ht.first_other = timestamp, -1
            return ht
        return None

    def _ht_clear(self, ht):
        ht.position = NOT_USED
        ht.status = UNDECIDED
        ht.work_is_cancelled = False

    def _ht_invoke(self, ht, which, pressed):
        behavior = ht.config.hold if which == "hold" else ht.config.tap
        param = ht.param_hold if which == "hold" else ht.param_tap
        if which == "tap" and pressed:
            self.last_tapped = (ht.position, ht.timestamp)
        return self.invoke(
            Binding(behavior, (param,)), ht.position, ht.source, ht.timestamp, pressed
        )

    def _ht_press_binding(self, ht):
        if ht.config.retro_tap and ht.status == HOLD_TIMER:
            return 0
        if ht.status in (HOLD_TIMER, HOLD_INTERRUPT):
            return self._ht_invoke(ht, "hold", True)
        return self._ht_invoke(ht, "tap", True)

    def _ht_release_binding(self, ht):
        if ht.config.retro_tap and ht.status == HOLD_TIMER:
            return 0
        if ht.status in (HOLD_TIMER, HOLD_INTERRUPT):
            return self._ht_invoke(ht, "hold", False)
        return self._ht_invoke(ht, "tap", False)

    def _ht_decide(self, ht, moment):
        if ht.status != UNDECIDED or ht is not self.undecided:
            return
        status = DECIDE[ht.config.flavor].get(moment)
        if status is None:
            return
        ht.status = status
        positions = ht.config.hold_trigger_key_positions
        if positions and ht.first_other != -1 and ht.first_other not in positions:
            ht.status = TAP
        self.trace.append(
            f"{self.now} decide {ht.position} "
            f"{('', 'tap', 'hold-interrupt', 'hold-timer')[ht.status]}"
        )
        self.undecided = None
        self._ht_press_binding(ht)
        self._release_captured()

    def _ht_retro_tap(self, ht):
        if not ht.config.retro_tap:
            return
        if ht.status == HOLD_TIMER:
            self._ht_release_binding(ht)
            ht.status = TAP
            self._ht_press_binding(ht)

    def _ht_update_for_retro_tap(self, ignore):
        for ht in self.active:
            if (
                ht.position in (ignore, NOT_USED)
                or not ht.config
                or not ht.config.retro_tap
            ):
                continue
            if ht.status == HOLD_TIMER:
                ht.status = HOLD_INTERRUPT
                self._ht_press_binding(ht)

    def _ht_pressed(self, label, binding, position, source, timestamp):
        config = self._ht_config(label)
        if self.undecided is not None:
            return OPAQUE
        ht = self._ht_store(binding, position, source, timestamp, config)
        if ht is None:
            return OPAQUE
        self.undecided = ht
        if self._is_quick_tap(ht):
            self._ht_decide(ht, QUICK_TAP)
        self._ht_decide(ht, KEY_DOWN)
        left = ht.timestamp + config.tapping_term_ms - self.now
        self._schedule(f"ht{ht.index}", self.now + max(left, 0), replace=False)
        return OPAQUE

    def _ht_released(self, position, timestamp):
        ht = self._ht_find(position)
        if ht is None:
            return OPAQUE
        self._cancel(f"ht{ht.index}")
        if timestamp > ht.timestamp + ht.config.tapping_term_ms:
            self._ht_decide(ht, TIMER_EVENT)
        self._ht_decide(ht, KEY_UP)
        self._ht_retro_tap(ht)
        self._ht_release_binding(ht)
        self._ht_clear(ht)
        return OPAQUE

    def _ht_timer_handler(self, ht):
        if ht.work_is_cancelled:
            self._ht_clear(ht)
        else:
            self._ht_decide(ht, TIMER_EVENT)

    def _on_behavior_hold_tap(self, ev):
        if isinstance(ev, KeycodeEvent):
            if ev.state and not is_mod(ev.page, ev.keycode):
                self._store_last_tapped(ev.timestamp)
            if self.undecided is None or not is_mod(ev.page, ev.keycode):
                return BUBBLE
            self._capture(ev)
            return CAPTURED
        self._ht_update_for_retro_tap(ev.position)
        ht = self.undecided
        if ht is None:
            return BUBBLE
        if ev.state and ht.first_other == -1:
            ht.first_other = ev.position
        if ht.position == ev.position:
            return BUBBLE
        if ev.timestamp > ht.timestamp + ht.config.tapping_term_ms:
            self._ht_decide(ht, TIMER_EVENT)
        if self.undecided is None:
            return BUBBLE
        if not ev.state and not self._have_captured_keydown(ev.position):
            return BUBBLE
        self._capture(ev)
        self._ht_decide(self.undecided, OTHER_KEY_DOWN if ev.state else OTHER_KEY_UP)
        return CAPTURED

    # --- combo.c -----------------------------------------------------------------

    def _combo_init(self):
        self.combo_cfgs = []
        for node in self.km.combos:
            p = node.props
            idle = numbers(p.get("require-prior-idle-ms", "< 0xffffffff >"))[0]
            self.combo_cfgs.append(
                {
                    "positions": numbers(p["key-positions"]),
                    "timeout": numbers(p.get("timeout-ms", "< 0x32 >"))[0],
                    "idle": idle - 2**32 if idle >= 2**31 else idle,
                    "layers": sum(1 << n for n in numbers(p.get("layers", "< >"))),
                    "binding": bindings(p["bindings"])[0],
                    "slow_release": "slow-release" in p,
                }
            )
        self.max_combo_keys = max(
            (len(c["positions"]) for c in self.combo_cfgs), default=0
        )
        self.pressed_keys = []
        self.candidates = set()
        self.fully_pressed = None
        self.active_combos = []  # [combo index, [captured events]]
        self.combo_timeout_at = 0
        self.combo_last_tapped = INT32_MIN
        self.last_combo = INT32_MIN

    def _combo_quick_tap(self, cfg, timestamp):
        return self.combo_last_tapped + cfg["idle"] > timestamp

    def _combo_first(self, position, timestamp):
        highest = self.highest()
        n = 0
        for i, cfg in enumerate(self.combo_cfgs):
            if position not in cfg["positions"]:
                continue
            on_layer = not cfg["layers"] or cfg["layers"] & (1 << highest)
            if on_layer and not self._combo_quick_tap(cfg, timestamp):
                self.candidates.add(i)
                n += 1
        return n

    def _combo_filter(self, position):
        self.candidates = {
            i for i in self.candidates if position in self.combo_cfgs[i]["positions"]
        }
        return min(len(self.candidates), 2)

    def _combo_first_timeout(self):
        if not self.pressed_keys:
            return None
        timeouts = [self.combo_cfgs[i]["timeout"] for i in self.candidates]
        return self.pressed_keys[0].timestamp + min(timeouts, default=LONG_MAX)

    def _combo_filter_timed_out(self, timestamp):
        first = self.pressed_keys[0].timestamp
        self.candidates = {
            i
            for i in self.candidates
            if first + self.combo_cfgs[i]["timeout"] > timestamp
        }
        return len(self.candidates)

    def _combo_release_pressed(self):
        pressed, self.pressed_keys = self.pressed_keys, []
        for i, ev in enumerate(pressed):
            if i == 0:
                self._release_event(ev)
            else:
                self.raise_event(ev)
        return len(pressed)

    def _combo_invoke(self, index, timestamp, pressed):
        if pressed:
            self.last_combo = timestamp
        cfg = self.combo_cfgs[index]
        # ZMK_VIRTUAL_KEY_POSITION_COMBO: after the keys (and no sensors)
        position = len(self.km.layers[0]) + index
        return self.invoke(cfg["binding"], position, LOCAL, timestamp, pressed)

    def _combo_activate(self, index):
        if len(self.active_combos) == COMBO_MAX_PRESSED:
            self._combo_release_pressed()
            return
        length = min(len(self.pressed_keys), len(self.combo_cfgs[index]["positions"]))
        keys, self.pressed_keys = (
            self.pressed_keys[:length],
            self.pressed_keys[length:],
        )
        self.active_combos.append([index, keys])
        self._combo_invoke(index, keys[0].timestamp, True)

    def _combo_release_key(self, position, timestamp):
        for n, (index, keys) in enumerate(self.active_combos):
            if position not in [k.position for k in keys]:
                continue
            cfg = self.combo_cfgs[index]
            all_pressed = len(keys) == len(cfg["positions"])
            keys.pop([k.position for k in keys].index(position))
            all_released = not keys
            if (cfg["slow_release"] and all_released) or (
                not cfg["slow_release"] and all_pressed
            ):
                self._combo_invoke(index, timestamp, False)
            if all_released:  # deactivate_combo moves the last one into the gap
                self.active_combos[n] = self.active_combos[-1]
                self.active_combos.pop()
            return True
        return False

    def _combo_cleanup(self):
        self._cancel("combo")
        self.candidates = set()
        if self.fully_pressed is not None:
            index, self.fully_pressed = self.fully_pressed, None
            self._combo_activate(index)
        return self._combo_release_pressed()

    def _combo_update_timeout(self):
        first = self._combo_first_timeout()
        if self.combo_timeout_at == first:
            return
        if first is None:
            self.combo_timeout_at = 0
            self._cancel("combo")
            return
        self._schedule("combo", first, replace=True)
        self.combo_timeout_at = first

    def _combo_timeout_handler(self):
        if self.combo_timeout_at == 0 or self.now < self.combo_timeout_at:
            return
        if self._combo_filter_timed_out(self.combo_timeout_at) == 0:
            self._combo_cleanup()
        self._combo_update_timeout()

    def _on_combo(self, ev):
        if isinstance(ev, KeycodeEvent):
            # keycode_state_changed_listener and store_last_tapped
            pressed = ev.state and not is_mod(ev.page, ev.keycode)
            if pressed and ev.timestamp > self.last_combo:
                self.combo_last_tapped = ev.timestamp
            return BUBBLE
        if ev.state:
            if not self.pressed_keys:
                n = self._combo_first(ev.position, ev.timestamp)
                if n == 0:
                    return BUBBLE
            else:
                self._combo_filter_timed_out(ev.timestamp)
                n = self._combo_filter(ev.position)
            ret = BUBBLE
            if len(self.pressed_keys) < self.max_combo_keys:
                self.pressed_keys.append(dataclasses.replace(ev))
                ret = CAPTURED
            self._combo_update_timeout()
            if n:
                for i in sorted(self.candidates):
                    if len(self.combo_cfgs[i]["positions"]) == len(self.pressed_keys):
                        self.fully_pressed = i
                        if n == 1:
                            self._combo_cleanup()
                    return ret
                return -22
            self._combo_cleanup()
            return ret
        released = self._combo_cleanup()
        if self._combo_release_key(ev.position, ev.timestamp):
            return HANDLED
        if released > 1:
            self.raise_event(dataclasses.replace(ev))
            return CAPTURED
        return BUBBLE
