"""fight.c: fight, attack, set_mname, swing, roll_em, prname, thunk, hit, miss, bounce, remove_mon,
killed (spec 04). The rnd(4) choosing hit / miss wording uses ui_rng (Q-02)."""

from __future__ import annotations

from .const import (BORE_LEVEL, CANHUH, GOLD, ISBLIND, ISCANC, ISHALU, ISHELD, ISHUH, ISMISL,
                    ISRUN, ISTARGET, LEFT, RIGHT, R_ADDDAM, R_ADDHIT, R_PROTECT, R_SUSTSTR,
                    SEEMONST, VS_MAGIC, VS_POISON, WEAPON, isupper)
from . import io, tables
from .msgrec import R, Rec, SEP, Txt, rec_of, word, weapon_word
from .chase import see_monst

H_NAMES = (" scored an excellent hit on ", " hit ", " have injured ", " swing and hit ",
           " scored an excellent hit on ", " hit ", " has injured ", " swings and hits ")
M_NAMES = (" miss", " swing and miss", " barely miss", " don't hit",
           " misses", " swings and misses", " barely misses", " doesn't hit")


def goldcalc(g) -> int:
    """#define GOLDCALC (rnd(50 + 10 * level) + 2)"""
    return g.rng.rnd(50 + 10 * g.level) + 2


def set_mname(g, tp) -> str:
    """A monster's name in messages (spec 08 §5.3). The rnd(26) while hallucinating uses ui_rng (Q-02)."""
    p = g.player
    if not see_monst(g, tp) and not (p.t_flags & SEEMONST):
        s = "it" if g.terse else "something"
        return Txt(s, Rec("mon", {"unseen": True, "terse": g.terse}))
    if p.t_flags & ISHALU:
        ch = g.screen.mvinch(tp.t_pos.y, tp.t_pos.x)
        if not isupper(ch):
            idx = g.ui_rng.rnd(26)
        else:
            idx = ord(ch) - ord("A")
        mname = tables.MONSTERS[idx].name
    else:
        mname = tables.MONSTERS[ord(tp.t_type) - ord("A")].name
    return Txt("the " + mname, Rec("mon", {"name": word("monster", mname).rec}))


def fight(g, mp, weap, thrown: bool) -> bool:
    """The player attacks the monster at mp (spec 04 §3)."""
    tp = g.moat_s(mp.y, mp.x)
    if tp is None:                         # the original (non-MASTER build) dereferences a null pointer
        g.add_log("fight_nothing", (mp.y, mp.x), "fight() found no monster")
        return False
    p = g.player
    g.count = 0
    g.quiet = 0
    # Q-26/Q-62 fix switches: remember whether the target was awake before runto()
    g.fix_target_running = bool(tp.t_flags & ISRUN)
    runto(g, mp)
    if tp.t_type == "X" and tp.t_disguise != "X" and not (p.t_flags & ISBLIND):
        tp.t_disguise = "X"
        if p.t_flags & ISHALU:
            ch = chr(g.ui_rng.rnd(26) + ord("A"))          # Q-02
            g.screen.mvaddch(tp.t_pos.y, tp.t_pos.x, ch)
        io.msgf(g, choose_str(g, "xeroc.halu", "xeroc"))
        if not thrown:
            return False
    mname = set_mname(g, tp)
    did_hit = False
    g.has_hit = g.terse and not g.to_death
    if roll_em(g, p, tp, weap, thrown):
        did_hit = False
        if thrown:
            thunk(g, weap, mname, g.terse)
        else:
            hit(g, None, mname, g.terse)
        if p.t_flags & CANHUH:
            did_hit = True
            tp.t_flags |= ISHUH
            p.t_flags &= ~CANHUH
            io.endmsg(g)
            g.has_hit = False
            io.msgf(g, "fight.hands", color=pick_color(g, "red"))
        if tp.t_stats.s_hpt <= 0:
            killed(g, tp, True)
        elif did_hit and not (p.t_flags & ISBLIND):
            io.msgf(g, "fight.confused", mon=mname)
        did_hit = True
    else:
        if thrown:
            bounce(g, weap, mname, g.terse)
        else:
            miss(g, None, mname, g.terse)
    return did_hit


