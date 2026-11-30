"""options.c option(): the 'o' command, viewing / changing the options one by one (spec 08 §2.6).

Option values live in mutable fields of GameState (terse, jump, see_floor, passgo, fight_flush, tombstone,
inv_type, whoami, fruit, file_name); their starting values come from GameOptions.
"""

from __future__ import annotations

from .const import ESCAPE
from . import io
from .msgrec import R

NORM, QUIT, MINUS = 0, 1, 2
INV_T_NAME = ("Overwrite", "Slow", "Clear")

# (option name, prompt, field, type)
OPTLIST = (
    ("terse", "Terse output", "terse", "bool"),
    ("flush", "Flush typeahead during battle", "fight_flush", "bool"),
    ("jump", "Show position only at end of run", "jump", "bool"),
    ("seefloor", "Show the lamp-illuminated floor", "see_floor", "sf"),
    ("passgo", "Follow turnings in passageways", "passgo", "bool"),
    ("tombstone", "Print out tombstone when killed", "tombstone", "bool"),
    ("inven", "Inventory style", "inv_type", "inv"),
    ("name", "Name", "whoami", "str"),
    ("fruit", "Fruit", "fruit", "str"),
    ("file", "Save file", "file_name", "str"),
)


def _put(g, op) -> str:
    v = getattr(g, op[2])
    if op[3] in ("bool", "sf"):
        return "True" if v else "False"
    if op[3] == "inv":
        return INV_T_NAME[v]
    return v


def _lines(g) -> list[str]:
    return ['%s ("%s"): %s' % (op[1], op[0], _put(g, op)) for op in OPTLIST]


def _recs(g) -> list:
    """Records of the lines (display only): R('opt', name=option name, kind=type, v=value)."""
    out = []
    for op in OPTLIST:
        v = getattr(g, op[2])
        if op[3] in ("bool", "sf"):
            v = bool(v)
        out.append(R("opt", name=op[0], kind=op[3], v=v))
    return out


def option(g):
    """Generator."""
    from .misc import erase_lamp, look
    idx = 0
    while idx < len(OPTLIST):
        op = OPTLIST[idx]
        kind = op[3]
        if kind in ("bool", "sf"):
            was = g.see_floor
            retval = yield from _get_bool(g, op, idx)
            if kind == "sf":
                if retval == QUIT:
                    pass
                else:
                    if was != g.see_floor:
                        if not g.see_floor:
                            g.see_floor = True
                            erase_lamp(g, g.hero, g.proom)
                            g.see_floor = False
                        else:
                            look(g, False)
                    retval = NORM            # the original get_sf also returns NORM for MINUS
        elif kind == "inv":
            retval = yield from _get_inv_t(g, op, idx)
        else:
            retval, val = yield from io.get_str(g, getattr(g, op[2]), on_stdscr=False,
                                                kind="option", lines=_lines(g), cursor=idx,
                                                line_records=_recs(g))
            setattr(g, op[2], val)
        if retval:
            if retval == QUIT:
                break
            if idx > 0:
                idx -= 1
            continue
        idx += 1
    yield from io.wait_for(g, " ", "more", lines=_lines(g) + ["--Press space to continue--"],
                           line_records=_recs(g) + [R("press_space")])
    g.after = False


def _get_bool(g, op, idx: int = -1):
    while True:
        c = yield from io.readchar(g, "option", lines=_lines(g), cursor=idx,
                                   line_records=_recs(g))
        if c in ("t", "T"):
            setattr(g, op[2], True)
            return NORM
        if c in ("f", "F"):
            setattr(g, op[2], False)
            return NORM
        if c in ("\n", "\r"):
            return NORM
        if c == ESCAPE:
            return QUIT
        if c == "-":
            return MINUS


def _get_inv_t(g, op, idx: int = -1):
    while True:
        c = yield from io.readchar(g, "option", lines=_lines(g), cursor=idx,
                                   line_records=_recs(g))
        if c in ("o", "O"):
            g.inv_type = 0
            return NORM
        if c in ("s", "S"):
            g.inv_type = 1
            return NORM
        if c in ("c", "C"):
            g.inv_type = 2
            return NORM
        if c in ("\n", "\r"):
            return NORM
        if c == ESCAPE:
            return QUIT
        if c == "-":
            return MINUS
