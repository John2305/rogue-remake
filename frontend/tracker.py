"""Status tags and the strength breakdown. Does not depend on pygame.

The frontend works these out from **public events** only: the messages of each step (one send(); the ids of the
structured records) + changes of the numbers on the status line + the equipment bar (which hand wears which ring). It
never reads truth(), uses no random numbers and changes no rules or recording.

The parts of the strength breakdown always add up to the strength on the status line (the original's Str number
outside the brackets, pstats.s_str):

    strength = initial + potions + sum of rings - weakness + other

Where the original changes strength (checked against the source):
- fight.c rattlesnake bite (R's special attack, without a ring of sustain strength and a failed save): chg_str(-1),
  message bite.weaker;
- move.c poison dart trap: chg_str(-1) only on a hit "without sustain strength and a failed save", but the message
  trap.dart.hit is the same either way, so it is judged from the strength number changing in the same turn;
- potions.c potion of poison: chg_str(-(rnd(3)+1)), i.e. -1 to -3, message pot.poison (pot.poison.sust with a ring of
  sustain strength, no change); potion of strength: chg_str(1), message pot.strength; potion of restore strength: the
  own strength (without add-strength rings) returns to its maximum, message pot.restore;
- rings.c ring_on putting on a ring of add strength: chg_str(o_arm); things.c dropcheck taking it off (R, dropping and
  throwing all go through it): chg_str(-o_arm), where o_arm may be negative;
- misc.c chg_str: the maximum is updated from the own strength without ring bonuses only; add_str clamps to 3..31.
Differences from clamping (strength stuck at 3 or 31) that the rules above cannot account for go into "other"; no
cause is guessed.

Status tags: only lasting states that "start and end with a message the player can see" are shown (each checked in
the source, see STATUS_TAGS); a tag appears with its start message and disappears with its end message, and the turns
left are not shown (durations are random).
"""

from __future__ import annotations

import copy
import json

from core import Rec

# tag -> (start message id, end message id). Ids are in core/msgcat.py.
STATUS_TAGS = {
    # potions.c do_pot(P_CONFUSE) / monsters.c medusa gaze -> daemons.c unconfuse
    "confused": ({"pot.confuse", "pot.confuse.halu", "gaze"}, {"unconfuse", "unconfuse.halu"}),
    # do_pot(P_BLIND) -> daemons.c sight (potions of healing etc. also call sight, with the same line while blind)
    "blind": ({"pot.blind", "pot.blind.halu"}, {"sight", "sight.halu"}),
    # do_pot(P_LSD) -> daemons.c come_down (come_down shows no message while blind: see HALU_END_BY_SIGHT)
    "halu": ({"pot.lsd", "pot.lsd.halu"}, {"comedown"}),
    # potions.c P_HASTE (add_haste succeeded) -> daemons.c nohaste; quaffing it again while hasted = fainting, and the haste ends too
    "haste": ({"pot.haste"}, {"nohaste", "haste.faint"}),
    # do_pot(P_LEVIT) → daemons.c land
    "levit": ({"pot.levit", "pot.levit.halu"}, {"land", "land.halu"}),
    # scrolls.c S_CONFUSE (hands glow red) -> fight.c "your hands stop glowing" when hitting a monster
    "hands": ({"scr.confuse"}, {"fight.hands"}),
}
TAG_ORDER = ("weak", "confused", "blind", "halu", "haste", "levit", "hands")
# When blindness ends, sight() picks its message with choose_str: "the veil of darkness lifts" means the player is not
# hallucinating right now (if hallucination ended while blind, come_down shows no message, but this line reveals it)
HALU_END_BY_SIGHT = "sight"

WEAK_CAUSES = ("bite", "dart", "poison")


# ---------------------------------------------------------------- reading / writing records (for the save's side file)
def rec_to_json(v):
    from core import MsgRecord, Part
    if isinstance(v, Rec):
        return {"R": v.id, "a": {k: rec_to_json(x) for k, x in v.args.items()}}
    if isinstance(v, MsgRecord):
        return {"M": [[rec_to_json(p.rec), p.text, p.split] for p in v.parts], "cap": v.cap}
    if isinstance(v, Part):
        return {"P": [rec_to_json(v.rec), v.text, v.split]}
    if isinstance(v, (tuple, list)):
        return {"T": [rec_to_json(x) for x in v]}
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    return str(v)


def rec_from_json(v):
    from core import MsgRecord, Part
    if isinstance(v, dict):
        if "R" in v:
            return Rec(v["R"], {k: rec_from_json(x) for k, x in (v.get("a") or {}).items()})
        if "M" in v:
            return MsgRecord(tuple(Part(rec_from_json(r), t, sp) for r, t, sp in v["M"]),
                             bool(v.get("cap", True)))
        if "T" in v:
            return tuple(rec_from_json(x) for x in v["T"])
    return v


