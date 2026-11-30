"""The status line format.

    Floor 5  Gold 312  HP 34/52  Str 16  Arm 6  Lv 7  Exp 484/640
    (the labels come from the language pack)

Only "how it looks": every value comes from view().status (the numbers shown on screen row 23, including the redraw
cache of Q-69); it never reads the truth, sends no keys and does not change core (core's screen row 23 keeps the
original text). The experience thresholds are a fixed table, the same in every game (rules.E_LEVELS).
This module only works out the content (text runs, colours, bars, hover text); drawing is draw_status() in render.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import palette as P
from . import rules

HP_LOW = 9          # hit points below half: orange
HP_CRIT = 6         # below a quarter: red
BAR_FULL = 13       # bar colour (normally): cyan
BAR_EXP = 8         # experience bar: blue


@dataclass
class Seg:
    key: str                                   # floor / gold / hp / str / arm / lv / exp
    runs: list = field(default_factory=list)   # [(text, palette index, is it a number)]
    bar: tuple | None = None                   # (fraction 0..1, colour): drawn under the number
    mark: bool = False                         # the triangle after experience (drained a level, experience already enough to regain it)


def exp_state(level: int, exp: int) -> dict:
    """How level and experience are shown (the level is status.exp_level and cannot be derived from experience: after a
    level drain the two disagree).

    state: normal / drained (experience is already enough for the next level, which has not been regained: after a
    wraith drained a level, quirk Q-27) / max (level 21).
    next: the experience needed for the next level (None at max); need: how much is missing; frac: the bar's fraction
    (= experience / threshold, consistent with the two numbers shown)."""
    if level >= rules.MAX_LEVEL:
        return {"state": "max", "next": None, "need": 0, "frac": 1.0, "to": None}
    nxt = rules.E_LEVELS[max(1, level) - 1]
    if exp >= nxt:
        return {"state": "drained", "next": nxt, "need": 0, "frac": 1.0, "to": level + 1}
    return {"state": "normal", "next": nxt, "need": nxt - exp, "frac": max(0, exp) / nxt, "to": level + 1}


def hp_color(hp: int, max_hp: int):
    """Colour of the hit-point number and bar: orange below half, red below a quarter, otherwise None (as usual)."""
    if max_hp > 0 and hp * 4 < max_hp:
        return HP_CRIT
    if max_hp > 0 and hp * 2 < max_hp:
        return HP_LOW
    return None


def _split(tpl: str, value: str, num_col: int) -> list:
    """Split "label {n} label" into text runs: labels grey, numbers white (or the given colour)."""
    before, _, after = tpl.partition("{n}")
    out = []
    if before:
        out.append((before, P.TEXT_DIM, False))
    out.append((value, num_col, True))
    if after:
        out.append((after, P.TEXT_DIM, False))
    return out


def segments(st, ui) -> list:
    """The parts of the status line (in display order). st: view().status; ui: the UI text function ui(key, **args)."""
    out = [Seg("floor", _split(ui("sb.floor"), str(st.level), P.TEXT)),
           Seg("gold", _split(ui("sb.gold"), str(st.gold), P.TEXT))]
    hc = hp_color(st.hp, st.max_hp)
    frac = (max(0, st.hp) / st.max_hp) if st.max_hp > 0 else 0.0
    out.append(Seg("hp", _split(ui("sb.hp"), "%d/%d" % (st.hp, st.max_hp), hc if hc is not None else P.TEXT),
                   bar=(min(1.0, frac), hc if hc is not None else BAR_FULL)))
    out.append(Seg("str", _split(ui("sb.str"), str(st.str), P.TEXT)))
    out.append(Seg("arm", _split(ui("sb.arm"), str(st.arm), P.TEXT)))
    out.append(Seg("lv", _split(ui("sb.lv"), str(st.exp_level), P.TEXT)))
    es = exp_state(st.exp_level, st.exp)
    if es["state"] == "max":
        runs = _split(ui("sb.exp"), str(st.exp), P.TEXT) + [(ui("sb.max"), P.TEXT_DIM, False)]
        out.append(Seg("exp", runs, bar=None))
    elif es["state"] == "drained":
        out.append(Seg("exp", _split(ui("sb.exp"), "%d/%d" % (st.exp, es["next"]), P.ACCENT),
                       bar=(1.0, P.ACCENT), mark=True))
    else:
        out.append(Seg("exp", _split(ui("sb.exp"), "%d/%d" % (st.exp, es["next"]), P.TEXT),
                       bar=(es["frac"], BAR_EXP)))
    return out


def exp_tip(st, ui) -> list:
    """Hover text for "level / experience": [(text, style)]. All fixed rules, the same in every game (misc.c check_level())."""
    es = exp_state(st.exp_level, st.exp)
    if es["state"] == "max":
        return [(ui("sb.tip.title_max", lv=st.exp_level, exp=st.exp), "title"), (ui("sb.tip.max"), "text")]
    lines = [(ui("sb.tip.title", lv=st.exp_level, exp=st.exp, next=es["next"]), "title")]
    if es["state"] == "drained":
        lines.append((ui("sb.tip.drained", to=es["to"]), "info"))
    else:
        lines.append((ui("sb.tip.need", need=es["need"], to=es["to"]), "text"))
    lines.append((ui("sb.tip.hpup"), "dim"))
    return lines


def arm_tip(st, ui) -> list:
    """Hovering "armor": only the armor being worn counts, not rings of protection (io.c status(), quirk Q-56)."""
    return [(ui("sb.tip.arm_title", n=st.arm), "title"), (ui("sb.tip.arm"), "text")]
