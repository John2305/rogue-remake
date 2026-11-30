"""rip.c: death, quitting, winning, names of causes of death (spec 07 §4-§7).

The end of the game raises GameOver, caught by Game.send(). The score file (score()) belongs to the caller; core
only provides in Game.result the entry the score list needs: score, outcome flags, level, cause-of-death code, and
the end screen. The original takes the year on the tombstone from the system clock; core reads no clock and keeps
the 1980 already in the tombstone picture (the frontend may replace it).
"""

from __future__ import annotations

from .const import (AMULET, ARMOR, FOOD, ISKNOW, POTION, RING, R_ADDDAM, R_ADDHIT, R_ADDSTR,
                    R_PROTECT, SCROLL, STICK, WEAPON, isupper)
from .io import GameOver
from . import tables
from .msgrec import R, Rec, Txt, word

RIP = (
    "                       __________",
    "                      /          \\",
    "                     /    REST    \\",
    "                    /      IN      \\",
    "                   /     PEACE      \\",
    "                  /                  \\",
    "                  |                  |",
    "                  |                  |",
    "                  |   killed by a    |",
    "                  |                  |",
    "                  |       1980       |",
    "                 *|     *  *  *      | *",
    "         ________)/\\\\_//(\\/(/\\)/\\//\\/|_)_______",
)

REASON = ("killed", "quit", "A total winner", "killed with Amulet")

NLIST = {"a": ("arrow", True), "b": ("bolt", True), "d": ("dart", True),
         "h": ("hypothermia", False), "s": ("starvation", False)}

WIN_BANNER = (
    "                                                               ",
    "  @   @               @   @           @          @@@  @     @  ",
    "  @   @               @@ @@           @           @   @     @  ",
    "  @   @  @@@  @   @   @ @ @  @@@   @@@@  @@@      @  @@@    @  ",
    "   @@@@ @   @ @   @   @   @     @ @   @ @   @     @   @     @  ",
    "      @ @   @ @   @   @   @  @@@@ @   @ @@@@@     @   @     @  ",
    "  @   @ @   @ @  @@   @   @ @   @ @   @ @         @   @  @     ",
    "   @@@   @@@   @@ @   @   @  @@@@  @@@@  @@@     @@@   @@   @  ",
    "                                                               ",
    "     Congratulations, you have made it to the light of day!    ",
    "",
    "You have joined the elite ranks of those who have escaped the",
    "Dungeons of Doom alive.  You journey home and sell all your loot at",
    "a great profit and are admitted to the Fighters' Guild.",
)


def killname(g, monst: str, doart: bool) -> str:
    from .misc import vowelstr
    if isupper(monst):
        sp = tables.MONSTERS[ord(monst) - ord("A")].name
        article = True
    else:
        sp, article = NLIST.get(monst, ("Wally the Wonder Badger", False))
    s = ("a%s " % vowelstr(sp)) if (doart and article) else ""
    s += sp
    g.prbuf = s
    return Txt(s, killer_rec(monst, doart))


def killer_rec(monst: str, doart: bool) -> Rec:
    """The record of a cause of death: R('killer', monst=cause code, art=with an article or not, name=word)."""
    if isupper(monst):
        w = word("monster", tables.MONSTERS[ord(monst) - ord("A")].name)
        article = True
    else:
        sp, article = NLIST.get(monst, ("Wally the Wonder Badger", False))
        w = word("killer", sp)
    return Rec("killer", {"monst": monst, "art": bool(doart and article), "name": w.rec})


def center(s: str) -> int:
    return 28 - (len(s) + 1) // 2


def _put(rows, y: int, x: int, s: str) -> None:
    line = rows[y].ljust(80)
    rows[y] = (line[:x] + s + line[x + len(s):])[:80]


def _entry(g, flags: int, monst: str, score: int) -> dict:
    return {"score": score, "flags": flags, "reason_text": REASON[flags],
            "level": g.max_level if flags == 2 else g.level, "monst": monst,
            "killer": str(killname(g, monst, True)) if flags in (0, 3) else "",
            "name": g.whoami}


