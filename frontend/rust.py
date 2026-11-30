"""How often the armor has rusted: counted by the frontend itself, only to choose the armor icon in the equipment bar /
pack (not rusted, rusted once, twice, three times or more). Does not depend on pygame.

Rules:
- Each message rust.weaker (hit by an aquator, stepping on a rust trap): the armor being worn gets rust + 1, at most 3.
- Each message scr.enchant_armor (reading an enchant armor scroll, the armor glows): the armor being worn gets rust - 1,
  at least 0.
- Protected armor (rust.vanish), leather armor, no armor: no rust.weaker message, nothing counted.

Only what the player can see is used: these two messages, which armor the equipment bar shows as worn, the pack
letters and armor kinds. It never reads the truth, sends no keys and is not recorded; it is kept in the save's side
file ("rust"), rebuilt by replaying the recording for older saves (rebuild). No rust is drawn on the hero.

The count follows the armor:
- In the pack: by pack letter (an item's letter never changes in the original).
- Dropped on the floor: when the letter leaves the pack, the count is recorded at the cell the hero stood on (this
  level); picking up the same kind of armor on the same cell later continues the count.
- Cases it cannot follow (the count starts again from 0): the armor thrown (landing on another cell), picked up by a
  monster and dropped again, a new level (in the original every trip up or down is a new level, and the floor items
  are gone anyway).
"""

from __future__ import annotations

RUST_MAX = 3
RUST_MSG = "rust.weaker"
ENCHANT_MSG = "scr.enchant_armor"


def rust_after(count: int, msg_id: str) -> int:
    if msg_id == RUST_MSG:
        return min(RUST_MAX, count + 1)
    if msg_id == ENCHANT_MSG:
        return max(0, count - 1)
    return count


def msg_ids(res) -> list:
    """This step's message ids (in order)."""
    out = []
    for mr in getattr(res, "message_records", None) or ():
        for part in getattr(mr, "parts", ()) or ():
            r = getattr(part, "rec", None)
            if r is not None and getattr(part, "split", "") != "tail":
                out.append(getattr(r, "id", None))
    return out


def _armor_kind(line):
    from .itemicons import kind_key
    if getattr(line, "type_char", "") != "]":
        return None
    k = kind_key(line)
    return k[1] if k is not None else "?"


def _hero(view):
    scr = getattr(view, "screen", None) or ()
    for y in range(1, min(23, len(scr))):
        x = scr[y].find("@")
        if x >= 0:
            return (y, x)
    return None


class RustTracker:
    def __init__(self) -> None:
        self.level = None
        self.pack: dict = {}        # pack letter -> {"kind": armor kind, "n": times rusted}
        self.floor: list = []       # dropped on this level's floor: {"pos": [row, column], "kind": ..., "n": ...}

    def copy(self) -> "RustTracker":
        t = RustTracker()
        t.level = self.level
        t.pack = {k: dict(v) for k, v in self.pack.items()}
        t.floor = [dict(f) for f in self.floor]
        return t

    def count(self, line) -> int:
        """How many times this armor has rusted (0..3); 0 for anything else or unrecorded armor."""
        e = self.pack.get(getattr(line, "letter", None))
        if e is None or e["kind"] != _armor_kind(line):
            return 0
        return e["n"]

    def update(self, old_view, new_view, res) -> bool:
        """Settle after a step. Returns whether the armor being worn rusted once more this step (for the equipment-bar flash)."""
        if new_view is None:
            return False
        level = getattr(getattr(new_view, "status", None), "level", None)
        new_level = level != self.level
        if new_level:
            self.level = level
            self.floor = []
        here = _hero(new_view) or (_hero(old_view) if old_view is not None else None)
        armors = {l.letter: _armor_kind(l) for l in new_view.inventory if l.type_char == "]"}
        # Left the pack: recorded at the cell underfoot
        for letter in list(self.pack):
            e = self.pack[letter]
            if armors.get(letter) != e["kind"]:
                del self.pack[letter]
                if e["n"] > 0 and here is not None and not new_level:
                    self.floor = [f for f in self.floor if tuple(f["pos"]) != tuple(here) or f["kind"] != e["kind"]]
                    self.floor.append({"pos": [here[0], here[1]], "kind": e["kind"], "n": e["n"]})
        # New in the pack: continue the count if this cell recorded the same kind of armor
        old_letters = {l.letter for l in old_view.inventory if l.type_char == "]"} if old_view is not None else set()
        for letter, kind in armors.items():
            if letter in self.pack or letter in old_letters or here is None:
                continue
            for f in self.floor:
                if tuple(f["pos"]) == tuple(here) and f["kind"] == kind:
                    self.pack[letter] = {"kind": kind, "n": f["n"]}
                    self.floor.remove(f)
                    break
        # this step's messages
        rusted = False
        worn = next((l for l in new_view.inventory if l.in_use == "armor" and l.type_char == "]"), None)
        for mid in msg_ids(res):
            if mid not in (RUST_MSG, ENCHANT_MSG) or worn is None:
                continue
            kind = _armor_kind(worn)
            e = self.pack.get(worn.letter)
            n0 = e["n"] if e is not None and e["kind"] == kind else 0
            n1 = rust_after(n0, mid)
            if mid == RUST_MSG:
                rusted = True
            if n1 > 0:
                self.pack[worn.letter] = {"kind": kind, "n": n1}
            else:
                self.pack.pop(worn.letter, None)
        return rusted

    # ------------------------------------------------------------ kept in the save's side file
    def trivial(self) -> bool:
        return not self.pack and not self.floor

    def to_dict(self) -> dict:
        return {"level": self.level, "pack": {k: dict(v) for k, v in self.pack.items()},
                "floor": [dict(f) for f in self.floor]}

    @staticmethod
    def from_dict(d) -> "RustTracker":
        t = RustTracker()
        if not isinstance(d, dict):
            return t
        t.level = d.get("level") if isinstance(d.get("level"), int) else None
        for k, e in (d.get("pack") or {}).items():
            try:
                n = int(e["n"])
                if isinstance(k, str) and len(k) == 1 and isinstance(e["kind"], str) and 0 < n <= RUST_MAX:
                    t.pack[k] = {"kind": e["kind"], "n": n}
            except (KeyError, TypeError, ValueError):
                continue
        for f in d.get("floor") or ():
            try:
                pos = [int(f["pos"][0]), int(f["pos"][1])]
                n = int(f["n"])
                if isinstance(f["kind"], str) and 0 < n <= RUST_MAX:
                    t.floor.append({"pos": pos, "kind": f["kind"], "n": n})
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        return t


def rebuild(recording_json: str) -> RustTracker:
    """Older saves (no "rust" in the side file): rebuilt by replaying the same recording, the same result as counting
    during play (core's public replay_steps)."""
    from core import Recording, replay_steps
    steps = replay_steps(Recording.from_json(recording_json))
    g, _ = next(steps)
    v = g.view()
    t = RustTracker()
    t.update(None, v, None)
    for g, res in steps:
        nv = g.view()
        t.update(v, nv, res)
        v = nv
    return t
