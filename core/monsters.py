"""monsters.c: randmonster, new_monster, exp_add, give_pack, wake_monster, save, wanderer.
"""

from __future__ import annotations

from .const import (AFTER, AMULETLEVEL, HUHDURATION, ISBLIND, ISCANC, ISDARK, ISFOUND,
                    ISGREED, ISHALU, ISHASTE, ISHELD, ISHUH, ISLEVIT, ISMEAN, ISRUN, LAMPDIST,
                    LEFT, RIGHT, R_AGGR, R_PROTECT, R_STEALTH, VS_MAGIC)
from .state import Monster
from . import daemon, io, tables
from .msgrec import R
from .chase import dist, roomin, runto
from .misc import rnd_thing


def new_monster_thing(g) -> Monster:
    """new_item() used for a monster: a creature with everything zeroed."""
    return Monster(g.new_uid())


def randmonster(g, wander: bool) -> str:
    mons = tables.WAND_MONS if wander else tables.LVL_MONS
    rng = g.rng
    while True:
        d = g.level + (rng.rnd(10) - 6)
        if d < 0:
            d = rng.rnd(5)
        if d > 25:
            d = rng.rnd(5) + 21
        if mons[d]:
            return mons[d]


def exp_add(tp: Monster) -> int:
    st = tp.t_stats
    if st.s_lvl == 1:
        mod = st.s_maxhp // 8
    else:
        mod = st.s_maxhp // 6
    if st.s_lvl > 9:
        mod *= 20
    elif st.s_lvl > 6:
        mod *= 4
    return mod


def new_monster(g, tp: Monster, type_: str, cp) -> None:
    """Spec 05 §1.3. The coordinates of cp are copied into tp.t_pos."""
    lev_add = g.level - AMULETLEVEL
    if lev_add < 0:
        lev_add = 0
    g.mlist.insert(0, tp)                         # attach(mlist, tp)
    tp.t_type = type_
    tp.t_disguise = type_
    tp.t_pos.copy_from(cp)
    tp.t_oldch = g.screen.mvinch(cp.y, cp.x)
    tp.t_room = roomin(g, cp)
    if g.moat(cp.y, cp.x) is not None and g.moat(cp.y, cp.x) is not tp:
        # Q-37, the remake's choice: two creatures on one cell do not crash, it is logged (a polymorph wand
        # rebuilding the monster in place does not count)
        g.add_log("overlap", (cp.y, cp.x), "new_monster placed on an occupied square")
    g.set_moat(cp.y, cp.x, tp)
    mp = tables.MONSTERS[ord(tp.t_type) - ord("A")]
    st = tp.t_stats
    st.s_lvl = mp.lvl + lev_add
    st.s_maxhp = st.s_hpt = g.rng.roll(st.s_lvl, 8)
    st.s_arm = mp.arm - lev_add
    st.s_dmg = g.mon_dmg[ord(tp.t_type) - ord("A")]   # copies the table's *current* damage string (Q-28)
    st.s_str = mp.str
    st.s_exp = mp.exp + lev_add * 10 + exp_add(tp)
    tp.t_flags = mp.flags
    if g.level > 29:
        tp.t_flags |= ISHASTE
    tp.t_turn = True
    tp.t_pack = []
    if g.iswearing(R_AGGR):
        runto(g, cp)
    if type_ == "X":
        tp.t_disguise = rnd_thing(g, g.rng)        # affects the rules (winat), so it uses the game generator


# wanderer(): limit on attempts to pick a spot. As long as one cell is free, a single attempt hits it with a
# probability of roughly 1/1000 at least (at most 9 rooms, about 120 cells inside each); missing it 100000 times
# has a probability below e^-90, which normal games never reach.
WANDER_FIND_LIMIT = 100000


def wanderer(g) -> None:
    """Create a wandering monster and set it on the player (spec 05 §4)."""
    from .const import SEEMONST as _SM, ISHALU as _HA
    tp = new_monster_thing(g)
    cp = g.wander_cp
    tries = 0
    while True:
        # Q-73 addendum: when no room has a free cell for a monster, the original's find_floor(..., 0, ...)
        # loops forever by itself and the 1000-attempt check below is never reached. Here it gets a very high
        # limit: each attempt uses exactly the random numbers it would without the limit, and the limit is only
        # reached when no cell can be found; then this wanderer is dropped (logged as no_wander_spot).
        if not find_floor(g, None, cp, WANDER_FIND_LIMIT, True):
            g.add_log("no_wander_spot", None,
                      "Q-73: no free spot in any room after %d tries, wanderer skipped" % WANDER_FIND_LIMIT)
            return
        if roomin(g, cp) is not g.proom:
            break
        tries += 1
        # Q-73 (the spec has to decide; an anti-hang check added by the remake): when no cell outside the player's
        # room can take a monster, the original loops forever here. After 1000 retries the remake checks
        # everything once: if there really is no cell, this wanderer is dropped (logged as no_wander_spot);
        # otherwise it keeps drawing as the original does (the random sequence matches the original).
        if tries == 1000 and not _wander_spot_exists(g):
            g.add_log("no_wander_spot", None, "Q-73: no free spot outside proom, wanderer skipped")
            return
    new_monster(g, tp, randmonster(g, True), cp)
    p = g.player
    if p.t_flags & _SM:
        if not (p.t_flags & _HA):
            c = tp.t_type
        else:
            c = chr(g.ui_rng.rnd(26) + ord("A"))          # Q-02
        g.screen.mvaddch(cp.y, cp.x, c, standout=True)
    runto(g, tp.t_pos)


