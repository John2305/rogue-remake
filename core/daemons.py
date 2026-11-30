"""daemons.c: bodies of the daemons and fuses (spec 03 §2-§5).

runners (monster movement) is in chase.py.
"""

from __future__ import annotations

from .const import (BEFORE, CANSEE, ISBLIND, ISGONE, ISHALU, ISHASTE, ISHUH, ISINVIS,
                    ISLEVIT, ISRUN, LEFT, MORETIME, RIGHT, R_REGEN, SEEMONST, STARVETIME,
                    WANDERTIME_BASE)
from .msgrec import R
from . import daemon, io
from .chase import cansee, see_monst
from .daemon import register
from .misc import choose_str, rnd_thing


@register("doctor")
def doctor(g, arg: int = 0) -> None:
    ps = g.pstats
    lv = ps.s_lvl
    ohp = ps.s_hpt
    g.quiet += 1
    if lv < 8:
        if g.quiet + (lv << 1) > 20:
            ps.s_hpt += 1
    elif g.quiet >= 3:
        ps.s_hpt += g.rng.rnd(lv - 7) + 1
    natural = ps.s_hpt != ohp
    if g.isring(LEFT, R_REGEN):
        ps.s_hpt += 1
    if g.isring(RIGHT, R_REGEN):
        ps.s_hpt += 1
    if ohp != ps.s_hpt:
        if ps.s_hpt > ps.s_maxhp:
            ps.s_hpt = ps.s_maxhp
        # Q-25 fix switch: regeneration from rings does not reset the quiet counter
        if not g.options.fix_regen or natural:
            g.quiet = 0


@register("swander")
def swander(g, arg: int = 0) -> None:
    daemon.start_daemon(g, "rollwand", 0, BEFORE)


@register("rollwand")
def rollwand(g, arg: int = 0) -> None:
    g.between += 1
    if g.between >= 4:
        if g.rng.roll(1, 6) == 4:
            wanderer(g)
            daemon.kill_daemon(g, "rollwand")
            daemon.fuse(g, "swander", 0, g.rng.spread(WANDERTIME_BASE), BEFORE)   # Q-58
        g.between = 0


@register("unconfuse")
def unconfuse(g, arg: int = 0) -> None:
    g.player.t_flags &= ~ISHUH
    io.msgf(g, choose_str(g, "unconfuse.halu", "unconfuse"))


@register("unsee")
def unsee(g, arg: int = 0) -> None:
    from .const import R_SEEINVIS
    if g.options.fix_seeinvis and g.iswearing(R_SEEINVIS):
        return                     # Q-24 fix switch: still wearing a see-invisible ring when the potion ends keeps the effect
    for th in g.mlist:
        if (th.t_flags & ISINVIS) and see_monst(g, th):
            g.screen.mvaddch(th.t_pos.y, th.t_pos.x, th.t_oldch)
    g.player.t_flags &= ~CANSEE


@register("sight")
def sight(g, arg: int = 0) -> None:
    p = g.player
    if p.t_flags & ISBLIND:
        daemon.extinguish(g, "sight")
        p.t_flags &= ~ISBLIND
        if not (g.proom.r_flags & ISGONE):
            enter_room(g, g.hero)
        io.msgf(g, choose_str(g, "sight.halu", "sight"))


@register("nohaste")
def nohaste(g, arg: int = 0) -> None:
    g.player.t_flags &= ~ISHASTE
    io.msgf(g, "nohaste")


