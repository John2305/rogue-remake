"""misc.c: look, trip_ch, erase_lamp, show_floor, find_obj, eat, check_level, chg_str, add_str,
add_haste, aggravate, vowelstr, is_current, get_dir, sign, call_it, rnd_thing, choose_str
(and floor_ch / floor_at from pack.c)."""

from __future__ import annotations

from .const import (AMULETLEVEL, DOOR, ESCAPE, FLOOR, F_PASS, HUNGERTIME, ISBLIND, ISDARK,
                    ISGONE, ISHALU, ISHASTE, ISHUH, ISINVIS, ISRUN, LEFT, NUMCOLS, NUMLINES,
                    PASSAGE, PLAYER, RIGHT, R_ADDSTR, SEEMONST, STAIRS, STOMACHSIZE, TRAP, FOOD,
                    AFTER, step_ok)
from . import io, tables
from .msgrec import R, word


# ================================================================ look (spec 08 §4.2)

def look(g, wakeup: bool) -> None:
    passcount = 0
    rp = g.proom
    hero = g.hero
    if not g.oldpos.same(hero):
        erase_lamp(g, g.oldpos, g.oldrp)
        g.oldpos.copy_from(hero)
        g.oldrp = rp
    ey = hero.y + 1
    ex = hero.x + 1
    sx = hero.x - 1
    sy = hero.y - 1
    sumhero = diffhero = 0
    if g.door_stop and not g.firstmove and g.running:
        sumhero = hero.y + hero.x
        diffhero = hero.y - hero.x
    hi = hero.y * NUMCOLS + hero.x
    pch = g.p_ch[hi]
    pfl = g.p_flags[hi]
    p = g.player
    scr = g.screen
    for y in range(sy, ey + 1):
        if not (0 < y < NUMLINES - 1):
            continue
        for x in range(sx, ex + 1):
            if x < 0 or x >= NUMCOLS:
                continue
            if not (p.t_flags & ISBLIND):
                if y == hero.y and x == hero.x:
                    continue
            i = y * NUMCOLS + x
            ch = g.p_ch[i]
            if ch == " ":
                continue
            fl = g.p_flags[i]
            if pch != DOOR and ch != DOOR:
                if (pfl & F_PASS) != (fl & F_PASS):
                    continue
            if ((fl & F_PASS) or ch == DOOR) and ((pfl & F_PASS) or pch == DOOR):
                if (hero.x != x and hero.y != y and not step_ok(g.chat(y, hero.x))
                        and not step_ok(g.chat(hero.y, x))):
                    continue
            tp = g.p_monst[i]
            if tp is None:
                ch = trip_ch(g, y, x, ch)
            elif (p.t_flags & SEEMONST) and (tp.t_flags & ISINVIS):
                if g.door_stop and not g.firstmove:
                    g.running = False
                continue
            else:
                if wakeup:
                    wake_monster(g, y, x)
                if see_monst(g, tp):
                    if p.t_flags & ISHALU:
                        ch = chr(g.ui_rng.rnd(26) + ord("A"))      # Q-02: interface generator
                    else:
                        ch = tp.t_disguise
            if (p.t_flags & ISBLIND) and (y != hero.y or x != hero.x):
                continue
            if g.proom is not None and (g.proom.r_flags & ISDARK) and not g.see_floor \
                    and ch == FLOOR:
                ch = " "
            if tp is not None or ch != scr.ch[i]:
                scr.mvaddch(y, x, ch)
            if g.door_stop and not g.firstmove and g.running:
                rc = g.runch
                if rc == "h":
                    if x == ex:
                        continue
                elif rc == "j":
                    if y == sy:
                        continue
                elif rc == "k":
                    if y == ey:
                        continue
                elif rc == "l":
                    if x == sx:
                        continue
                elif rc == "y":
                    if (y + x) - sumhero >= 1:
                        continue
                elif rc == "u":
                    if (y - x) - diffhero >= 1:
                        continue
                elif rc == "n":
                    if (y + x) - sumhero <= -1:
                        continue
                elif rc == "b":
                    if (y - x) - diffhero <= -1:
                        continue
                if ch == DOOR:
                    if x == hero.x or y == hero.y:
                        g.running = False
                elif ch == PASSAGE:
                    if x == hero.x or y == hero.y:
                        passcount += 1
                elif ch in (FLOOR, "|", "-", " "):
                    pass
                else:
                    g.running = False
    if g.door_stop and not g.firstmove and passcount > 1:
        g.running = False
    if not g.running or not g.jump:
        scr.mvaddch(hero.y, hero.x, PLAYER)