def step_parts(msgs):
    """The records of a step's messages (in order): [(id, Rec)]."""
    out = []
    for m in msgs:
        r = getattr(m, "rec", None)
        parts = getattr(r, "parts", None)
        if parts is None:
            if getattr(r, "id", None):
                out.append((r.id, r))
            continue
        for p in parts:
            if p.rec is not None and p.split != "tail":
                out.append((p.rec.id, p.rec))
    return out


def worn_rings(view) -> dict:
    """Rings in the equipment bar: {'left' / 'right': letter} (what the player sees: which hand wears which ring)."""
    out = {}
    for l in getattr(view, "inventory", ()) or ():
        if l.type_char == "=" and l.in_use in ("left", "right"):
            out[l.in_use] = l.letter
    return out


class StatTracker:
    """The state of the strength breakdown and status tags. update() is called once after every step (session._apply)."""

    def __init__(self, initial: int = 16) -> None:
        self.initial = initial
        self.potion = 0                 # the part from potions of strength above the original maximum
        self.rings: dict = {}           # 'left' / 'right' -> change of the strength number when it was put on
        self.weak: dict = {}            # cause -> points lost (bite / dart / poison)
        self.recovered = 0              # points regained by potions of strength while weakened
        self.other = 0                  # differences not accounted for (clamping, etc.)
        self.last = initial             # the strength number seen last time
        self.worn: dict = {}            # the rings seen last time (hand -> letter)
        self.tags: dict = {}            # status tag -> the record of its start message (Rec)

    # ------------------------------------------------------------ start / copy / reading and writing
    @staticmethod
    def start(view) -> "StatTracker":
        st = getattr(view, "status", None)
        s = getattr(st, "str", 0) or 16
        t = StatTracker(16)             # the original's starting strength is 16 (init.c max_stats)
        t.other = s - 16                # when the start is not 16 (debug start etc.): the difference goes into "other"
        t.last = s
        t.worn = worn_rings(view)
        return t

    def copy(self) -> "StatTracker":
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        return {"initial": self.initial, "potion": self.potion, "rings": dict(self.rings),
                "weak": dict(self.weak), "recovered": self.recovered, "other": self.other,
                "last": self.last, "worn": dict(self.worn),
                "tags": {k: rec_to_json(v) for k, v in self.tags.items()}}

    @staticmethod
    def from_dict(d) -> "StatTracker | None":
        try:
            t = StatTracker(int(d["initial"]))
            t.potion = int(d["potion"])
            t.rings = {str(k): int(v) for k, v in d["rings"].items() if k in ("left", "right")}
            t.weak = {str(k): int(v) for k, v in d["weak"].items() if k in WEAK_CAUSES}
            t.recovered = int(d["recovered"])
            t.other = int(d["other"])
            t.last = int(d["last"])
            t.worn = {str(k): str(v) for k, v in d["worn"].items() if k in ("left", "right")}
            t.tags = {k: rec_from_json(v) for k, v in d.get("tags", {}).items()
                      if k in STATUS_TAGS}
            return t
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

    @staticmethod
    def from_json(s: str | None) -> "StatTracker | None":
        """Read from the save's side file (.notes.json); None when the entry is missing or malformed (loading then
        replays the recording instead)."""
        if not s:
            return None
        try:
            d = json.loads(s)
        except ValueError:
            return None
        if not isinstance(d, dict) or not isinstance(d.get("stats"), dict):
            return None
        return StatTracker.from_dict(d["stats"])

    def __eq__(self, other) -> bool:
        return isinstance(other, StatTracker) and self.to_dict() == other.to_dict()

    def trivial(self) -> bool:
        """The state at the start (nothing that needs saving with the game)."""
        return (not self.potion and not self.rings and not self.weak and not self.recovered
                and not self.tags and self.other == self.last - self.initial)

    # ------------------------------------------------------------ working it out
    @property
    def weakness(self) -> int:
        """Weakness: how far the own strength is below its maximum right now (only events that lose strength count,
        minus what was regained)."""
        return max(0, sum(self.weak.values()) - self.recovered)

    def total(self) -> int:
        return self.initial + self.potion + sum(self.rings.values()) - self.weakness + self.other

    def update(self, old_view, new_view, msgs) -> None:
        """After a step: settle the parts from this step's messages (in order), the change of the strength number and
        the change of rings."""
        parts = step_parts(msgs)
        # ---- status tags: appear with the start message, disappear with the end message
        for mid, rec in parts:
            for tag, (start, end) in STATUS_TAGS.items():
                if mid in start:
                    self.tags[tag] = rec
                elif mid in end:
                    self.tags.pop(tag, None)
            if mid == HALU_END_BY_SIGHT:
                self.tags.pop("halu", None)
        # ---- strength
        st = getattr(new_view, "status", None)
        new_s = getattr(st, "str", None)
        if not new_s:                   # the status line has not been drawn yet (before the start): nothing to settle
            return
        worn = worn_rings(new_view)
        d = new_s - self.last
        expected = 0
        removed = [h for h in self.worn if worn.get(h) != self.worn[h]]
        added = [h for h in worn if self.worn.get(h) != worn[h]]
        for h in removed:
            expected -= self.rings.pop(h, 0)
        darts = poisons = 0
        for mid, _rec in parts:
            if mid == "bite.weaker":
                self.weak["bite"] = self.weak.get("bite", 0) + 1
                expected -= 1
            elif mid == "pot.strength":
                if self.weakness > 0:
                    self.recovered += 1     # regaining weakness
                else:
                    self.potion += 1        # above the original maximum
                expected += 1
            elif mid == "pot.restore":
                expected += self.weakness   # own strength back at its maximum: weakness cleared (rings and "potion +N" unaffected)
                self.weak, self.recovered = {}, 0
            elif mid == "trap.dart.hit":
                darts += 1
            elif mid == "pot.poison":
                poisons += 1
        residual = d - expected
        if added:
            # Put on: the change of the number at that moment counts (unknown rings too; the change shows on the status line anyway)
            self.rings[added[0]] = residual
            for h in added[1:]:
                self.rings[h] = 0
            residual = 0
        elif residual < 0 and (darts or poisons):
            loss = -residual
            p = min(loss, 3 * poisons)            # each potion of poison is at most -3 (potions.c rnd(3)+1)
            if p:
                self.weak["poison"] = self.weak.get("poison", 0) + p
                loss -= p
            q = min(loss, darts)
            if q:
                self.weak["dart"] = self.weak.get("dart", 0) + q
                loss -= q
            residual = -loss
        self.other += residual
        if self.weakness <= 0:
            self.weak, self.recovered = {}, 0
        self.rings = {h: v for h, v in self.rings.items() if h in worn}
        self.last = new_s
        self.worn = worn

    # ------------------------------------------------------------ content for the screen
    def tags_now(self) -> list:
        """The tags to show on the status line (in a fixed order): ['weak', 'confused', ...]."""
        out = []
        if self.weakness > 0:
            out.append("weak")
        out += [t for t in TAG_ORDER if t in self.tags]
        return out

    def tag_label(self, tag: str, ui) -> str:
        if tag == "weak":
            return ui("stat.tag.weak", n=self.weakness)
        return ui("stat.tag." + tag)

    def tag_lines(self, tag: str, ui) -> list:
        """A tag's detail popup: [(content, style)]."""
        if tag == "weak":
            out = [(ui("stat.tag.weak", n=self.weakness), "title")]
            for c in WEAK_CAUSES:
                if self.weak.get(c):
                    out.append((ui("stat.cause." + c, n=self.weak[c]), "text"))
            if self.recovered:
                out.append((ui("stat.recovered", n=self.recovered), "good"))
            out.append((ui("stat.weak.desc"), "dim"))
            return out
        out = [(ui("stat.tag." + tag), "title")]
        rec = self.tags.get(tag)
        if rec is not None:
            from .i18n import Msg, render, text
            out.append((ui("stat.started", msg=text(Msg(render(rec, "en"), rec))), "info"))
        out.append((ui("stat.tag.desc." + tag), "dim"))
        return out

    def str_lines(self, shown: int, ui) -> list:
        """The strength breakdown: the parts add up to the number shown outside."""
        out = [(ui("stat.str.title", n=shown), "title"),
               (ui("stat.str.initial", n=self.initial), "text")]
        pos, neg = [], []
        if self.potion > 0:
            pos.append(ui("stat.str.potion", n="%+d" % self.potion))
        for h in ("left", "right"):
            v = self.rings.get(h)
            if v:
                (pos if v > 0 else neg).append(ui("stat.str.ring." + h, n="%+d" % v))
        if self.weakness:
            causes = ui("stat.list.sep").join(ui("stat.cause.short." + c, n=self.weak[c])
                                              for c in WEAK_CAUSES if self.weak.get(c))
            if self.recovered:
                causes += ui("stat.list.sep") + ui("stat.recovered", n=self.recovered)
            neg.append(ui("stat.str.weak", n=-self.weakness, causes=causes))
        if pos:
            out.append((ui("stat.str.pos", items=ui("stat.list.sep").join(pos)), "good"))
        if neg:
            out.append((ui("stat.str.neg", items=ui("stat.list.sep").join(neg)), "warn"))
        rest = shown - (self.total() - self.other)
        if rest:
            out.append((ui("stat.str.other", n="%+d" % rest), "dim"))
        return out


def rebuild(recording_json: str):
    """When the save's side file has no state (older saves, side file lost): replay the same recording and work it out
    step by step (the same result as during play). Uses core's public replay_steps."""
    from core import Recording, replay_steps
    from .i18n import records
    rec = Recording.from_json(recording_json)
    steps = replay_steps(rec)
    g, _ = next(steps)
    v = g.view()
    t = StatTracker.start(v)
    for g, res in steps:
        nv = g.view()
        t.update(v, nv, records.step_messages(res))
        v = nv
    return t
