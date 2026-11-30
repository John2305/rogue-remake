"""Which kind each trap is: the frontend remembers the kind of trap on each cell, only to choose the icon on the map.
Does not depend on pygame.

All traps on the original map share the character ^, but searching, identifying and stepping on them name the kind in
the messages, so the player does learn the kind. Traps whose kind the player knows are drawn by kind (eight images,
trap_door ... trap_myst); the others use the generic one (trap).

Rules, using only what the player can see (message ids and arguments, the original keys sent, screen characters, the
status tags on the status line); it never reads the truth, sends no keys and is not recorded:

1. Found by searching (message search.trap, argument trap = the name): the cell = a newly shown ^ among the hero's 8
   neighbours after this step. The original command.c search() scans top to bottom, left to right, gives one message
   per find and stops counting when it finds something, so the messages of a step match the new ^ sorted by row, then
   column. If the numbers of messages and cells differ, nothing is recorded.
2. Identified (message trapid, argument trap): the cell = the hero's position + the direction key sent.
3. Stepped on (STEP_MSGS: bear trap, sleeping gas, arrow, poison dart, rust, mysterious): the cell = where the hero
   stands right now. A trapdoor drops to the next level, the old cell is never seen again, so it is not recorded.
4. **Rules 1 and 2 are not applied while hallucinating**: the names in the messages are random then (the original's
   tr_name[rnd(NTRAPS)]). The "hallucinating" tag before or after the step both count. Rule 3 still applies (the
   effect of stepping on it is real).
5. A teleport trap gives no message when stepped on. It is recorded only when all four hold: this step was a single
   move; no trap message at all; the hero is no longer next to the old position; the cell the hero was walking to now
   shows ^. It is not recorded with the "levitating" or "confused" tag (levitation never triggers traps, confusion
   does not go where the key says).
6. **When unsure, do not record** (draw the generic one): traps revealed by magic mapping, cases where the rules above
   do not match. Cleared on a new level; kept in the save's side file as "traps", rebuilt by replaying the recording
   for older saves / watching (rebuild).
"""

from __future__ import annotations

from .rust import _hero, msg_ids

UNKNOWN = "trap"
BY_NAME = {
    "a trapdoor": "trap_door",
    "an arrow trap": "trap_arrow",
    "a sleeping gas trap": "trap_sleep",
    "a beartrap": "trap_bear",
    "a teleport trap": "trap_telep",
    "a poison dart trap": "trap_dart",
    "a rust trap": "trap_rust",
    "a mysterious trap": "trap_myst",
}
KINDS = tuple(BY_NAME.values())
NAME_OF = {v: k for k, v in BY_NAME.items()}      # icon name -> the original's name (named in hover / click info)
NAME_MSGS = ("search.trap", "trapid")
STEP_MSGS = {
    "trap.bear": "trap_bear",
    "trap.sleep": "trap_sleep",
    "trap.arrow.hit": "trap_arrow", "trap.arrow.miss": "trap_arrow", "trap.arrow.kill": "trap_arrow",
    "trap.dart.hit": "trap_dart", "trap.dart.miss": "trap_dart", "trap.dart.kill": "trap_dart",
    "trap.rust": "trap_rust",
}
STEP_MSGS.update({"trap.myst.%d" % k: "trap_myst" for k in range(11)})
MOVE_KEYS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1), "y": (-1, -1), "u": (-1, 1), "b": (1, -1),
             "n": (1, 1)}
NEAR = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)]


def _at(screen, y: int, x: int) -> str:
    if 1 <= y <= 22 and 0 <= x < 80 and y < len(screen):
        row = screen[y]
        return row[x] if x < len(row) else " "
    return " "


def named(res, msg_id: str) -> list:
    """The trap names carried by the messages with id msg_id this step (in order); None for one whose name cannot be read."""
    out = []
    for mr in getattr(res, "message_records", None) or ():
        for part in getattr(mr, "parts", ()) or ():
            r = getattr(part, "rec", None)
            if r is None or getattr(part, "split", "") == "tail" or getattr(r, "id", None) != msg_id:
                continue
            v = (getattr(r, "args", None) or {}).get("trap")
            a = getattr(v, "args", None)
            s = a.get("s") if isinstance(a, dict) else (v if isinstance(v, str) else None)
            out.append(s if isinstance(s, str) else None)
    return out


def body_of(keys: str) -> tuple:
    """Original keys -> (the part after a leading count, whether there was a count)."""
    k = keys or ""
    i = 0
    while i < len(k) and k[i].isdigit():
        i += 1
    return k[i:], i > 0


