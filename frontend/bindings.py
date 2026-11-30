"""Key bindings: trigger -> function -> original key string. Does not depend on pygame.

- A function (FUNCTIONS) is the unit of binding: each function sends fixed original keys (`keys`), or is a
  frontend function of its own (`keys` None: menu, key reference, message log, switching language, the combined
  "use" key, mouse actions on the map).
- Two presets: Original keys (exactly the original's keys, plus arrow / keypad aliases) and Modern keys (the default).
  The player's changes are stored per preset (only functions that differ from the preset), so switching presets
  loses nothing.
- Running and careful running are modifiers: if a direction is bound to W, Shift+W (the character 'W') and Ctrl+W
  automatically become the two runs in that direction and send the original's capital / Ctrl direction keys. The
  modifiers are per preset: Original keys default to Shift and Ctrl (as the original); Modern keys default to none
  (holding a direction key walks instead, see HoldRunner), and the player can pick Shift / Ctrl / Alt in the settings.
- Keys are translated only while "reading a command" (command, and the key after a count) and "choosing a direction"
  (direction); choosing an item, yes / no, a hand, typing text and so on are choice modes where keys go to core as
  they are (handled by session.py).
"""

from __future__ import annotations

from dataclasses import dataclass

MOVE_KEYS = {"up": "k", "down": "j", "left": "h", "right": "l", "upleft": "y", "upright": "u",
             "downleft": "b", "downright": "n"}
DIR_DELTA = {"k": (-1, 0), "j": (1, 0), "h": (0, -1), "l": (0, 1), "y": (-1, -1), "u": (-1, 1),
             "b": (1, -1), "n": (1, 1)}
DELTA_DIR = {v: k for k, v in DIR_DELTA.items()}
MAX_TRIGGERS = 3
MODIFIERS = ("none", "shift", "ctrl", "alt")      # 'none' = not bound
MOD_DEFAULTS = {"modern": {"run": "none", "careful": "none"},
                "original": {"run": "shift", "careful": "ctrl"}}


@dataclass(frozen=True)
class Func:
    id: str
    group: str                 # move / action / item / info / system
    keys: str | None           # original keys sent to core (None = a frontend function)
    original: tuple            # triggers in the Original keys preset
    modern: tuple              # triggers in the Modern keys preset
    scope: str = "command"     # command (while reading a command) / global (any time, frontend functions) / map (mouse on the map)


def _f(id, group, keys, original, modern, scope="command"):
    return Func(id, group, keys, tuple(original), tuple(modern), scope)