def attack(g, mp) -> int:
    """A monster attacks the player (spec 04 §5). Returns -1 when the monster has left (leprechaun, nymph)."""
    p = g.player
    ps = g.pstats
    g.running = False
    g.count = 0
    g.quiet = 0
    if g.to_death and not (mp.t_flags & ISTARGET):
        g.to_death = False
        g.kamikaze = False
    if mp.t_type == "X" and mp.t_disguise != "X" and not (p.t_flags & ISBLIND):
        mp.t_disguise = "X"
        if p.t_flags & ISHALU:
            g.screen.mvaddch(mp.t_pos.y, mp.t_pos.x, chr(g.ui_rng.rnd(26) + ord("A")))
    mname = set_mname(g, mp)
    oldhp = ps.s_hpt
    gone = False
    if roll_em(g, mp, p, None, False):
        if mp.t_type != "I":
            if g.has_hit:
                io.addmsg(g, ".  ", SEP)
            hit(g, mname, None, False)
        elif g.has_hit:
            io.endmsg(g)
        g.has_hit = False
        if ps.s_hpt <= 0:
            death(g, mp.t_type)
        elif not g.kamikaze:
            oldhp -= ps.s_hpt
            if oldhp > g.max_hit:
                g.max_hit = oldhp
            if ps.s_hpt <= g.max_hit:
                g.to_death = False
        if not (mp.t_flags & ISCANC):
            t = mp.t_type
            if t == "A":
                rust_armor(g, g.cur_armor)
            elif t == "I":
                p.t_flags &= ~ISRUN
                if not g.no_command:
                    io.addmsg(g, "you are frozen")
                    if not g.terse:
                        io.addmsg(g, " by the %s" % mname)
                    io.endmsg(g, R("fight.frozen", mon=mname.rec, terse=g.terse))
                g.no_command += g.rng.rnd(2) + 2
                if g.no_command > BORE_LEVEL:
                    death(g, "h")
            elif t == "R":
                if not save(g, VS_POISON):
                    if not g.iswearing(R_SUSTSTR):
                        chg_str(g, -1)
                        io.msgf(g, "bite.weaker", terse=g.terse)
                    elif not g.to_death:
                        io.msgf(g, "bite.sust", terse=g.terse)
            elif t in ("W", "V"):
                if g.rng.rnd(100) < (15 if t == "W" else 30):
                    if t == "W":
                        if ps.s_exp == 0:
                            death(g, "W")
                        ps.s_lvl -= 1
                        if ps.s_lvl == 0:
                            ps.s_exp = 0
                            ps.s_lvl = 1
                        elif g.options.fix_wraith_drain:
                            # Q-27 fix switch: experience goes to the start of the level after the drain
                            ps.s_exp = (tables.E_LEVELS[ps.s_lvl - 2] + 1) if ps.s_lvl >= 2 else 1
                        else:
                            ps.s_exp = tables.E_LEVELS[ps.s_lvl - 1] + 1
                        fewer = g.rng.roll(1, 10)
                    else:
                        fewer = g.rng.roll(1, 3)
                    ps.s_hpt -= fewer
                    ps.s_maxhp -= fewer
                    if ps.s_hpt <= 0:
                        ps.s_hpt = 1
                    if ps.s_maxhp <= 0:
                        death(g, mp.t_type)
                    io.msgf(g, "fight.drain")
            elif t == "F":
                p.t_flags |= ISHELD
                g.vf_hit += 1
                if g.options.fix_flytrap:
                    # Q-28 fix switch: rewrite the damage string of this flytrap (the one holding the player)
                    mp.t_stats.s_dmg = "%dx1" % g.vf_hit
                else:
                    g.mon_dmg[ord("F") - ord("A")] = "%dx1" % g.vf_hit
                ps.s_hpt -= 1
                if ps.s_hpt <= 0:
                    death(g, "F")
            elif t == "L":
                lastpurse = g.purse
                g.purse -= goldcalc(g)
                if not save(g, VS_MAGIC):
                    g.purse -= goldcalc(g) + goldcalc(g) + goldcalc(g) + goldcalc(g)
                if g.purse < 0:
                    g.purse = 0
                remove_mon(g, mp.t_pos, mp, False)
                gone = True
                if g.purse != lastpurse:
                    io.msgf(g, "fight.purse")
            elif t == "N":
                steal = None
                nobj = 0
                for obj in g.pack:
                    if (obj is not g.cur_armor and obj is not g.cur_weapon
                            and obj is not g.cur_ring[LEFT] and obj is not g.cur_ring[RIGHT]
                            and is_magic(obj)):
                        nobj += 1
                        if g.rng.rnd(nobj) == 0:
                            steal = obj
                if steal is not None:
                    remove_mon(g, mp.t_pos, g.moat(mp.t_pos.y, mp.t_pos.x), False)
                    gone = True
                    leave_pack(g, steal, False, False)
                    io.msgf(g, "fight.stole", item=inv_name(g, steal, True))
                    # Q-42, the remake's choice (a) "steal one": only one item of a stack is taken and the rest stay
                    # in the pack (the original discard()s an object still in the pack, UB); for a single item
                    # leave_pack has already removed it
    elif mp.t_type != "I":
        if g.has_hit:
            io.addmsg(g, ".  ", SEP)
            g.has_hit = False
        if mp.t_type == "F":
            ps.s_hpt -= g.vf_hit
            if ps.s_hpt <= 0:
                death(g, mp.t_type)
        miss(g, mname, None, False)
    if g.fight_flush and not g.to_death:
        io.flush_type(g)
    g.count = 0
    io.status(g)
    return -1 if gone else 0