def trip_ch(g, y: int, x: int, ch: str) -> str:
    """Random object characters while hallucinating. Random calls use ui_rng (Q-02)."""
    if (g.player.t_flags & ISHALU) and g.after:
        if ch in (FLOOR, " ", PASSAGE, "-", "|", DOOR, TRAP):
            return ch
        if y != g.stairs.y or x != g.stairs.x or not g.seenstairs:
            ch = rnd_thing(g, g.ui_rng)
    return ch


def erase_lamp(g, pos, rp) -> None:
    if rp is None:
        return
    if not (g.see_floor and (rp.r_flags & (ISGONE | ISDARK)) == ISDARK
            and not (g.player.t_flags & ISBLIND)):
        return
    ey = pos.y + 1
    ex = pos.x + 1
    sy = pos.y - 1
    hero = g.hero
    scr = g.screen
    for x in range(pos.x - 1, ex + 1):
        for y in range(sy, ey + 1):
            if y == hero.y and x == hero.x:
                continue
            if scr.mvinch(y, x) == FLOOR:
                scr.mvaddch(y, x, " ")


def show_floor(g) -> bool:
    if (g.proom.r_flags & (ISGONE | ISDARK)) == ISDARK and not (g.player.t_flags & ISBLIND):
        return g.see_floor
    return True


def floor_ch(g) -> str:
    """pack.c floor_ch()."""
    if g.proom.r_flags & ISGONE:
        return PASSAGE
    return FLOOR if show_floor(g) else " "


def floor_at(g) -> str:
    """pack.c floor_at()."""
    ch = g.chat(g.hero.y, g.hero.x)
    if ch == FLOOR:
        ch = floor_ch(g)
    return ch


def find_obj(g, y: int, x: int):
    for obj in g.lvl_obj:
        if obj.o_pos.y == y and obj.o_pos.x == x:
            return obj
    return None


# ================================================================ eating (spec 06 §8)

def eat(g):
    """Generator: misc.c eat()."""
    obj = yield from get_item(g, "eat", FOOD)
    if obj is None:
        return
    if obj.o_type != FOOD:
        io.msgf(g, "eat.inedible", terse=g.terse)
        return
    if g.food_left < 0:
        g.food_left = 0
    g.food_left += HUNGERTIME - 200 + g.rng.rnd(400)
    if g.food_left > STOMACHSIZE:
        g.food_left = STOMACHSIZE
    g.hungry_state = 0
    from .daemons import food_est_eat
    food_est_eat(g)                       # display only: update the food estimate from public information
    if obj is g.cur_weapon:
        g.cur_weapon = None
    if obj.o_which == 1:
        io.msgf(g, "eat.fruit", fruit=word("fruit", g.fruit))
    elif g.rng.rnd(100) > 70:
        g.pstats.s_exp += 1
        io.msgf(g, choose_str(g, "eat.awful.halu", "eat.awful"))
        check_level(g)
    else:
        io.msgf(g, choose_str(g, "eat.good.halu", "eat.good"))
    leave_pack(g, obj, False, False)


def check_level(g) -> None:
    ps = g.pstats
    i = 0
    while tables.E_LEVELS[i] != 0:
        if tables.E_LEVELS[i] > ps.s_exp:
            break
        i += 1
    i += 1
    olevel = ps.s_lvl
    ps.s_lvl = i
    if i > olevel:
        add = g.rng.roll(i - olevel, 10)
        ps.s_maxhp += add
        ps.s_hpt += add
        io.msgf(g, "level.welcome", n=i)


def chg_str(g, amt: int) -> None:
    if amt == 0:
        return
    ps = g.pstats
    ps.s_str = add_str(ps.s_str, amt)
    comp = ps.s_str
    if g.isring(LEFT, R_ADDSTR):
        comp = add_str(comp, -g.cur_ring[LEFT].o_arm)
    if g.isring(RIGHT, R_ADDSTR):
        comp = add_str(comp, -g.cur_ring[RIGHT].o_arm)
    if comp > g.max_stats.s_str:
        g.max_stats.s_str = comp


def add_str(sp: int, amt: int) -> int:
    sp += amt
    if sp < 3:
        sp = 3
    elif sp > 31:
        sp = 31
    return sp