FUNCTIONS: tuple[Func, ...] = (
    # ---- movement (both while reading a command and choosing a direction; running / careful running come from the modifiers)
    _f("up", "move", "k", ["k", "up", "kp8"], ["w", "up", "kp8"]),
    _f("down", "move", "j", ["j", "down", "kp2"], ["s", "down", "kp2"]),
    _f("left", "move", "h", ["h", "left", "kp4"], ["a", "left", "kp4"]),
    _f("right", "move", "l", ["l", "right", "kp6"], ["d", "right", "kp6"]),
    _f("upleft", "move", "y", ["y", "home", "kp7"], ["q", "home", "kp7"]),
    _f("upright", "move", "u", ["u", "pageup", "kp9"], ["e", "pageup", "kp9"]),
    _f("downleft", "move", "b", ["b", "end", "kp1"], ["z", "end", "kp1"]),
    _f("downright", "move", "n", ["n", "pagedown", "kp3"], ["c", "pagedown", "kp3"]),
    # ---- actions
    _f("rest", "action", ".", [".", "kp5"], ["v", ".", "kp5"]),
    # Modern keys have no default keys that need Shift: no Shift+letter, and none of the symbols that need Shift on
    # a US keyboard (< > ^ ?); the functions stay in the key list for players to bind, and buttons, right-click menus
    # and hovering cover them. The aliases without Shift (. , /) stay. The Original keys preset is unchanged.
    _f("rest20", "action", "20.", [], []),
    _f("rest_until", "action", None, [], []),       # "rest until ..." menu (frontend; sends s one at a time)
    _f("search", "action", "s", ["s"], ["x"]),
    _f("search10", "action", "10s", [], []),
    _f("pickup", "action", ",", [","], ["g", ","]),
    _f("down_stairs", "action", ">", [">"], ["l"]),
    _f("up_stairs", "action", "<", ["<"], []),
    _f("move_nopick", "action", "m", ["m"], ["m"]),
    # f / F are only in the right-click monster menu; no default key with Modern keys (they stay in the key list);
    # Original keys unchanged
    _f("fight", "action", "f", ["f"], []),
    _f("fight_death", "action", "F", ["F"], []),
    _f("throw", "action", "t", ["t"], ["t"]),
    _f("zap", "action", "z", ["z"], ["j"]),
    # "repeat", "what is this" and "identify trap" have no default key with Modern keys (they stay in the key list)
    _f("again", "action", "a", ["a"], []),
    # ---- items
    _f("inventory", "item", "i", ["i", "mouse:middle"], ["i", "tab", "mouse:middle"]),
    _f("inv_one", "item", "I", ["I"], []),
    _f("quaff", "item", "q", ["q"], ["p"]),
    _f("read", "item", "r", ["r"], ["r"]),
    _f("eat", "item", "e", ["e"], ["b"]),
    _f("wield", "item", "w", ["w"], ["h"]),
    _f("wear", "item", "W", ["W"], []),
    _f("takeoff", "item", "T", ["T"], []),
    _f("puton", "item", "P", ["P"], []),
    _f("remove", "item", "R", ["R"], []),
    _f("drop", "item", "d", ["d"], ["k", "delete"]),
    _f("call", "item", "c", ["c"], []),              # the original c (call / name): Original keys only (see ORIGINAL_ONLY)
    _f("use", "item", None, [], ["u"]),              # the combined "use" key (frontend)
    # ---- looking
    _f("whatis", "info", "/", ["/"], []),
    _f("trap_id", "info", "^", ["^"], []),
    _f("help_orig", "info", "?", ["?"], []),
    _f("discoveries", "info", "D", ["D"], []),
    _f("cur_weapon", "info", ")", [")"], []),        # commands showing equipment / status are not in the Modern preset
    _f("cur_armor", "info", "]", ["]"], []),
    _f("cur_rings", "info", "=", ["="], []),
    _f("stats", "info", "@", ["@"], []),
    _f("last_msg", "info", "\x10", ["ctrl+p"], ["ctrl+p"]),
    _f("redraw", "info", "\x12", ["ctrl+r"], ["ctrl+r"]),
    _f("options", "info", "o", ["o"], ["o"]),
    # ---- system (save, quit, version: in the menu with Modern keys)
    _f("save", "system", "S", ["S"], []),
    _f("quit", "system", "Q", ["Q"], []),
    _f("version", "system", "v", ["v"], []),
    _f("keyref", "system", None, ["f1"], ["f1"], scope="global"),
    _f("msglog", "system", None, ["f3"], ["f3"], scope="global"),
    _f("menu", "system", None, ["f10"], ["f10"], scope="global"),
    _f("language", "system", None, ["f2"], ["f2"], scope="global"),
    # Look at the stairs (F5: move the main view to the room of the stairs seen) and centre the camera on the hero
    # again (after dragging the view). Both presets use F keys: letter keys are needed when typing a name
    _f("stairs_view", "system", None, ["f5"], ["f5"], scope="global"),
    _f("recenter", "system", None, ["f6"], ["f6"], scope="global"),
    _f("map_primary", "system", None, ["mouse:left"], ["mouse:left"], scope="map"),
    _f("map_secondary", "system", None, ["mouse:right"], ["mouse:right"], scope="map"),
)
BY_ID = {f.id: f for f in FUNCTIONS}
# Functions only in the Original keys preset: the original c "call" (that preset is "exactly like the original"). The
# Modern key list does not have it, keys bound to it in older settings files have no effect, and the pack's
# right-click menu has no "call" either.
ORIGINAL_ONLY = frozenset({"call"})
GROUPS = ("move", "action", "item", "info", "system")
PRESETS = ("modern", "original")
# Keys that cannot be rebound: Esc, digits, Alt+Enter, keys in the choice modes.
# Only with Original keys is Ctrl+C also fixed: it goes to core at any time, as in the original. With Modern keys
# Ctrl+C has no special role: it is an ordinary key, unbound by default and rebindable, and when Ctrl is chosen as the
# careful-run modifier Ctrl+C is "careful run down-right" again.
FIXED_COMMON = frozenset({"esc", "alt+enter"} | set("0123456789"))
FIXED_BY_PRESET = {"modern": FIXED_COMMON, "original": FIXED_COMMON | {"ctrl+c"}}
FIXED_TRIGGERS = FIXED_BY_PRESET["original"]          # older name: the fixed keys of Original keys (including Ctrl+C)


