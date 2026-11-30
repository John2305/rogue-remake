"""Tracks "what this command is and what the previous command was" the way the original does. Does not depend on
pygame.

Purpose: when core stops at a naming prompt (call.prompt), tell whether the player asked to name something (the
original c command, or a repeating c as "repeat last command") or the original asked by itself after quaffing /
reading something unknown (misc.c call_it). In the latter case the frontend presses Esc for the player
(controls._auto_call_esc). Looking only at "is the first key of this command c or a" would take the automatic prompt
for one the player asked for when a repeats "quaff".

How, following command.c: after reading a command key ch (possibly after a count), last_comm = ch when ch is not a,
not Esc, and the count is used up (a count only applies to commands in COUNT_OK and repeats while above 1); a runs
last_comm. Only the original keys the frontend sends and what core was waiting for before sending are used; no
internal game state is read. Kept in the save's side file as "cmd"; older saves without it are rebuilt by replaying
the recording (rebuild).
"""

from __future__ import annotations

ESC = "\x1b"
# Which commands a count prefix applies to in command.c (fixed rules, the same as COUNT_OK in core/command.py)
COUNT_OK = frozenset("\x02\x08\x0a\x0b\x0c\x0e\x15\x19") | frozenset(".abhjklmnqrstuyzBCHIJKLNUY")


class CmdMirror:
    def __init__(self) -> None:
        self.last = ""                  # the original's last_comm (what a repeats)
        self.letter = ""                # the command key of the command in progress
        self._keys = ""
        self._noted = True

    def sent(self, waiting_kind: str, keys: str) -> None:
        """The frontend sent some original keys; waiting_kind = what core was waiting for before they were sent."""
        if waiting_kind == "command":
            self._keys, self._noted, self.letter = keys, False, ""
        else:
            self._keys += keys
        if self._noted:
            return
        k = self._keys
        i = 0
        while i < len(k) and k[i].isdigit():
            i += 1
        if i >= len(k):
            return                      # only a count so far
        self._noted = True
        ch = k[i]
        self.letter = ch
        n = min(255, int(k[:i])) if i else 0
        if ch not in COUNT_OK:
            n = 0
        if n:
            n -= 1
        if ch not in ("a", ESC) and not n:
            self.last = ch

    def own_call(self) -> bool:
        """Whether the current naming prompt is one the player asked for (c, or a repeating c)."""
        return self.letter == "c" or (self.letter == "a" and self.last == "c")

    def to_dict(self) -> dict:
        return {"last": self.last, "letter": self.letter}

    @classmethod
    def from_dict(cls, d) -> "CmdMirror":
        m = cls()
        if isinstance(d, dict):
            m.last = d.get("last") if isinstance(d.get("last"), str) else ""
            m.letter = d.get("letter") if isinstance(d.get("letter"), str) else ""
        return m

    def copy(self) -> "CmdMirror":
        m = CmdMirror()
        m.last, m.letter, m._keys, m._noted = self.last, self.letter, self._keys, self._noted
        return m


def rebuild(rec_json: str) -> CmdMirror:
    """Older saves (no "cmd" in the side file): rebuilt by replaying the same recording chunk by chunk."""
    from core import Recording
    from core.game import replay_steps
    rec = Recording.from_json(rec_json)
    m = CmdMirror()
    it = replay_steps(rec)
    g, _ = next(it)
    for chunk in rec.chunks:
        m.sent(g.waiting.kind, chunk)
        g, _ = next(it)
    return m