def _wander_spot_exists(g) -> bool:
    """Whether some cell exists that find_floor(NULL, ..., monst=TRUE) can pick and that is outside the player's room."""
    from .const import ISGONE as _G, step_ok as _ok
    c = Coord()
    for rp in g.rooms:
        if rp.r_flags & _G:
            continue
        for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
            for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                i = y * 80 + x
                if g.p_monst[i] is None and _ok(g.p_ch[i]):
                    c.set(y, x)
                    if _roomin_quiet(g, c) is not g.proom:
                        return True
    return False


def _roomin_quiet(g, cp):
    """roomin() without side effects (no message, no log entry when nothing is found)."""
    from .const import F_PASS as _P, F_PNUM as _N
    fp = g.flat(cp.y, cp.x)
    if fp & _P:
        return g.passages[fp & _N]
    for rp in g.rooms:
        if (cp.x <= rp.r_pos.x + rp.r_max.x and rp.r_pos.x <= cp.x
                and cp.y <= rp.r_pos.y + rp.r_max.y and rp.r_pos.y <= cp.y):
            return rp
    return None


def give_pack(g, tp: Monster) -> None:
    if (g.level >= g.max_level
            and g.rng.rnd(100) < tables.MONSTERS[ord(tp.t_type) - ord("A")].carry):
        tp.t_pack.insert(0, new_thing(g))          # attach(tp->t_pack, new_thing())


def save_throw(g, which: int, tp: Monster) -> bool:
    need = 14 + which - tp.t_stats.s_lvl // 2
    return g.rng.roll(1, 20) >= need


def save(g, which: int) -> bool:
    if which == VS_MAGIC:
        if g.isring(LEFT, R_PROTECT):
            which -= g.cur_ring[LEFT].o_arm
        if g.isring(RIGHT, R_PROTECT):
            which -= g.cur_ring[RIGHT].o_arm
    return save_throw(g, which, g.player)


def wake_monster(g, y: int, x: int) -> Monster | None:
    """Spec 05 §2.1. Conditions short-circuit in source order."""
    tp = g.moat(y, x)
    if tp is None:                               # the original: endwin(), abort()
        g.add_log("wake_no_monster", (y, x), "wake_monster() found no monster")
        return None
    ch = tp.t_type
    p = g.player
    if (not (tp.t_flags & ISRUN) and g.rng.rnd(3) != 0 and (tp.t_flags & ISMEAN)
            and not (tp.t_flags & ISHELD) and not g.iswearing(R_STEALTH)
            and not (p.t_flags & ISLEVIT)):
        tp.t_dest = g.hero
        tp.t_flags |= ISRUN
    if (ch == "M" and not (p.t_flags & ISBLIND) and not (p.t_flags & ISHALU)
            and not (tp.t_flags & ISFOUND) and not (tp.t_flags & ISCANC)
            and (tp.t_flags & ISRUN)):
        rp = g.proom
        if ((rp is not None and not (rp.r_flags & ISDARK))
                or dist(y, x, g.hero.y, g.hero.x) < LAMPDIST):
            tp.t_flags |= ISFOUND
            if not save(g, VS_MAGIC):
                if p.t_flags & ISHUH:
                    daemon.lengthen(g, "unconfuse", g.rng.spread(HUHDURATION))
                else:
                    daemon.fuse(g, "unconfuse", 0, g.rng.spread(HUHDURATION), AFTER)
                p.t_flags |= ISHUH
                mname = set_mname(g, tp)
                io.addmsg(g, mname)
                if mname != "it":
                    io.addmsg(g, "'")
                io.msg(g, "s gaze has confused you", R("gaze", mon=mname.rec))
    if (tp.t_flags & ISGREED) and not (tp.t_flags & ISRUN):
        tp.t_flags |= ISRUN
        if g.proom.r_goldval:
            tp.t_dest = g.proom.r_gold
        else:
            tp.t_dest = g.hero
    return tp


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .rooms import find_floor  # noqa: E402
from .state import Coord  # noqa: E402
from .things import new_thing  # noqa: E402
from .fight import set_mname  # noqa: E402