def fixed_triggers(preset: str) -> frozenset:
    """The triggers that cannot be rebound in this preset."""
    return FIXED_BY_PRESET.get(preset, FIXED_BY_PRESET["original"])


def default_settings() -> dict:
    import copy
    return {"preset": "modern", "overrides": {"modern": {}, "original": {}},
            "modifiers": copy.deepcopy(MOD_DEFAULTS),
            "chord_diagonals": False, "chord_window_ms": 60}


def variant_trigger(t: str, mod: str) -> str | None:
    """The trigger for direction key t with run modifier mod (Shift+w = 'W'; Ctrl+w = 'ctrl+w'; Shift+Up = 'shift+up')."""
    if not t or "mouse:" in t or "+" in t or mod not in ("shift", "ctrl", "alt"):
        return None
    if len(t) == 1:
        if t.isalpha():
            if not t.islower():
                return None
            return t.upper() if mod == "shift" else mod + "+" + t
        return None if mod == "shift" else mod + "+" + t
    return mod + "+" + t


def move_keys(fid: str, variant: str | None) -> str:
    """Direction function + variant -> original key: lower case one step, capital run, Ctrl careful run (spec 08 §2.1)."""
    k = MOVE_KEYS[fid]
    if variant == "run":
        return k.upper()
    if variant == "careful":
        return chr(ord(k) - 96)
    return k


