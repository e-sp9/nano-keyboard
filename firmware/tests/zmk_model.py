# SPDX-License-Identifier: MIT
"""The keymap in the devicetree the build compiled (firmware/record/<image>.dts),
and a model of what ZMK sends for it.

The model follows the pinned ZMK (603bc3c), app/src:
  keymap.c               the highest active layer whose binding is not &trans
                         takes a press; the release goes to the layers that
                         were active at the press
  conditional_layer.c    then-layer is on while all if-layers are on; several
                         configurations with the same then-layer are or-ed
  behavior_toggle_layer.c &tog locks the layer it turns on
  behavior_mod_morph.c   with a mods bit held, the second binding, and the
                         mods (less keep-mods) masked until the release
  hid.c, hid_listener.c  report modifiers = (explicit & ~masked) | implicit
A hold-tap key is pressed as a decided hold or a tap; its timing settings are
read from the devicetree and checked separately.
"""

from dataclasses import dataclass, field

KEYBOARD_PAGE = 0x07
SHIFT_BITS = 0x22  # MOD_LSFT | MOD_RSFT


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
            if compatible.startswith('"zmk,behavior-'):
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

    def find(self, layer, behavior, *params):
        """Positions on a layer bound to the behavior and parameters."""
        return [
            i
            for i, b in enumerate(self.layers[self.layer[layer]])
            if b.behavior == behavior and b.params[: len(params)] == params
        ]


def usage(code):
    return (code >> 16) & 0xFF, code & 0xFFFF, code >> 24


class Board:
    """Presses and releases on one keymap; reports collects what the host gets."""

    def __init__(self, keymap):
        self.km = keymap
        self.state = {0}
        self.locks = set()
        self.locked_by_conditional = set()
        self.explicit = self.masked = self.implicit = 0
        self.keys = []
        self.reports = []
        self.actions = []
        self.held = {}
        self._updating = False
        self._again = False

    # keymap.c
    def press(self, position, hold=False):
        snapshot = frozenset(self.state)
        for layer in sorted(snapshot, reverse=True):
            binding = self.km.layers[layer][position]
            if binding.behavior != "trans":
                self.held[position] = self.invoke(binding, hold)
                return binding
        raise AssertionError(f"no binding at {position}")

    def release(self, position):
        self.held.pop(position)()

    def tap(self, position):
        before = len(self.reports)
        self.press(position)
        pressed = self.reports[before : before + 1]
        self.release(position)
        return pressed[0] if pressed else None

    def invoke(self, binding, hold=False):
        b, p = binding.behavior, binding.params
        if b == "kp":
            return self.key(p[0])
        if b == "none":
            return lambda: None
        if b == "mo":
            self.set_layer(p[0], True, False)
            return lambda: self.set_layer(p[0], False, False)
        if b == "tog":
            if p[0] in self.state and p[0] in self.locks:
                self.set_layer(p[0], False, True)
            else:
                self.set_layer(p[0], True, True)
            return lambda: None
        compatible = self.km.compatible(b)
        node = self.km.behaviors[b]
        if compatible == "zmk,behavior-hold-tap":
            hold_b, tap_b = bindings(node.props["bindings"])
            inner = (
                Binding(hold_b.behavior, (p[0],))
                if hold
                else Binding(tap_b.behavior, (p[1],))
            )
            return self.invoke(inner)
        if compatible == "zmk,behavior-mod-morph":
            normal, morph = bindings(node.props["bindings"])
            mods = numbers(node.props["mods"])[0]
            keep = (
                numbers(node.props["keep-mods"])[0] if "keep-mods" in node.props else 0
            )
            if self.explicit & mods:
                self.masked = mods & ~keep
                release = self.invoke(morph)
            else:
                release = self.invoke(normal)

            def done():
                release()
                self.masked = 0
                self.report()

            return done
        self.actions.append(binding)
        return lambda: None

    # hid_listener.c and hid.c
    def key(self, code):
        page, use, implicit = usage(code)
        if page == KEYBOARD_PAGE and 0xE0 <= use <= 0xE7:
            bit = 1 << (use - 0xE0)
            self.explicit |= bit
            self.report()

            def up():
                self.explicit &= ~bit
                self.report()

            return up
        self.keys.append((page, use))
        self.implicit = implicit
        self.report()

        def release():
            self.keys.remove((page, use))
            self.implicit = 0
            self.report()

        return release

    def report(self):
        self.reports.append(
            ((self.explicit & ~self.masked) | self.implicit, tuple(self.keys))
        )

    # keymap.c set_layer_state and conditional_layer.c
    def set_layer(self, layer, on, locking):
        if layer == 0 and not on:
            return
        if not locking and not on and layer in self.locks:
            return
        before = (frozenset(self.state), frozenset(self.locks))
        (self.state.add if on else self.state.discard)(layer)
        if locking:
            (self.locks.add if on else self.locks.discard)(layer)
        if before != (frozenset(self.state), frozenset(self.locks)):
            self.conditional_update()

    def conditional_update(self):
        if self._updating:
            self._again = True
            return
        self._updating = True
        self._again = True
        while self._again:
            self._again = False
            then_layers, then_on = set(), set()
            for mask, then in self.km.conditional:
                then_layers.add(then)
                if mask <= self.state:
                    then_on.add(then)
                if mask <= self.locks:
                    self.locked_by_conditional.add(then)
            for layer in sorted(then_layers):
                locking = layer in self.locked_by_conditional
                if layer in then_on:
                    if layer not in self.state or (locking and layer not in self.locks):
                        self.set_layer(layer, True, locking)
                else:
                    if layer in self.state and (layer not in self.locks or locking):
                        self.set_layer(layer, False, locking)
                    self.locked_by_conditional.discard(layer)
        self._updating = False

    def highest(self):
        return max(self.state)