# ================================================================ hunger estimate (display only)
#
# The frontend shows a "Hungry N" countdown, and N must be a value the player can work out exactly from public
# information; it must never read food_left directly. Kept here is the player's range [g.food_lo, g.food_hi]
# (always containing the real food_left), updated only from public information:
# - at the start, HUNGERTIME (a rule constant);
# - each turn's use, following the two branches of stomach(): exactly 1 when food_left <= 0; otherwise
#   1 + the rings on both hands - the amulet flag. The amulet follows the rule's g.amulet rather than "is it in
#   the pack": it is set only when the amulet is picked up (a message, it appears in the pack) and cleared only
#   when it is dropped with d (a message); throwing it or having it stolen does not clear it. All of these are
#   events the player sees, so the flag is public information (counting the pack instead would add 1 per turn
#   after throwing the amulet). Rings count only as far as the player knows them: known rings use the uses[]
#   of rings.c ring_eat, where uses < 0 means random use (0 or 1; slow digestion 0 or -1); **unknown rings
#   always count with the range of every ring, [-1, 2], whatever their real kind** (otherwise the estimate
#   would leak the ring type);
# - turns the player cannot act (asleep, frozen, fainted: the no_command branch of command()): the player does
#   not know how many turns passed, so the upper bound stays ("maybe none passed") and the lower bound drops to
#   the lowest value the rules allow, FOOD_FLOOR (lowering it by one maximum use per real lost turn would make
#   the lower bound remember how many turns were lost, which the player does not know);
# - the moment a line is crossed (the original's message and status change are public): crossing the hungry
#   line puts the new value in [300 - max use, 299], the weak line in [150 - max use, 149], fainting at <= -1;
#   intersected with the current range;
# - eating: max(old, 0) + 1100 + rnd(400) (the random part is not public), capped at STOMACHSIZE.
# - Residue constraint: when every turn uses a fixed, known, non-random amount d, a value v known exactly before
#   losing control can only become v, v - d, v - 2d, ... while the player cannot act (once below 0 it drops by
#   exactly 1 per turn and the pattern ends). So a constraint is kept: "every possible value above 0 is
#   = food_res (mod food_mod)". A lost turn moves the lower bound to FOOD_FLOOR and keeps the upper bound
#   (independent of the real number of lost turns), and records food_mod = d, food_res = v mod d; each later
#   turn with the fixed use d lowers the residue by d. When a line is crossed the window is d wide
#   ([300 - d, 299]), and intersecting it with the residue leaves exactly one value: the player really can
#   work it out, so the number is shown. With d == 0 (wearing the amulet, no rings) and all values above 0, a
#   lost turn changes nothing. Turns with a non-fixed use, eating, or an inconsistent estimate clear the
#   constraint (food_mod = 1).
# When the range shrinks to one point (food_lo == food_hi), that is the value the player can work out exactly.
# Uses no random numbers and changes no rule state.

def _ring_food_range(g, hand: int):
    from .rings import RING_USES
    from .const import R_DIGEST
    ring = g.cur_ring[hand]
    if ring is None:
        return 0, 0
    if not g.ring_info[ring.o_which].oi_know:
        return -1, 2                              # unknown: the range of every possible ring
    eat = RING_USES[ring.o_which]
    if eat < 0:
        lo, hi = 0, 1
        return (-hi, -lo) if ring.o_which == R_DIGEST else (lo, hi)
    return eat, eat


def food_ring_unsure(g) -> bool:
    """Wearing an unknown ring, or a known ring with random use (uses < 0 in rings.c ring_eat)."""
    from .rings import RING_USES
    for ring in g.cur_ring:
        if ring is None:
            continue
        if not g.ring_info[ring.o_which].oi_know or RING_USES[ring.o_which] < 0:
            return True
    return False


FOOD_FLOOR = -(STARVETIME + 1)     # lowest food_left while still alive (stomach: starves only when old < -STARVETIME)


def _food_use_range(g):
    # Amulet: the rule's g.amulet (public information, see the notes above)
    l1, h1 = _ring_food_range(g, LEFT)
    l2, h2 = _ring_food_range(g, RIGHT)
    base = 1 - (1 if g.amulet else 0)
    return base + l1 + l2, base + h1 + h2


def _food_allowed(x: int, m: int, r: int) -> bool:
    return x <= 0 or m <= 1 or x % m == r


