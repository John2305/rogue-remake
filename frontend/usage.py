"""This game's use records. Does not depend on pygame.

- `confirmed`: look -> kind confirmed in this game by a unique message (codex.UNIQUE) or by "a visible change that
  belongs to one kind only". Kinds the game identifies itself need no record (`view()` has them already).
- `uses`: the last use of each look: the turn, the messages that appeared (stored as records rather than text, so
  they still show after switching language), and codes for the visible changes when there was no message. Each use
  replaces the previous one; notes only hold what the player wrote.
- `shown_name()`: the name shown in the pack / equipment bar / hover / lists / menu titles / discoveries.
  The message area, message log, tombstone and game log do not go through it; they are verbatim original text.

Uses only the screen, the pack, `discoveries`, this step's message ids and the original keys sent; it never reads the
truth, sends no keys and is not recorded. While watching nothing is recorded and no display names are used. Kept in the
save's side file as "confirmed" and "uses"; older saves without them start empty.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

from core import Rec

from . import codex as C
from .notes import line_key

USE_CMDS = {"q": "!", "r": "?", "z": "/", "P": "="}
DIRS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1), "y": (-1, -1), "u": (-1, 1), "b": (1, -1),
        "n": (1, 1)}
MONSTER_NAMES = {ch: m[0] for ch, m in C.rules.MONSTERS.items()}


def _hero(view):
    return C._hero(view) if view is not None else None


def visible_monsters(view) -> dict:
    """Visible monster letters {(y, x): letter} (screen characters and view().visible only)."""
    out = {}
    for (y, x) in getattr(view, "visible", None) or ():
        if 1 <= y <= 22:
            row = view.screen[y]
            ch = row[x] if x < len(row) else " "
            if "A" <= ch <= "Z":
                out[(y, x)] = ch
    return out


def zap_target(view, hero, d):
    """The first visible monster in the direction a wand is zapped: ((y, x), letter) or None (from the visible screen only)."""
    if hero is None or d not in DIRS:
        return None
    dy, dx = DIRS[d]
    mons = visible_monsters(view)
    y, x = hero
    for _ in range(80):
        y, x = y + dy, x + dx
        if not (1 <= y <= 22 and 0 <= x < 80):
            return None
        if (y, x) in mons:
            return (y, x), mons[(y, x)]
        row = view.screen[y]
        if (row[x] if x < len(row) else " ") in ("|", "-", " "):
            return None
    return None


def _count(view, t: str, app: str) -> int:
    n = 0
    for l in view.inventory:
        if l.type_char == t and l.appearance == app:
            a = getattr(l.name_record, "args", {}) or {}
            n += a.get("n", 1) if isinstance(a.get("n"), int) else 1
    return n


def _known(view, t: str, app: str) -> str | None:
    for d in (view.discoveries or {}).get(t, ()):
        if d.get("appearance") == app and d.get("name"):
            return d["name"]
    return None


class UseTracker:
    def __init__(self) -> None:
        self.confirmed: dict = {}       # {note key: kind's English name}
        self.uses: dict = {}            # {note key: {"turn": turn, "msgs": [records], "seen": [[code, ...], ...]}}
        self.cur = None                 # the use in progress (not saved)

    def copy(self) -> "UseTracker":
        u = UseTracker()
        u.confirmed = dict(self.confirmed)
        u.uses = {k: dict(v) for k, v in self.uses.items()}
        return u

    def trivial(self) -> bool:
        return not self.confirmed and not self.uses

    # ------------------------------------------------------------ starting and settling a use
    def begin(self, game, view, chunks, line, turn: int) -> None:
        """The player chose an unidentified item at the "quaff / read / zap / put on" item question: remember what is
        visible before the use. chunks: the original keys sent for this command so far (in chunks)."""
        if self.cur is not None or game is None or game.waiting.kind != "item" or line is None:
            return                          # this use is already being tracked (e.g. an identify scroll then asks which item)
        keys = "".join(chunks)
        cmd = keys.lstrip("0123456789")[:1]
        want = USE_CMDS.get(cmd)
        if want is None or line.type_char != want:
            return
        args = getattr(line.name_record, "args", {}) or {}
        key = line_key(line)
        if key is None or "real" in args:
            return
        d = None
        if cmd == "z":
            for c in keys.lstrip("0123456789")[1:]:
                if c in DIRS:
                    d = c
                    break
        hero = _hero(view)
        st = view.status
        self.cur = {"key": key, "t": line.type_char, "app": line.appearance, "cmd": cmd, "turn": turn,
                    "hero": hero, "mons": visible_monsters(view), "msgs": [], "ids": [],
                    "status": (st.str, st.arm), "count": _count(view, line.type_char, line.appearance),
                    "target": zap_target(view, hero, d) if cmd == "z" else None}

    def after_step(self, game, view, step_msgs, ids) -> None:
        """After a step: collect the messages that appeared during this use; when the command has ended, settle it
        (record "last used", confirm by unique messages). step_msgs: this step's Msgs (everything except questions);
        ids: the ids of all message parts of this step."""
        u = self.cur
        if u is None:
            return
        from .session import is_prompt, msg_ids
        from .i18n import text
        u["ids"].extend(ids)
        for m in step_msgs:
            if is_prompt(m) or not text(m).strip() or "ring.on" in msg_ids(m) or _monster_attack(m):
                continue                    # only what really happened; "you put on ..." is just a confirmation, and a
            u["msgs"].append(m)             # monster hitting you in the same turn is not produced by this use
        if not (game.over or game.waiting.kind == "command"):
            return                          # still inside this use (choosing a direction, a name box, ...)
        self.cur = None
        if game.over:
            return
        seen = [] if u["msgs"] else self._seen(u, view)
        from .tracker import rec_to_json
        # The turn is the one the status line shows after the step that used it up (game.turn), not the one before
        # (otherwise using something first thing in a game would say turn 0)
        self.uses[u["key"]] = {"turn": game.turn, "msgs": [[m.text, rec_to_json(m.rec)] for m in u["msgs"]],
                               "seen": seen}
        if _known(view, u["t"], u["app"]):
            self.confirmed.pop(u["key"], None)
            return                          # this use made the game identify it
        kind = self._confirm(u, view)
        if kind is not None:
            self.confirmed[u["key"]] = kind

    def _confirm(self, u, view) -> str | None:
        """Confirm the kind from the unique message table (codex.UNIQUE) and the three "visible change that belongs to
        one kind only" cases; returns None when it cannot be confirmed."""
        cat = C.TYPE_CAT[u["t"]]
        ids = u["ids"]
        for i in ids:
            hit = C.UNIQUE.get(i)
            if hit is not None and hit[0] == cat:
                return hit[1]
        used = _count(view, u["t"], u["app"]) < u["count"]
        if u["cmd"] == "q" and used:
            # potion of monster detection: only when this step has no message from the potion itself (other messages in
            # the same step, such as a monster hitting you, do not matter)
            if not any(i and (i.startswith(C.POTION_OWN_PREFIX) or i in C.POTION_OWN) for i in ids):
                return "monster detection"
        if u["cmd"] == "r" and used:
            # scroll of teleportation: no message from the scroll itself, and the position changed
            if not any(i and i.startswith(C.SCROLL_OWN_PREFIX) for i in ids) and \
                    u["hero"] is not None and _hero(view) not in (None, u["hero"]):
                return "teleportation"
        if u["cmd"] == "P" and "ring.on" in ids:
            # ring of add strength: strength changed in the step it was put on and no other message this step changes
            # strength; unchanged strength (at a limit) recognises nothing
            if view.status.str != u["status"][0] and not any(i in C.STR_MSGS for i in ids):
                return "add strength"
        return None

    def _seen(self, u, view) -> list:
        """Visible changes when there was no message (only the phenomenon, never the effect's name): a list of codes."""
        out = []
        hero = _hero(view)
        if u["hero"] is not None and hero is not None and hero != u["hero"]:
            out.append(["moved"])
        mons = visible_monsters(view)
        if hero is not None:
            tpos = u["target"][0] if u["target"] is not None else None
            for (y, x), ch in sorted(mons.items()):
                if (y, x) != tpos and max(abs(y - hero[0]), abs(x - hero[1])) == 1 and \
                        u["mons"].get((y, x)) != ch and ch not in u["mons"].values():
                    out.append(["monster"])
                    break
        tgt = u["target"]
        if tgt is not None:
            (ty, tx), ch = tgt
            now = mons.get((ty, tx))
            near = [c for (y, x), c in mons.items() if max(abs(y - ty), abs(x - tx)) <= 1]
            if now is not None and now != ch:
                out.append(["changed", now])
            elif now is None and ch not in near:
                out.append(["vanished"])
        if u["cmd"] == "P":
            st = view.status
            for key, a, b in zip(("str", "arm"), u["status"], (st.str, st.arm)):
                if a != b:
                    out.append(["stat", key, a, b])
        if not out:
            out.append(["none"])
        return out

    # ------------------------------------------------------------ content for the screen
    def last_use(self, key: str | None) -> list:
        """"Last used": [("use.last", {...}), message Msg ...]; [] when never used."""
        e = self.uses.get(key) if key else None
        if not e:
            return []
        return [("use.last", {"turn": e.get("turn", 0), "what": self.use_text(e)})]

    def use_text(self, e) -> str:
        from .i18n import Msg, text, ui
        from .tracker import rec_from_json
        parts = []
        for m in e.get("msgs") or ():
            try:
                parts.append(text(Msg(m[0], rec_from_json(m[1]))).strip())
            except Exception:
                continue
        if not parts:
            for s in e.get("seen") or ():
                code = s[0] if s else ""
                if code == "moved":
                    parts.append(ui("note.auto.moved"))
                elif code == "monster":
                    parts.append(ui("note.auto.monster"))
                elif code == "vanished":
                    parts.append(ui("note.auto.vanished"))
                elif code == "changed" and len(s) > 1 and s[1] in MONSTER_NAMES:
                    from .i18n import render
                    parts.append(ui("note.auto.changed",
                                    name=render(Rec("w", {"c": "monster", "s": MONSTER_NAMES[s[1]]}))))
                elif code == "stat" and len(s) >= 4:
                    parts.append(ui("note.auto.stat", what=ui("note.stat." + s[1]), a=s[2], b=s[3]))
                elif code == "none":
                    parts.append(ui("note.auto.none"))
        return ui("note.auto.sep").join(parts)

    # ------------------------------------------------------------ kept in the save's side file
    def to_extra(self) -> dict:
        return {"confirmed": dict(self.confirmed), "uses": self.uses}

    @staticmethod
    def from_dict(d) -> "UseTracker":
        u = UseTracker()
        if not isinstance(d, dict):
            return u
        c = d.get("confirmed")
        if isinstance(c, dict):
            for k, v in c.items():
                t = k[:1] if isinstance(k, str) else ""
                cat = C.TYPE_CAT.get(t)
                if cat and k[1:2] == ":" and isinstance(v, str) and C.known_entry(cat, v):
                    u.confirmed[k] = v
        us = d.get("uses")
        if isinstance(us, dict):
            for k, e in us.items():
                if isinstance(k, str) and isinstance(e, dict) and isinstance(e.get("turn"), int):
                    msgs = [m for m in e.get("msgs") or () if isinstance(m, list) and len(m) == 2]
                    seen = [s for s in e.get("seen") or () if isinstance(s, list) and s]
                    u.uses[k] = {"turn": e["turn"], "msgs": msgs, "seen": seen}
        return u