def add_haste(g, potion: bool) -> bool:
    p = g.player
    if p.t_flags & ISHASTE:
        g.no_command += g.rng.rnd(8)
        p.t_flags &= ~(ISRUN | ISHASTE)
        daemon.extinguish(g, "nohaste")
        io.msgf(g, "haste.faint")
        return False
    p.t_flags |= ISHASTE
    if potion:
        daemon.fuse(g, "nohaste", 0, g.rng.rnd(4) + 4, AFTER)
    return True


def aggravate(g) -> None:
    for mp in list(g.mlist):
        runto(g, mp.t_pos)


def vowelstr(s: str) -> str:
    return "n" if s[:1] in ("a", "A", "e", "E", "i", "I", "o", "O", "u", "U") else ""


def is_current(g, obj) -> bool:
    if obj is None:
        return False
    if (obj is g.cur_armor or obj is g.cur_weapon or obj is g.cur_ring[LEFT]
            or obj is g.cur_ring[RIGHT]):
        if not g.terse:
            io.addmsg(g, "That's already ")
        io.msg(g, "in use", R("inuse", terse=g.terse))
        return True
    return False


# ================================================================ direction (spec 08 §2.3)

_DIRS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1),
         "y": (-1, -1), "u": (-1, 1), "b": (1, -1), "n": (1, 1)}


def get_dir(g):
    """Generator: returns True / False; the result is in g.delta and g.dir_ch."""
    if g.again and g.last_dir != "\0":
        g.delta.y = g.last_delt.y
        g.delta.x = g.last_delt.x
        g.dir_ch = g.last_dir
    else:
        if not g.terse:
            prompt = "which direction? "
            io.msgf(g, "dir.prompt", terse=False)
        else:
            prompt = "direction: "
        while True:
            c = yield from io.readchar(g, "direction")
            g.dir_ch = c
            d = _DIRS.get(c.lower()) if len(c) == 1 and c.isascii() else None
            if d is not None and c in "hjklyubnHJKLYUBN":
                g.delta.y, g.delta.x = d
                break
            if c == ESCAPE:
                g.last_dir = "\0"
                reset_last(g)
                return False
            g.mpos = 0
            io.msg(g, prompt, R("dir.prompt", terse=g.terse))
        if "A" <= g.dir_ch <= "Z":
            g.dir_ch = g.dir_ch.lower()
        g.last_dir = g.dir_ch
        g.last_delt.y = g.delta.y
        g.last_delt.x = g.delta.x
    if (g.player.t_flags & ISHUH) and g.rng.rnd(5) == 0:
        while True:
            g.delta.y = g.rng.rnd(3) - 1
            g.delta.x = g.rng.rnd(3) - 1
            if not (g.delta.y == 0 and g.delta.x == 0):
                break
    g.mpos = 0
    return True


def sign(nm: int) -> int:
    if nm < 0:
        return -1
    return 1 if nm > 0 else 0


def call_it(g, info):
    """Generator: let the player name an unidentified item after using it."""
    if info.oi_know:
        if info.oi_guess is not None:
            info.oi_guess = None
    elif info.oi_guess is None:                 # the original tests the pointer: an empty name "" also counts as named
        io.msgf(g, "call.prompt", terse=g.terse)
        st, s = yield from io.get_str(g, g.prbuf)
        g.prbuf = s                       # get_str writes the global prbuf directly (only when characters were typed)
        if st == 0:
            info.oi_guess = s             # plain Enter: the name is whatever prbuf held (as in the original)


def rnd_thing(g, rng) -> str:
    """misc.c rnd_thing(): a random object character; no amulet before level 26.

    The caller chooses rng: a xeroc's disguise uses the game generator g.rng; the hallucination display uses
    g.ui_rng (Q-02).
    """
    n = len(tables.THING_LIST)
    if g.level >= AMULETLEVEL:
        i = rng.rnd(n)
    else:
        i = rng.rnd(n - 1)
    return tables.THING_LIST[i]


def choose_str(g, ts: str, ns: str) -> str:
    return ts if (g.player.t_flags & ISHALU) else ns


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .chase import see_monst  # noqa: E402
from .monsters import wake_monster  # noqa: E402
from .pack import get_item, leave_pack  # noqa: E402
from . import daemon  # noqa: E402
from .chase import runto  # noqa: E402
from .pack import reset_last  # noqa: E402