def _food_normalize(g) -> None:
    """Move [food_lo, food_hi] to the smallest / largest possible values that satisfy the residue constraint."""
    lo, hi, m, r = g.food_lo, g.food_hi, g.food_mod, g.food_res
    if m <= 1:
        return
    if lo >= 1:
        lo += (r - lo) % m
    if hi >= 1:
        hi -= (hi - r) % m
        if hi < 1:
            hi = 0
    if lo > hi:                                   # should not happen: on an inconsistent estimate drop the constraint and keep the range
        g.food_mod, g.food_res = 1, 0
        return
    g.food_lo, g.food_hi = lo, hi


def _food_est_turn(g, event: str | None, dmin: int, dmax: int) -> None:
    lo, hi = g.food_lo, g.food_hi
    exact = dmin == dmax
    if g.food_unseen and exact and dmin == 0 and lo >= 1:
        g.food_unseen = False                     # use is 0 and all values are above 0: a lost turn changes nothing
        return
    # Residue constraint: values above 0 after this turn = ? (mod m)
    m, r = g.food_mod, g.food_res
    if not exact:
        m, r = 1, 0
    elif g.food_unseen:
        if lo == hi and dmin >= 2:                # known exactly before losing control: afterwards only v - k*d
            m, r = dmin, lo % dmin
        elif m >= 2 and dmin % m != 0:
            m, r = 1, 0
        # otherwise keep it (d does not change while the player cannot act, nor does the residue of v - k*d)
    else:
        if m >= 2:
            r = (r - dmin) % m
    los, his = [], []
    if lo <= 0:                                   # the food_left <= 0 branch: exactly 1
        los.append(lo - 1)
        his.append(min(hi, 0) - 1)
    if hi >= 1:                                   # otherwise: 1 + rings - amulet
        los.append(max(lo, 1) - dmax)
        his.append(hi - dmin)
    nlo, nhi = min(los), max(his)
    if g.food_unseen:                             # the player does not know whether / how many turns passed
        nlo, nhi = FOOD_FLOOR, max(nhi, hi)
    g.food_unseen = False
    bound = {"hungry": (300 - dmax, 299), "weak": (150 - dmax, 149),
             "faint": (None, -1)}.get(event)
    if bound is not None:
        blo, bhi = bound
        if blo is not None:
            nlo = max(nlo, blo)
        nhi = min(nhi, bhi)
        if nlo > nhi:                             # should not happen (on an inconsistent estimate use the range from the line crossing)
            nlo, nhi = (blo if blo is not None else nhi - 10 ** 6), bhi
            m, r = 1, 0
    g.food_lo, g.food_hi = nlo, nhi
    g.food_mod, g.food_res = m, (r if m >= 2 else 0)
    _food_normalize(g)


def food_est_eat(g) -> None:
    from .const import HUNGERTIME, STOMACHSIZE
    g.food_lo = min(STOMACHSIZE, max(g.food_lo, 0) + HUNGERTIME - 200)
    g.food_hi = min(STOMACHSIZE, max(g.food_hi, 0) + HUNGERTIME - 200 + 399)
    g.food_mod, g.food_res = 1, 0                 # the random part is not public: the residue constraint is void


def food_estimate(g):
    """(remaining food the player can work out exactly, or None; why no number can be shown: 'ring' / 'time' / '')."""
    if food_ring_unsure(g):
        return None, "ring"
    if g.food_lo == g.food_hi:
        return g.food_lo, ""
    return None, "time"


@register("stomach")
def stomach(g, arg: int = 0) -> None:
    dmin, dmax = _food_use_range(g)               # display only: the use range the player knows at the start of this turn
    event = None
    try:
        event = _stomach(g)
    finally:
        _food_est_turn(g, event, dmin, dmax)