class Bindings:
    """The bindings in effect. settings is the keys section of the settings file (a dict, see default_settings)."""

    def __init__(self, settings: dict | None = None) -> None:
        self.data = default_settings()
        if settings:
            self.load(settings)
        self.rebuild()

    # ------------------------------------------------------------ reading / writing
    def load(self, d: dict) -> None:
        if d.get("preset") in PRESETS:
            self.data["preset"] = d["preset"]
        ov = d.get("overrides")
        if isinstance(ov, dict):
            for p in PRESETS:
                src = ov.get(p)
                if isinstance(src, dict):
                    clean = {}
                    for fid, trigs in src.items():
                        if fid in BY_ID and isinstance(trigs, list) and all(
                                isinstance(t, str) for t in trigs):
                            clean[fid] = [t for t in trigs if t not in fixed_triggers(p)][:MAX_TRIGGERS]
                    self.data["overrides"][p] = clean
        mods = d.get("modifiers")
        if isinstance(mods, dict):
            for p in PRESETS:
                src = mods.get(p)
                if isinstance(src, dict):
                    for k in ("run", "careful"):
                        if src.get(k) in MODIFIERS:
                            self.data["modifiers"][p][k] = src[k]
        else:
            # Older settings files (run_modifier / careful_run_modifier shared by both presets): used for Original
            # keys only; Modern keys have no run modifier by default (holding a key walks)
            for k, kk in (("run_modifier", "run"), ("careful_run_modifier", "careful")):
                if d.get(k) in MODIFIERS[1:]:
                    self.data["modifiers"]["original"][kk] = d[k]
        for p in PRESETS:
            m = self.data["modifiers"][p]
            if m["run"] == m["careful"] and m["run"] != "none":
                m["run"], m["careful"] = MOD_DEFAULTS[p]["run"], MOD_DEFAULTS[p]["careful"]
        if isinstance(d.get("chord_diagonals"), bool):
            self.data["chord_diagonals"] = d["chord_diagonals"]
        w = d.get("chord_window_ms")
        if isinstance(w, int) and 30 <= w <= 130:
            self.data["chord_window_ms"] = w

    def to_dict(self) -> dict:
        import copy
        return copy.deepcopy(self.data)

    @property
    def preset(self) -> str:
        return self.data["preset"]

    def set_preset(self, p: str) -> None:
        self.data["preset"] = p
        self.rebuild()

    def fixed(self) -> frozenset:
        """The triggers that cannot be rebound in the current preset (with Modern keys Ctrl+C can be rebound)."""
        return fixed_triggers(self.preset)

    def defaults(self, fid: str, preset: str | None = None) -> list:
        f = BY_ID[fid]
        return list(f.modern if (preset or self.preset) == "modern" else f.original)

    def triggers(self, fid: str) -> list:
        ov = self.data["overrides"][self.preset]
        return list(ov[fid]) if fid in ov else self.defaults(fid)

    def set_triggers(self, fid: str, trigs: list) -> None:
        trigs = [t for t in trigs if t][:MAX_TRIGGERS]
        ov = self.data["overrides"][self.preset]
        if trigs == self.defaults(fid):
            ov.pop(fid, None)
        else:
            ov[fid] = trigs
        self.rebuild()

    def reset_preset(self) -> None:
        self.data["overrides"][self.preset] = {}
        self.rebuild()

    def modifier(self, which: str) -> str:
        """The current preset's run (which='run') / careful run ('careful') modifier: 'none' / 'shift' / 'ctrl' / 'alt'."""
        return self.data["modifiers"][self.preset][which]

    def set_modifier(self, which: str, mod: str) -> None:
        """which: 'run' / 'careful' (changes the current preset only). If both become the same they swap ('none' may
        be both)."""
        m = self.data["modifiers"][self.preset]
        other = "careful" if which == "run" else "run"
        if m[other] == mod and mod != "none":
            m[other] = m[which]
        m[which] = mod
        self.rebuild()

    # ------------------------------------------------------------ lookups
    def rebuild(self) -> None:
        self._global: dict[str, str] = {}
        self._map: dict[str, str] = {}
        self._cmd: dict[str, tuple[str, str | None]] = {}
        run, careful = self.modifier("run"), self.modifier("careful")
        fixed = fixed_triggers(self.preset)
        for f in FUNCTIONS:
            if not self.available(f.id):
                continue
            for t in self.triggers(f.id):
                if f.scope == "global":
                    self._global.setdefault(t, f.id)
                elif f.scope == "map":
                    self._map.setdefault(t, f.id)
                else:
                    self._cmd.setdefault(t, (f.id, None))
        for f in FUNCTIONS:                         # run variants after the plain bindings (plain bindings win a conflict)
            if f.group != "move":
                continue
            for t in self.triggers(f.id):
                for mod, var in ((run, "run"), (careful, "careful")):
                    vt = variant_trigger(t, mod)
                    if vt and vt not in fixed:
                        self._cmd.setdefault(vt, (f.id, var))

    def global_func(self, t: str) -> str | None:
        return self._global.get(t)

    def map_func(self, t: str) -> str | None:
        return self._map.get(t)

    def command(self, t: str) -> tuple[str, str | None] | None:
        """While reading a command: trigger -> (function, direction variant); None when unbound."""
        return self._cmd.get(t)

    def keys_of(self, fid: str, variant: str | None = None) -> str | None:
        f = BY_ID[fid]
        if f.group == "move":
            return move_keys(fid, variant)
        return f.keys

    def mouse_bound(self) -> dict:
        """Command functions bound to mouse buttons (independent of position: they fire on a press inside the map area)."""
        return {t: v for t, v in self._cmd.items() if "mouse:" in t}

    def first_trigger(self, fid: str) -> str | None:
        ts = self.triggers(fid)
        return ts[0] if ts else None

    # ------------------------------------------------------------ conflicts
    def occupied(self, fid_exclude: str | None = None) -> dict:
        """Every trigger in use -> (function, note); note None = bound directly, 'run' / 'careful' = taken
        automatically by a direction key."""
        out: dict[str, tuple[str, str | None]] = {}
        run, careful = self.modifier("run"), self.modifier("careful")
        fixed = fixed_triggers(self.preset)
        for f in FUNCTIONS:
            if f.id == fid_exclude:
                continue
            for t in self.triggers(f.id):
                out.setdefault(t, (f.id, None))
                if f.group == "move":
                    for mod, var in ((run, "run"), (careful, "careful")):
                        vt = variant_trigger(t, mod)
                        if vt and vt not in fixed:
                            out.setdefault(vt, (f.id, var))
        return out

    def conflict(self, fid: str, trig: str) -> tuple[str, str | None] | None:
        """Who already owns trig when binding it to fid (only within the same scope). A frontend function conflicts
        with any function."""
        f = BY_ID[fid]
        occ = self.occupied(fid_exclude=fid)
        hit = occ.get(trig)
        if hit is None and f.group == "move":
            # A new direction key automatically takes its two run combinations
            for mod in (self.modifier("run"), self.modifier("careful")):
                vt = variant_trigger(trig, mod)
                if vt and vt in occ and occ[vt][1] is None:
                    return occ[vt][0], "auto:" + vt
        if hit is None:
            return None
        other = BY_ID[hit[0]]
        if f.scope == "map" or other.scope == "map":
            if f.scope != other.scope and "mouse:" not in trig:
                return None
        return hit

    def assign(self, fid: str, slot: int, trig: str, mode: str = "move") -> None:
        """Put trig into slot `slot` of fid. mode: 'move' = take it away from its current function; 'swap' = swap the
        two (the other function gets the trigger fid had in that slot); 'keep' = ignore conflicts (only when there
        are none)."""
        mine = self.triggers(fid)
        while len(mine) <= slot:
            mine.append("")
        old = mine[slot]
        hit = self.conflict(fid, trig) if mode != "keep" else None
        if hit is not None and hit[1] is None:
            other = hit[0]
            theirs = self.triggers(other)
            if mode == "swap" and old:
                theirs = [old if x == trig else x for x in theirs]
            else:
                theirs = [x for x in theirs if x != trig]
            self.set_triggers(other, theirs)
        mine[slot] = trig
        self.set_triggers(fid, [t for t in mine if t])

    def clear(self, fid: str, slot: int) -> None:
        mine = self.triggers(fid)
        if slot < len(mine):
            del mine[slot]
        self.set_triggers(fid, mine)

    def unbound(self) -> list:
        """Functions without any trigger (marked red in the key settings). Those without a default key in the Modern
        preset do not count."""
        return [f.id for f in FUNCTIONS if not self.triggers(f.id) and self.defaults(f.id)]

    def available(self, fid: str) -> bool:
        """Whether this function exists in the current key preset (Modern keys lack those in ORIGINAL_ONLY)."""
        return not (fid in ORIGINAL_ONLY and self.preset == "modern")


