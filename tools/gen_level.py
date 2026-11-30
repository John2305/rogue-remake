"""Debugging tool: generate the level for a given seed and depth and print it as a character map.

Usage (from the repository root):
    .venv\\Scripts\\python.exe tools\\gen_level.py --seed 12345 --level 5
    .venv\\Scripts\\python.exe tools\\gen_level.py --seed 12345 --level 5 --out lvl5.txt

"Level N" means: start a game with the seed (generating level 1), then N-1 times `level++; new_level()` without any
turn passing (the same calls as the '>' command's d_level(), but without walking to the stairs or going through the
command() loop). This differs from really playing down to level N (real play uses random numbers every turn); it is
only for debugging and checking the generator.

Output: the truth map, the truth map with hidden things marked, the player's view (screen buffer), lists of rooms /
monsters / items / traps, and the log.
This tool reads the TRUTH interface, for debugging only.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game, GameOptions  # noqa: E402
from core import tables  # noqa: E402
from core.const import (AMULET, ARMOR, FOOD, GOLD, ISCURSED, POTION, RING, SCROLL,  # noqa: E402
                        STICK, WEAPON)

LEGEND = """Legend (symbols used only by the secrets view, not part of the original character set):
  &  hidden door    ~  hidden passage cell    0..7  trap type (0 trapdoor 1 arrow 2 sleeping gas 3 beartrap
  4 teleport 5 poison dart 6 rust 7 mysterious); monsters show their real kind, a xeroc's disguise is in the monster list"""


def item_desc(g, it) -> str:
    """Real item names for debugging (not the original inv_name)."""
    t = it.type
    cur = " cursed" if it.flags & ISCURSED else ""
    if t == POTION:
        return f"{it.count} potion of {tables.POT_INFO[it.which].name} ({g.p_colors[it.which]})"
    if t == SCROLL:
        return f"{it.count} scroll of {tables.SCR_INFO[it.which].name} ('{g.s_names[it.which]}')"
    if t == FOOD:
        return f"{it.count} {'ration' if it.which == 0 else 'fruit'}"
    if t == WEAPON:
        return (f"{it.count} {it.hplus:+d},{it.dplus:+d} {tables.WEAP_INFO[it.which].name}"
                f" grp{it.group}{cur}")
    if t == ARMOR:
        ench = tables.A_CLASS[it.which] - it.arm
        return f"{ench:+d} {tables.ARM_INFO[it.which].name} [AC {it.arm}]{cur}"
    if t == RING:
        bonus = f" [{it.arm:+d}]" if it.which in (0, 1, 7, 8) else ""
        return f"ring of {tables.RING_INFO[it.which].name}{bonus} ({g.r_stones[it.which]}){cur}"
    if t == STICK:
        return (f"{g.ws_type[it.which]} of {tables.WS_INFO[it.which].name} [{it.arm} charges]"
                f" ({g.ws_made[it.which]})")
    if t == GOLD:
        return f"{it.arm} gold"
    if t == AMULET:
        return "The Amulet of Yendor"
    return f"?{t!r}"


def report(game: Game, seed: int) -> str:
    tv = game.truth()
    g = game._g
    out = []
    a = out.append
    nmaze = sum(r.maze for r in tv.rooms)
    ndark = sum(r.dark and not r.gone for r in tv.rooms)
    ngone = sum(r.gone for r in tv.rooms)
    a(f"seed {seed}  level {tv.level}  (maze rooms {nmaze}, dark rooms {ndark}, gone rooms {ngone},"
      f" traps {len(tv.traps)}, monsters {len(tv.monsters)}, objects {len(tv.objects)})")
    a("")
    a("== truth map ==")
    a(game.render_truth())
    a("")
    a("== truth map (hidden things marked) ==")
    a(game.render_truth(secrets=True))
    a(LEGEND)
    a("")
    a("== player's view (screen buffer, at the start / on entering this level) ==")
    a(game.view().screen_text())
    a("")
    a("== rooms ==")
    for r in tv.rooms:
        kind = "gone" if r.gone else ("maze" if r.maze else ("dark" if r.dark else "lit"))
        gold = f" gold {r.goldval} at {r.gold}" if r.goldval else ""
        a(f"  rooms[{r.index}] {kind:4s} pos {r.pos} size {r.size}{gold} exits {list(r.exits)}")
    for r in tv.passages:
        if r.exits:
            a(f"  passages[{r.index}] exits {list(r.exits)}")
    a("== monsters (mlist order) ==")
    for m in tv.monsters:
        dis = f" disguised as {m.disguise!r}" if m.disguise != m.type else ""
        pack = "; carries " + ", ".join(item_desc(g, i) for i in m.pack) if m.pack else ""
        a(f"  {m.type} {tables.MONSTERS[ord(m.type) - 65].name} at {m.pos} hp {m.hp} lvl {m.lvl}"
          f" flags {m.flags:#o} room {m.room}{dis}{pack}")
    a("== items on the floor (lvl_obj order) ==")
    for o in tv.objects:
        a(f"  {o.type} at {o.pos}: {item_desc(g, o)}")
    a("== traps ==")
    for t in tv.traps:
        a(f"  {t.pos}: {tables.TR_NAME[t.kind]}{' (found)' if t.found else ''}")
    a(f"== stairs {tv.stairs}   player {tv.player.pos} in {tv.player.room}")
    a("== log ==")
    for rec in game.log:
        a(f"  level {rec.level} {rec.kind} {rec.pos} {rec.detail}")
    return "\n".join(out) + "\n"


def make_level(seed: int, level: int, options: GameOptions | None = None) -> Game:
    game = Game(seed, options)
    for _ in range(level - 1):
        game._debug_descend()
    return game


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--out", help="write to this file (default: print to standard output)")
    args = ap.parse_args()
    text = report(make_level(args.seed, args.level), args.seed)
    if args.out:
        d = os.path.dirname(args.out)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