def _monster_attack(m) -> bool:
    from .controls import _monster_attack as f
    return f(m)


# ---------------------------------------------------------------- shown names
SENTINEL = "\x01"


def kind_of(line, view, confirmed) -> tuple:
    """(type, kind's English name, how it was confirmed 'game' / 'msg') or (type, None, None). Only the four kinds with
    random looks."""
    t = getattr(line, "type_char", "")
    cat = C.TYPE_CAT.get(t)
    if cat is None:
        return None, None, None
    a = getattr(getattr(line, "name_record", None), "args", None) or {}
    real = a.get("real")
    s = getattr(real, "args", {}).get("s") if real is not None else None
    if s:
        return cat, s, "game"
    app = getattr(line, "appearance", "")
    if view is not None and app:
        k = _known(view, t, app)
        if k:
            return cat, k, "game"
    k = (confirmed or {}).get(line_key(line) or "")
    if k:
        return cat, k, "msg"
    return cat, None, None


def with_real(rec, cat: str, kind: str):
    """An item name record rewritten as "after identification" (adds real, drops the given name / scroll title; bonuses
    and charges the game has not shown are not added)."""
    a = dict(rec.args)
    a.pop("guess", None)
    a.pop("title", None)
    a["real"] = Rec("w", {"c": cat, "s": kind})
    return Rec("item", a)