class TrapTracker:
    def __init__(self) -> None:
        self.level = None
        self.cells: dict = {}           # (row, column) -> icon name (trap_door ... trap_myst)

    def copy(self) -> "TrapTracker":
        t = TrapTracker()
        t.level = self.level
        t.cells = dict(self.cells)
        return t

    def icon_at(self, y: int, x: int) -> str:
        """Which image the trap on this cell uses: its kind when recorded, otherwise the generic one."""
        return self.cells.get((y, x), UNKNOWN)

    def name_at(self, y: int, x: int):
        """The original's name ("a trapdoor", ...) when the player knows the kind of the trap on this cell; None when
        not. The same records as the map icons."""
        return NAME_OF.get(self.cells.get((y, x)))

    def update(self, old_view, new_view, res, keys: str = "", tags=()) -> None:
        """Settle after a step. keys = all original keys sent for this command since the command key was read; tags =
        the status tags on the status line before and after this step ("halu" hallucinating, "levit" levitating,
        "confused" confused)."""
        if new_view is None:
            return
        level = getattr(getattr(new_view, "status", None), "level", None)
        if level != self.level:
            self.level = level
            self.cells = {}
            return
        if old_view is None or res is None:
            return
        nscr, oscr = new_view.screen, old_view.screen
        h0, h1 = _hero(old_view), _hero(new_view)
        ids = msg_ids(res)
        halu = "halu" in tags
        body, counted = body_of(keys)
        # 3 stepped on: the cell underfoot
        if h1 is not None:
            for mid in ids:
                kind = STEP_MSGS.get(mid)
                if kind is not None:
                    self.cells[h1] = kind
        # 1 found by searching: new ^ around the hero, matched to the messages in row, column order
        found = named(res, "search.trap")
        if found and h1 is not None and h1 == h0 and not halu:
            new = sorted((h1[0] + dy, h1[1] + dx) for dy, dx in NEAR
                         if _at(nscr, h1[0] + dy, h1[1] + dx) == "^" and _at(oscr, h1[0] + dy, h1[1] + dx) != "^")
            if len(new) == len(found):
                for cell, name in zip(new, found):
                    kind = BY_NAME.get(name)
                    if kind is not None:
                        self.cells[cell] = kind
        # 2 identified: the hero's position + the direction key
        ident = named(res, "trapid")
        if len(ident) == 1 and h1 is not None and h1 == h0 and not halu and body[:1] == "^":
            d = MOVE_KEYS.get(body[1:2])
            kind = BY_NAME.get(ident[0])
            if d is not None and kind is not None:
                cell = (h1[0] + d[0], h1[1] + d[1])
                if _at(nscr, *cell) == "^":
                    self.cells[cell] = kind
        # 5 teleport trap: no message, recorded only when all four hold
        if h0 is not None and h1 is not None and not counted and len(body) == 1 and body in MOVE_KEYS \
                and not any(str(i).startswith("trap.") for i in ids if i) \
                and "levit" not in tags and "confused" not in tags:
            d = MOVE_KEYS[body]
            target = (h0[0] + d[0], h0[1] + d[1])
            far = max(abs(h1[0] - h0[0]), abs(h1[1] - h0[1])) > 1
            if far and _at(nscr, *target) == "^" and target not in self.cells:
                self.cells[target] = "trap_telep"

    # ------------------------------------------------------------ kept in the save's side file
    def trivial(self) -> bool:
        return not self.cells

    def to_dict(self) -> dict:
        return {"level": self.level, "cells": [[y, x, k] for (y, x), k in sorted(self.cells.items())]}

    @staticmethod
    def from_dict(d) -> "TrapTracker":
        t = TrapTracker()
        if not isinstance(d, dict):
            return t
        t.level = d.get("level") if isinstance(d.get("level"), int) else None
        for it in d.get("cells") or ():
            try:
                y, x, k = int(it[0]), int(it[1]), it[2]
                if 1 <= y <= 22 and 0 <= x < 80 and k in KINDS:
                    t.cells[(y, x)] = k
            except (TypeError, ValueError, IndexError):
                continue
        return t


def rebuild(recording_json: str) -> TrapTracker:
    """Older saves (no "traps" in the side file): rebuilt by replaying the same recording, the same result as during
    play (core's public replay_steps; the status tags are worked out by the replay too)."""
    from core import Recording, replay_steps
    from .i18n import records
    from .tracker import StatTracker
    rec = Recording.from_json(recording_json)
    steps = replay_steps(rec)
    g, _ = next(steps)
    v = g.view()
    t = TrapTracker()
    t.update(None, v, None)
    st = StatTracker.start(v)
    kind = g.waiting.kind
    keys = ""
    for (g, res), chunk in zip(steps, rec.chunks):
        keys = chunk if kind == "command" else keys + chunk
        nv = g.view()
        tags0 = set(st.tags)
        st.update(v, nv, records.step_messages(res))
        t.update(v, nv, res, keys, tags0 | set(st.tags))
        v = nv
        kind = g.waiting.kind
    return t