def swing(g, at_lvl: int, op_arm: int, wplus: int) -> bool:
    res = g.rng.rnd(20)
    need = (20 - at_lvl) - op_arm
    return res + wplus >= need


def _atoi(s: str, i: int) -> tuple[int, int]:
    """C atoi() starting at s[i]: skips whitespace, an optional sign, digits. Returns (value, end position)."""
    n = len(s)
    while i < n and s[i] in " \t\n\r\f\v":
        i += 1
    neg = False
    if i < n and s[i] in "+-":
        neg = s[i] == "-"
        i += 1
    v = 0
    while i < n and "0" <= s[i] <= "9":
        v = v * 10 + ord(s[i]) - 48
        i += 1
    return (-v if neg else v), i


def roll_em(g, thatt, thdef, weap, hurl: bool) -> bool:
    """Spec 04 §2."""
    att = thatt.t_stats
    dfn = thdef.t_stats
    p = g.player
    if weap is None:
        cp = att.s_dmg
        dplus = 0
        hplus = 0
    else:
        hplus = weap.o_hplus
        dplus = weap.o_dplus
        if weap is g.cur_weapon:
            if g.isring(LEFT, R_ADDDAM):
                dplus += g.cur_ring[LEFT].o_arm
            elif g.isring(LEFT, R_ADDHIT):
                hplus += g.cur_ring[LEFT].o_arm
            if g.isring(RIGHT, R_ADDDAM):
                dplus += g.cur_ring[RIGHT].o_arm
            elif g.isring(RIGHT, R_ADDHIT):
                hplus += g.cur_ring[RIGHT].o_arm
        cp = weap.o_damage
        if hurl:
            cw = g.cur_weapon
            if (weap.o_flags & ISMISL) and cw is not None and cw.o_which == weap.o_launch:
                cp = weap.o_hurldmg
                hplus += cw.o_hplus
                dplus += cw.o_dplus
            elif weap.o_launch < 0:
                cp = weap.o_hurldmg
    # +4 to hit when the defender is not acting (asleep / held)
    if g.options.fix_player_isrun and thdef is p:
        not_running = g.no_command > 0                       # Q-26 fix switch
    elif g.options.fix_player_isrun and thatt is p:
        not_running = not g.fix_target_running               # Q-62 fix switch
    else:
        not_running = not (thdef.t_flags & ISRUN)
    if not_running:
        hplus += 4
    def_arm = dfn.s_arm
    if thdef is p:
        if g.cur_armor is not None:
            def_arm = g.cur_armor.o_arm
        if g.isring(LEFT, R_PROTECT):
            def_arm -= g.cur_ring[LEFT].o_arm
        if g.isring(RIGHT, R_PROTECT):
            def_arm -= g.cur_ring[RIGHT].o_arm
    did_hit = False
    s = cp or ""
    i = 0
    while i < len(s):
        ndice, _ = _atoi(s, i)
        j = s.find("x", i)
        if j < 0:
            break
        i = j + 1
        nsides, _ = _atoi(s, i)
        hit_now = swing(g, att.s_lvl, def_arm, hplus + tables.STR_PLUS[att.s_str])
        if hit_now:
            proll = g.rng.roll(ndice, nsides)
            damage = dplus + proll + tables.ADD_DAM[att.s_str]
            dfn.s_hpt -= max(0, damage)
            did_hit = True
        j = s.find("/", i)
        if j < 0:
            break
        i = j + 1
    return did_hit


def prname(mname, upper: bool) -> str:
    s = "you" if mname is None else mname
    if upper and s:
        s = s[0].upper() + s[1:]
    return s


def thunk(g, weap, mname: str, noend: bool) -> None:
    if g.to_death:
        return
    wname = None
    if weap.o_type == WEAPON:
        wname = weapon_word(g, weap.o_which)
        io.addmsg(g, "the %s hits " % wname)
    else:
        io.addmsg(g, "you hit ")
    io.addmsg(g, mname, R("thunk", weapon=rec_of(wname), mon=rec_of(mname)))
    if not noend:
        io.endmsg(g)