_EN_CUSTOM = re.compile(r"^(?:An? |\d+ )?(?:potions?|scrolls?|rings?|wands?|staffs?|staves?) of " + SENTINEL,
                        re.IGNORECASE)


def custom_text(rec, cat: str, name: str) -> str:
    """Replace the "potion of healing" part of an item name with the display name the player gave, keeping the rest
    (count, the look in brackets, a ring's [+1], a wand's charges)."""
    from .i18n import current_language, render
    a = dict(rec.args)
    a.pop("guess", None)
    a.pop("title", None)
    a["real"] = Rec("w", {"c": cat, "s": SENTINEL})
    s = render(Rec("item", a))
    n = a.get("n", 1) if isinstance(a.get("n"), int) else 1
    if current_language() == "zh":
        from .i18n.ui_zh import KIND_NOUNS
        for noun in KIND_NOUNS:
            if SENTINEL + noun in s:
                return s.replace(SENTINEL + noun, name, 1)
        return s.replace(SENTINEL, name, 1)
    m = _EN_CUSTOM.match(s)
    if m:
        return (name if n == 1 else "%d %s" % (n, name)) + s[m.end():]
    return s.replace(SENTINEL, name, 1)


def shown_name(line, view, confirmed, store, watching: bool = False):
    """The name shown for an item in the pack (a Msg). As given by the game while watching, outside the four kinds, or
    when it cannot be confirmed."""
    from .i18n import Msg, render
    rec = getattr(line, "name_record", None)
    orig = Msg(getattr(line, "name", "") or (render(rec, "en") if rec is not None else ""), rec)
    if watching or rec is None:
        return orig
    cat, kind, how = kind_of(line, view, confirmed)
    if kind is None:
        return orig
    if how == "msg" and not (store is not None and store.visible(cat, kind)):
        return orig                         # not unlocked in the codex yet: do not identify it for the player
    custom = store.name_of(cat, kind) if store is not None else None
    if custom:
        return Msg(custom_text(rec, cat, custom))
    if how == "game":
        return orig
    r2 = with_real(rec, cat, kind)
    return Msg(render(r2, "en"), r2)


def line_like(t: str, rec, app: str):
    return SimpleNamespace(type_char=t, name_record=rec, appearance=app, name="")