# ================================================================ hold to walk

HOLD_DELAY = 0.2          # walking starts after holding this long (shorter makes ordinary taps,
                          # which often last over 0.1 s, count as walking)
WALK_RATE = 12.0          # default walking speed in steps per second (adjustable 5-20 on the General settings page)


class HoldRunner:
    """Direction keys: "tap to take one step, hold to walk" (in both presets). System key repeat is not used.

    - Nothing is sent when a direction key goes down; releasing it within HOLD_DELAY = one step (a lower-case
      direction key is sent).
    - Holding longer than HOLD_DELAY = walking: **ordinary single-step move keys** are sent one by one at a fixed rate
      (WALK_RATE steps / second) and walking stops as soon as the key is released. The recording only holds single
      steps. Whether to turn before a step and whether to stop after it is decided by the frontend from what is
      visible on screen (ControlsMixin._walk_step); once stopped, nothing more is sent until the key is released.
    - Optional "two direction keys together make a diagonal" (off by default): after the first direction key goes
      down, wait chord_window; a perpendicular direction key pressed within that window makes the diagonal.
    Time is passed in by the caller (seconds), which makes testing easy."""

    def __init__(self) -> None:
        self.pending = None        # dict: fid, t, keys (the triggers held), walking, stopped, next, steps, under, prev
        self.chord = False
        self.chord_window = 0.06
        self.rate = WALK_RATE      # steps per second (the Session sets it from the settings)

    def configure(self, chord: bool, window_ms: int) -> None:
        self.chord = chord
        self.chord_window = window_ms / 1000.0

    def active(self) -> bool:
        return self.pending is not None

    def walking(self) -> bool:
        return self.pending is not None and self.pending["walking"]

    def period(self) -> float:
        """Interval between walking steps (seconds)."""
        return 1.0 / max(1.0, float(self.rate or WALK_RATE))

    def cancel(self) -> None:
        self.pending = None

    def _new(self, fid: str, trig: str, now: float) -> dict:
        return {"fid": fid, "t": now, "keys": {trig}, "walking": False, "stopped": False,
                "next": 0.0, "due": None, "steps": 0, "under": None, "prev": None}

    def press(self, fid: str, trig: str, now: float) -> str | None:
        """An ordinary direction key went down (while reading a command). Returns a step to send right now (when the
        tap of another direction key is cut short), or None."""
        p = self.pending
        if p is not None and not p["walking"]:
            if self.chord and now - p["t"] <= self.chord_window and len(p["keys"]) == 1:
                d = _combine(p["fid"], fid)
                if d is not None:
                    p["fid"] = d
                    p["keys"].add(trig)
                    return None
            out = p["fid"]                         # the previous key was not decided yet: treat it as a tap
            self.pending = self._new(fid, trig, now)
            return out
        self.pending = self._new(fid, trig, now)
        return None

    def release(self, trig: str, now: float) -> str | None:
        """Released. Returns the "one step" function to send (a tap), or None. Releasing while walking = stop at once."""
        p = self.pending
        if p is None or trig not in p["keys"]:
            return None
        p["keys"].discard(trig)
        if p["keys"]:
            return None
        self.pending = None
        if not p["walking"]:
            return p["fid"]
        return None

    def stop(self) -> None:
        """Walking stopped by itself (no more steps until the key is released)."""
        if self.pending is not None:
            self.pending["stopped"] = True

    def poll(self, now: float, idle: bool) -> str | None:
        """Called on a timer. idle = core is waiting for a command and no --More-- / popup is on screen. Returns the
        direction function to step with right now, or None."""
        p = self.pending
        if p is None or not idle or p["stopped"]:
            return None
        period = 1.0 / self.rate
        if not p["walking"]:
            if now - p["t"] >= HOLD_DELAY:
                p["walking"] = True
                p["due"] = now
                p["next"] = now + period
                return p["fid"]
            return None
        if now < p["next"] - 0.0005:      # within half a millisecond counts as on time (avoids being a frame late when frame and step times nearly coincide)
            return None
        # Each step follows an exact schedule (due = when this step "should" happen, not the moment this frame woke
        # up), and the animation is timed from due (session._animate), so waking a little late neither adds up errors
        # nor leaves pauses between steps.
        # When more than half a step behind (a hiccup), restart from now instead of sending the missed steps at once.
        due = p["next"]
        if now - due > 0.5 * period:
            due = now
        p["due"] = due
        p["next"] = due + period
        return p["fid"]


def _combine(a: str, b: str) -> str | None:
    pair = {a, b}
    table = {frozenset(("up", "left")): "upleft", frozenset(("up", "right")): "upright",
             frozenset(("down", "left")): "downleft", frozenset(("down", "right")): "downright"}
    return table.get(frozenset(pair))
