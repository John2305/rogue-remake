"""init.c: start-up initialisation (spec 01 §2)."""

from __future__ import annotations

from .const import (ARMOR, ARROW, BOW, FOOD, HUNGERTIME, ISKNOW, MACE, MAXARMORS, MAXPOTIONS,
                    MAXRINGS, MAXSCROLLS, MAXSTICKS, MAXWEAPONS, NUMTHINGS, RING_MAIL)
from . import tables
from .pack import add_pack
from .things import new_item
from .weapons import init_weapon

MAXNAME = 40


def init_probs(g) -> None:
    """Turn the 7 probability tables into cumulative values (uses no random numbers)."""
    for info, n in ((g.things, NUMTHINGS), (g.pot_info, MAXPOTIONS), (g.scr_info, MAXSCROLLS),
                    (g.ring_info, MAXRINGS), (g.ws_info, MAXSTICKS),
                    (g.weap_info, MAXWEAPONS), (g.arm_info, MAXARMORS)):
        for i in range(1, n):
            info[i].oi_prob += info[i - 1].oi_prob


def init_player(g) -> None:
    rng = g.rng
    g.player.t_stats = g.max_stats.copy()          # pstats = max_stats
    g.food_left = HUNGERTIME
    g.food_lo = g.food_hi = HUNGERTIME          # the starting food is a rule constant the player knows (display only)

    obj = new_item(g)                              # food
    obj.o_type = FOOD
    obj.o_count = 1
    add_pack(g, obj, True)

    obj = new_item(g)                              # ring mail
    obj.o_type = ARMOR
    obj.o_which = RING_MAIL
    obj.o_arm = tables.A_CLASS[RING_MAIL] - 1
    obj.o_flags |= ISKNOW
    obj.o_count = 1
    g.cur_armor = obj
    add_pack(g, obj, True)

    obj = new_item(g)                              # mace
    init_weapon(g, obj, MACE)
    obj.o_hplus = 1
    obj.o_dplus = 1
    obj.o_flags |= ISKNOW
    add_pack(g, obj, True)
    g.cur_weapon = obj

    obj = new_item(g)                              # short bow
    init_weapon(g, obj, BOW)
    obj.o_hplus = 1
    obj.o_flags |= ISKNOW
    add_pack(g, obj, True)

    obj = new_item(g)                              # arrows
    init_weapon(g, obj, ARROW)                     # note: rnd(8), overwritten right away
    obj.o_count = rng.rnd(15) + 25
    obj.o_flags |= ISKNOW
    add_pack(g, obj, True)


def init_names(g) -> None:
    """Scroll names (spec 01 §2.3; Q-04 as in the original: keeps using random numbers after the length limit,
    and a name may end in a space)."""
    rng = g.rng
    nsylls = len(tables.SYLLS)
    for i in range(MAXSCROLLS):
        buf = ""
        nwords = rng.rnd(3) + 2
        while nwords > 0:
            nwords -= 1
            nsyl = rng.rnd(3) + 1
            while nsyl > 0:
                nsyl -= 1
                sp = tables.SYLLS[rng.rnd(nsylls)]
                if len(buf) + len(sp) > MAXNAME:
                    break
                buf += sp
            buf += " "
        buf = buf[:-1]
        g.s_names[i] = buf
        g.prbuf = buf                     # the original builds names in prbuf, which keeps the last scroll name afterwards


def init_colors(g) -> None:
    rng = g.rng
    n = len(tables.RAINBOW)
    used = [False] * n
    for i in range(MAXPOTIONS):
        while True:
            j = rng.rnd(n)
            if not used[j]:
                break
        used[j] = True
        g.p_colors[i] = tables.RAINBOW[j]


def init_stones(g) -> None:
    rng = g.rng
    n = len(tables.STONES)
    used = [False] * n
    for i in range(MAXRINGS):
        while True:
            j = rng.rnd(n)
            if not used[j]:
                break
        used[j] = True
        g.r_stones[i] = tables.STONES[j][0]
        g.ring_info[i].oi_worth += tables.STONES[j][1]


def init_materials(g) -> None:
    rng = g.rng
    nwood = len(tables.WOOD)
    nmetal = len(tables.METAL)
    used = [False] * nwood
    metused = [False] * nmetal
    for i in range(MAXSTICKS):
        while True:
            if rng.rnd(2) == 0:
                j = rng.rnd(nmetal)
                if not metused[j]:
                    g.ws_type[i] = "wand"
                    s = tables.METAL[j]
                    metused[j] = True
                    break
            else:
                j = rng.rnd(nwood)
                if not used[j]:
                    g.ws_type[i] = "staff"
                    s = tables.WOOD[j]
                    used[j] = True
                    break
        g.ws_made[i] = s


def pick_color(g, col: str) -> str:
    """init.c pick_color(): a random colour while hallucinating. rnd uses ui_rng (Q-02)."""
    from .const import ISHALU
    from .msgrec import word
    if g.player.t_flags & ISHALU:
        return word("color", tables.RAINBOW[g.ui_rng.rnd(len(tables.RAINBOW))])
    return word("color", col)
