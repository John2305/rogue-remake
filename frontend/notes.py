"""Item notes (a frontend feature). Does not depend on pygame.

The original can only "call" (`c`) an item in the pack, and once it is used up the name cannot be changed. A note is
something else: one note per kind of item (a kind of potion, scroll, ring, wand / staff), stored separately from the
original's names.

- Notes live in the frontend only: no keys are sent to core and nothing goes into the recording; they are saved with
  the game in a side file next to the save, `<save name>.notes.json`, restored on loading (and deleted together with
  the save), and cleared for a new game.
- The key is the **look** of the kind (potion colour, scroll title, ring stone, wand material: `InvLine.appearance`,
  the same as appearance in `view().discoveries`). Within a game looks and kinds match one to one, so the look acts as
  the kind's number for this game; it is something the player has already seen in the name, so nothing the player
  does not know is revealed (real names are never listed before they are known).

Display names are kept across games per kind and given in the codex (frontend/codex.py); "last used" is recorded
separately (frontend/usage.py). Only the notes the player writes are here. Older saves with a per-game display name
(disp) have it merged into the start of the note (or used as the note when it is empty), so nothing the player wrote
is lost.
"""

from __future__ import annotations

import json

NOTE_TYPES = ("!", "?", "=", "/")
# The pack's right-click menu offers "note" for every item. Weapons and armor use the kind name (always shown in the
# name), food is split into rations / fruit, and the amulet has one note. They are not part of the original's D
# command and only appear under "All" and "Other" in the discoveries list.
OTHER_TYPES = (")", "]", ":", ",")
ALL_TYPES = NOTE_TYPES + OTHER_TYPES
KINDS = ("potion", "scroll", "ring", "wand", "staff", "weapon", "armor", "food", "amulet")
TYPE_KINDS = {"!": ("potion",), "?": ("scroll",), "=": ("ring",), "/": ("wand", "staff"),
              ")": ("weapon",), "]": ("armor",), ":": ("food",), ",": ("amulet",)}
MAX_NOTE = 60                    # maximum display width of a note (full-width characters such as CJK count 2, ASCII 1)
SUFFIX = ".notes.json"           # the side file next to the save


def disp_width(s: str) -> int:
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def fit_width(s: str, limit: int = MAX_NOTE) -> str:
    """Cut to a display width of at most limit (never splitting a full-width character)."""
    out, w = [], 0
    for c in s:
        cw = disp_width(c)
        if w + cw > limit:
            break
        out.append(c)
        w += cw
    return "".join(out)


def note_key(type_char: str, appearance: str) -> str | None:
    if type_char not in ALL_TYPES or not appearance:
        return None
    return type_char + ":" + appearance


def other_appearance(line) -> str:
    """The "kind" of weapons, armor, food and the amulet: only what is visible in the name (the kind name of weapons /
    armor, whether it is a fruit)."""
    t = getattr(line, "type_char", "")
    a = getattr(getattr(line, "name_record", None), "args", None)
    a = a if isinstance(a, dict) else {}
    if t in (")", "]"):
        w = getattr(a.get("name"), "args", None)
        return w.get("s", "") if isinstance(w, dict) else ""
    if t == ":":
        return "fruit" if "fruit" in a else "food"
    if t == ",":
        return "amulet"
    return ""


def line_key(line) -> str | None:
    """The note key of the kind an item in the pack belongs to (every type has one); None when the kind cannot be told."""
    t = getattr(line, "type_char", "")
    if t in OTHER_TYPES:
        return note_key(t, other_appearance(line))
    return note_key(t, getattr(line, "appearance", ""))


def kind_of_line(line) -> str:
    """The kind recorded in a note entry: potion / scroll / ring / wand / staff / weapon / armor / food / amulet."""
    t = getattr(line, "type_char", "")
    k = {"!": "potion", "?": "scroll", "=": "ring", ")": "weapon", "]": "armor", ":": "food",
         ",": "amulet"}.get(t)
    return k or stick_kind_of(line)


def stick_kind_of(line) -> str:
    a = getattr(getattr(line, "name_record", None), "args", None)
    k = a.get("kind") if isinstance(a, dict) else None
    return k if k in ("wand", "staff") else "wand"


class Notes:
    """{key: {"t": type character, "app": look, "kind": kind, "text": note}}; an entry whose note becomes empty is removed."""

    def __init__(self, items: dict | None = None) -> None:
        self.items: dict[str, dict] = dict(items or {})

    def __bool__(self) -> bool:
        return bool(self.items)

    def get(self, key: str | None) -> str | None:
        if key is None:
            return None
        e = self.items.get(key)
        return (e.get("text") or None) if e else None

    def for_line(self, line) -> str | None:
        return self.get(line_key(line))

    def _put(self, key: str, kind: str, field: str, value: str) -> None:
        t, app = key.split(":", 1)
        e = dict(self.items.get(key) or {"t": t, "app": app, "kind": kind})
        e["kind"] = e.get("kind") or kind
        if value:
            e[field] = value
        else:
            e.pop(field, None)
        if e.get("text"):
            self.items[key] = e
        else:
            self.items.pop(key, None)

    def set(self, key: str, text: str, kind: str) -> None:
        """Write a note (empty text = delete the note)."""
        self._put(key, kind, "text", fit_width(text.strip()))

    def set_for_line(self, line, text: str) -> None:
        key = line_key(line)
        if key is None:
            return
        self.set(key, text, kind_of_line(line))

    def to_json(self, extra: dict | None = None) -> str:
        """The side file's content; extra: frontend state saved along with it (the strength breakdown and status tags
        "stats", etc.)."""
        d = {"version": 3, "notes": self.items}
        d.update(extra or {})
        return json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True)

    @staticmethod
    def from_json(s: str) -> "Notes":
        """Read the side file; malformed entries are dropped (a damaged file gives empty notes and does not affect loading)."""
        try:
            d = json.loads(s)
            src = d.get("notes", {}) if isinstance(d, dict) else {}
        except (ValueError, AttributeError):
            return Notes()
        out = {}
        if isinstance(src, dict):
            for k, e in src.items():
                if not (isinstance(k, str) and isinstance(e, dict)):
                    continue
                t, app = (k.split(":", 1) + [""])[:2]
                text = e.get("text")
                disp = e.get("disp")
                kind = e.get("kind")
                text = text.strip() if isinstance(text, str) else ""
                disp = disp.strip() if isinstance(disp, str) else ""
                if disp:                    # an older save's per-game display name: merged into the start of the note
                    from .i18n.ui_zh import NOTE_JOIN
                    text = disp + (NOTE_JOIN + text if text else "")
                text = fit_width(text)
                if note_key(t, app) == k and text and kind in TYPE_KINDS.get(t, ()):
                    out[k] = {"t": t, "app": app, "kind": kind, "text": text}
        return Notes(out)