def death(g, monst: str) -> None:
    """The player dies: lose 10% of the gold, draw the tombstone, give the score entry."""
    from .misc import vowelstr
    g.purse -= g.purse // 10
    killer = killname(g, monst, False)
    rows = [""] * 24
    recs = [None] * 24
    if not g.tombstone:
        s = "Killed by "
        if monst not in ("s", "h"):
            s += "a%s " % vowelstr(killer)
        s += "%s with %d gold" % (killer, g.purse)
        rows[22] = s
        recs[22] = R("rip.killedby", killer=killer.rec, art=monst not in ("s", "h"),
                     gold=g.purse)
    else:
        for i, line in enumerate(RIP):
            rows[8 + i] = line
            recs[8 + i] = R("rip.art", i=i)
        _put(rows, 17, center(killer), killer)
        recs[17] = R("rip.tomb.killer", killer=killer.rec)
        if monst in ("s", "h"):
            _put(rows, 16, 32, " ")
            recs[16] = R("rip.tomb.by", art=False)
        else:
            _put(rows, 16, 33, vowelstr(killer))
            recs[16] = R("rip.tomb.by", art=True, n=vowelstr(killer))
        _put(rows, 14, center(g.whoami), g.whoami)
        recs[14] = R("rip.tomb.name", name=g.whoami)
        au = "%d Au" % g.purse
        g.prbuf = au
        _put(rows, 15, center(au), au)
        recs[15] = R("rip.tomb.gold", gold=g.purse)
    flags = 3 if g.amulet else 0
    g.playing = False
    detail = _entry(g, flags, monst, g.purse)
    detail["gold"] = g.purse
    detail["screen"] = tuple(r.ljust(80)[:80] for r in rows)
    detail["screen_records"] = tuple(recs)
    detail["killer_record"] = killer_rec(monst, True)
    raise GameOver("killed", monst, detail)


def quit_game(g) -> None:
    """The part of quit() after answering 'y': no gold is lost."""
    g.playing = False
    rows = [""] * 24
    rows[22] = "You quit with %d gold pieces" % g.purse
    recs = [None] * 24
    recs[22] = R("rip.quit", gold=g.purse)
    detail = _entry(g, 1, "\0", g.purse)
    detail["gold"] = g.purse
    detail["screen"] = tuple(r.ljust(80)[:80] for r in rows)
    detail["screen_records"] = tuple(recs)
    raise GameOver("quit", "\0", detail)


def total_winner(g) -> None:
    """Back on the surface with the amulet: the pack's value is added to the gold (spec 07 §5.2)."""
    from .things import inv_name
    lines = ["   Worth  Item"]
    lrecs = [R("win.header")]
    oldpurse = g.purse
    items = []
    for obj in list(g.pack):
        t = obj.o_type
        worth = 0
        if t == FOOD:
            worth = 2 * obj.o_count
        elif t == WEAPON:
            worth = g.weap_info[obj.o_which].oi_worth
            worth *= 3 * (obj.o_hplus + obj.o_dplus) + obj.o_count
            obj.o_flags |= ISKNOW
        elif t == ARMOR:
            worth = g.arm_info[obj.o_which].oi_worth
            worth += (9 - obj.o_arm) * 100
            worth += 10 * (tables.A_CLASS[obj.o_which] - obj.o_arm)
            obj.o_flags |= ISKNOW
        elif t in (SCROLL, POTION):
            info = g.scr_info if t == SCROLL else g.pot_info
            op = info[obj.o_which]
            worth = op.oi_worth * obj.o_count
            if not op.oi_know:
                worth = int(worth / 2)
            op.oi_know = True
        elif t == RING:
            op = g.ring_info[obj.o_which]
            worth = op.oi_worth
            if obj.o_which in (R_ADDSTR, R_ADDDAM, R_PROTECT, R_ADDHIT):
                if obj.o_arm > 0:
                    worth += obj.o_arm * 100
                else:
                    worth = 10
            if not (obj.o_flags & ISKNOW):
                worth = int(worth / 2)
            obj.o_flags |= ISKNOW
            op.oi_know = True
        elif t == STICK:
            op = g.ws_info[obj.o_which]
            worth = op.oi_worth + 20 * obj.o_charges
            if not (obj.o_flags & ISKNOW):
                worth = int(worth / 2)
            obj.o_flags |= ISKNOW
            op.oi_know = True
        elif t == AMULET:
            worth = 1000
        if worth < 0:
            worth = 0
        name = inv_name(g, obj, False)
        lines.append("%s) %5d  %s" % (obj.o_packch, worth, name))
        lrecs.append(R("win.item", letter=obj.o_packch, worth=worth, item=name.rec))
        items.append({"letter": obj.o_packch, "worth": worth, "name": str(name),
                      "name_record": name.rec})
        g.purse += worth
    lines.append("   %5d  Gold Pieces          " % oldpurse)
    lrecs.append(R("win.gold", gold=oldpurse))
    g.playing = False
    detail = _entry(g, 2, " ", g.purse)
    detail["gold"] = oldpurse
    detail["items"] = tuple(items)
    detail["banner"] = WIN_BANNER
    detail["banner_records"] = tuple(R("win.banner", i=i) for i in range(len(WIN_BANNER)))
    detail["screen"] = tuple(l.ljust(80)[:80] for l in (lines + [""] * 24)[:24])
    detail["screen_records"] = tuple((lrecs + [None] * 24)[:24])
    raise GameOver("won", " ", detail)
