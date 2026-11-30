"""Test support only: a "debug start" that begins at level N, with the level and equipment that depth calls for.

This path is **not part of the game rules**; it exists so tests can cover deep levels. The game and the
frontend never call it. A game started this way records N in Recording.debug_depth and replay() rebuilds it
the same way.

How (after the normal start-up has finished and level 1 has been generated):
  1. set experience to the threshold of the target level + 1 and call check_level() (rolling hit points as usual);
  2. swap in armor and a weapon suited to the depth (identified, with bonuses), add some food and a few random items;
  3. level = N and generate that level (new_level).
All of these use the game's random numbers, so a debug-start game differs completely from a normal game with the
same seed.
"""

from __future__ import annotations

from .const import (ARMOR, BANDED_MAIL, CHAIN_MAIL, FOOD, ISKNOW, MAXPACK,
                    PLATE_MAIL, SCALE_MAIL, SPLINT_MAIL, SWORD, TWOSWORD, MACE)
from . import tables


def apply_debug_depth(g, depth: int) -> None:
    from .misc import check_level
    from .new_level import new_level
    from .pack import add_pack
    from .things import new_item, new_thing
    from .weapons import init_weapon
    depth = max(1, min(int(depth), 40))
    if depth == 1:
        return
    g.messages = []
    ps = g.pstats
    target = min(1 + (depth * 2) // 3, 16)
    if target > 1:
        ps.s_exp = tables.E_LEVELS[target - 2] + 1
        check_level(g)
    # armor
    if depth >= 15:
        which = PLATE_MAIL
    elif depth >= 11:
        which = BANDED_MAIL
    elif depth >= 8:
        which = SPLINT_MAIL
    elif depth >= 5:
        which = CHAIN_MAIL
    else:
        which = SCALE_MAIL
    arm = g.cur_armor
    arm.o_which = which
    arm.o_arm = tables.A_CLASS[which] - depth // 6
    arm.o_flags |= ISKNOW
    # weapon
    w = g.cur_weapon
    kind = TWOSWORD if depth >= 12 else (SWORD if depth >= 4 else MACE)
    group = w.o_group
    init_weapon(g, w, kind)
    w.o_group = group
    w.o_hplus = 1 + depth // 5
    w.o_dplus = 1 + depth // 5
    w.o_flags |= ISKNOW
    # food and random items
    for _ in range(depth // 4):
        if g.inpack >= MAXPACK - 1:
            break
        f = new_item(g)
        f.o_type = FOOD
        f.o_count = 1
        add_pack(g, f, True)
    for _ in range(depth // 2):
        if g.inpack >= MAXPACK - 1:
            break
        add_pack(g, new_thing(g), True)
    ps.s_hpt = ps.s_maxhp
    g.level = depth
    g.seenstairs = False
    new_level(g)
    g.messages = []


def apply_debug_kit(g) -> None:
    """Test support only: put one of every potion, scroll, wand and ring into the pack (while there is room),
    to cover item effects."""
    from .const import MAXPOTIONS, MAXRINGS, MAXSCROLLS, MAXSTICKS, POTION, RING, SCROLL, STICK
    from .pack import add_pack
    from .things import new_item
    from .sticks import fix_stick
    kinds = ([(POTION, w) for w in range(MAXPOTIONS)] + [(SCROLL, w) for w in range(MAXSCROLLS)]
             + [(STICK, w) for w in range(MAXSTICKS)] + [(RING, w) for w in range(MAXRINGS)])
    order = list(range(len(kinds)))
    for i in range(len(order) - 1, 0, -1):          # shuffled with the game generator (debug path only)
        j = g.rng.rnd(i + 1)
        order[i], order[j] = order[j], order[i]
    for k in order:
        if g.inpack >= MAXPACK:
            break
        t, w = kinds[k]
        o = new_item(g)
        o.o_type = t
        o.o_which = w
        o.o_count = 1
        o.o_arm = 11
        o.o_damage = o.o_hurldmg = "0x0"
        if t == STICK:
            fix_stick(g, o)
        if t == RING:
            o.o_arm = g.rng.rnd(3)
        add_pack(g, o, True)


def DEBUG_ONLY_new_game_at_depth(seed: int, depth: int, options=None, kit: bool = False):
    """For tests only. Returns a Game starting at level `depth`; kit=True also fills the pack with items."""
    from .game import Game
    return Game(seed, options, _debug_depth=depth, _debug_kit=kit)