def _stomach(g):
    orig_hungry = g.hungry_state
    event = None
    if g.food_left <= 0:
        old = g.food_left
        g.food_left -= 1
        if old < -STARVETIME:
            death(g, "s")
        if g.no_command or g.rng.rnd(5) != 0:
            return None
        g.no_command += g.rng.rnd(8) + 4
        g.hungry_state = 3
        event = "faint"
        if not g.terse:
            io.addmsg(g, choose_str(g, "the munchies overpower your motor capabilities.  ",
                                    "you feel too weak from lack of food.  "))
        io.msg(g, choose_str(g, "You freak out", "You faint"),
               R(choose_str(g, "hunger.faint.halu", "hunger.faint"), terse=g.terse))
    else:
        oldfood = g.food_left
        # Q-03 (the spec has to decide): left hand first, then right
        left = ring_eat(g, LEFT)
        right = ring_eat(g, RIGHT)
        g.food_left -= left + right + 1 - (1 if g.amulet else 0)
        if g.food_left < MORETIME and oldfood >= MORETIME:
            g.hungry_state = 2
            event = "weak"
            io.msgf(g, choose_str(g, "hunger.weak.halu", "hunger.weak"))
        elif g.food_left < 2 * MORETIME and oldfood >= 2 * MORETIME:
            g.hungry_state = 1
            event = "hungry"
            io.msgf(g, choose_str(g, "hunger.hungry.halu", "hunger.hungry"), terse=g.terse)
    if g.hungry_state != orig_hungry:
        g.player.t_flags &= ~ISRUN
        g.running = False
        g.to_death = False
        g.count = 0
    return event


@register("come_down")
def come_down(g, arg: int = 0) -> None:
    p = g.player
    if not (p.t_flags & ISHALU):
        return
    daemon.kill_daemon(g, "visuals")
    p.t_flags &= ~ISHALU
    if p.t_flags & ISBLIND:
        return
    scr = g.screen
    for tp in g.lvl_obj:
        if cansee(g, tp.o_pos.y, tp.o_pos.x):
            scr.mvaddch(tp.o_pos.y, tp.o_pos.x, tp.o_type)
    seemonst = bool(p.t_flags & SEEMONST)
    for tp in g.mlist:
        y, x = tp.t_pos.y, tp.t_pos.x
        if cansee(g, y, x):
            if not (tp.t_flags & ISINVIS) or (p.t_flags & CANSEE):
                scr.mvaddch(y, x, tp.t_disguise)
            else:
                scr.mvaddch(y, x, g.chat(y, x))
        elif seemonst:
            scr.mvaddch(y, x, tp.t_type, standout=True)
    io.msgf(g, "comedown")


@register("visuals")
def visuals(g, arg: int = 0) -> None:
    """Hallucination display (spec 08 §4.6). All random calls use ui_rng (Q-02)."""
    if not g.after or (g.running and g.jump):
        return
    ui = g.ui_rng
    scr = g.screen
    for tp in g.lvl_obj:
        if cansee(g, tp.o_pos.y, tp.o_pos.x):
            scr.mvaddch(tp.o_pos.y, tp.o_pos.x, rnd_thing(g, ui))
    if not g.seenstairs and cansee(g, g.stairs.y, g.stairs.x):
        scr.mvaddch(g.stairs.y, g.stairs.x, rnd_thing(g, ui))
    seemonst = bool(g.player.t_flags & SEEMONST)
    for tp in g.mlist:
        y, x = tp.t_pos.y, tp.t_pos.x
        if see_monst(g, tp):
            if tp.t_type == "X" and tp.t_disguise != "X":
                scr.mvaddch(y, x, rnd_thing(g, ui))
            else:
                scr.mvaddch(y, x, chr(ui.rnd(26) + ord("A")))
        elif seemonst:
            scr.mvaddch(y, x, chr(ui.rnd(26) + ord("A")), standout=True)


@register("land")
def land(g, arg: int = 0) -> None:
    g.player.t_flags &= ~ISLEVIT
    io.msgf(g, choose_str(g, "land.halu", "land"))


@register("turn_see")
def turn_see_fuse(g, arg: int = 0) -> None:
    """The fuse set by fuse(turn_see, TRUE, ...) in potions.c: turn_see(TRUE)."""
    turn_see(g, bool(arg))


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .monsters import wanderer  # noqa: E402
from .rooms import enter_room  # noqa: E402
from .rings import ring_eat  # noqa: E402
from .rip import death  # noqa: E402
from .potions import turn_see  # noqa: E402