def hit(g, er, ee, noend: bool) -> None:
    if g.to_death:
        return
    io.addmsg(g, prname(er, True))
    i = None
    if g.terse:
        s = " hit"
    else:
        i = g.ui_rng.rnd(4)                                   # Q-02
        if er is not None:
            i += 4
        s = H_NAMES[i]
    io.addmsg(g, s)
    if not g.terse:
        io.addmsg(g, prname(ee, False))
    io.tag(g, R("hit", er=rec_of(er), ee=rec_of(ee), i=i, terse=g.terse))
    if not noend:
        io.endmsg(g)


def miss(g, er, ee, noend: bool) -> None:
    if g.to_death:
        return
    io.addmsg(g, prname(er, True))
    if g.terse:
        i = 0
    else:
        i = g.ui_rng.rnd(4)                                   # Q-02
    if er is not None:
        i += 4
    io.addmsg(g, M_NAMES[i])
    if not g.terse:
        io.addmsg(g, " %s" % prname(ee, False))
    io.tag(g, R("miss", er=rec_of(er), ee=rec_of(ee), i=i, terse=g.terse))
    if not noend:
        io.endmsg(g)


def bounce(g, weap, mname: str, noend: bool) -> None:
    if g.to_death:
        return
    wname = None
    if weap.o_type == WEAPON:
        wname = weapon_word(g, weap.o_which)
        io.addmsg(g, "the %s misses " % wname)
    else:
        io.addmsg(g, "you missed ")
    io.addmsg(g, mname, R("bounce", weapon=rec_of(wname), mon=rec_of(mname)))
    if not noend:
        io.endmsg(g)


def remove_mon(g, mp, tp, waskill: bool) -> None:
    if tp is None:
        g.add_log("remove_nothing", (mp.y, mp.x), "remove_mon() with no monster")
        return
    for obj in list(tp.t_pack):
        obj.o_pos.copy_from(tp.t_pos)
        tp.t_pack.remove(obj)
        if waskill:
            fall(g, obj, False)
    my, mx = mp.y, mp.x
    if g.moat(my, mx) is not tp:                    # overlap and similar anomalies (Q-37): clear the cell anyway, as the original does
        g.add_log("overlap", (my, mx), "remove_mon: square holds another creature")
    g.set_moat(my, mx, None)
    g.screen.mvaddch(my, mx, tp.t_oldch)
    if tp in g.mlist:
        g.mlist.remove(tp)
    if tp.t_flags & ISTARGET:
        g.kamikaze = False
        g.to_death = False
        if g.fight_flush:
            io.flush_type(g)


def killed(g, tp, pr: bool) -> None:
    g.pstats.s_exp += tp.t_stats.s_exp
    if tp.t_type == "F":
        g.player.t_flags &= ~ISHELD
        g.vf_hit = 0
        g.mon_dmg[ord("F") - ord("A")] = "000x0"
    elif tp.t_type == "L":
        rp = tp.t_room
        if rp is not None and fallpos(g, tp.t_pos, rp.r_gold) and g.level >= g.max_level:
            gold = new_item(g)
            gold.o_type = GOLD
            gold.o_goldval = goldcalc(g)
            if save(g, VS_MAGIC):
                gold.o_goldval += goldcalc(g) + goldcalc(g) + goldcalc(g) + goldcalc(g)
            tp.t_pack.insert(0, gold)
    mname = set_mname(g, tp)
    remove_mon(g, tp.t_pos, tp, True)
    if pr:
        cont = g.has_hit
        if g.has_hit:
            io.addmsg(g, ".  Defeated ")
            g.has_hit = False
        else:
            if not g.terse:
                io.addmsg(g, "you have ")
            io.addmsg(g, "defeated ")
        io.msg(g, mname, R("defeated", mon=mname.rec, cont=cont, terse=g.terse))
    check_level(g)
    if g.fight_flush:
        io.flush_type(g)


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .chase import runto  # noqa: E402
from .misc import choose_str  # noqa: E402
from .gameinit import pick_color  # noqa: E402
from .move import rust_armor  # noqa: E402
from .misc import chg_str  # noqa: E402
from .monsters import save  # noqa: E402
from .rip import death  # noqa: E402
from .pack import leave_pack  # noqa: E402
from .things import inv_name  # noqa: E402
from .potions import is_magic  # noqa: E402
from .weapons import fall  # noqa: E402
from .weapons import fallpos  # noqa: E402
from .things import new_item  # noqa: E402
from .misc import check_level  # noqa: E402
