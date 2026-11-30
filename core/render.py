"""Text-mode output: the screen rows and a full-truth map for tests and tools."""

from __future__ import annotations

from .const import F_PASS, F_REAL, F_TMASK, NUMCOLS, NUMLINES, PLAYER, STATLINE, TRAP
from . import io


def is_trap_cell(ch: str, fl: int) -> bool:
    """A trap cell: already shown as '^', or not a passage, F_REAL cleared and not a hidden door ('|' '-')."""
    if ch == TRAP:
        return True
    return not (fl & F_PASS) and not (fl & F_REAL) and ch not in ("|", "-")


def truth_rows(g, secrets: bool = False) -> list[str]:
    rows = []
    for y in range(NUMLINES):
        if y == 0 or y == STATLINE:
            rows.append(" " * NUMCOLS)
            continue
        line = []
        for x in range(NUMCOLS):
            i = y * NUMCOLS + x
            ch = g.p_ch[i]
            fl = g.p_flags[i]
            if secrets:
                if not (fl & F_REAL) and not (fl & F_PASS) and ch in ("|", "-"):
                    ch = "&"                                   # hidden door
                elif (fl & F_PASS) and not (fl & F_REAL) and ch == " ":
                    ch = "~"                                   # hidden passage cell
                elif is_trap_cell(ch, fl) and ch in (".", TRAP):
                    ch = str(fl & F_TMASK)                     # trap type
            m = g.p_monst[i]
            if m is not None:
                ch = m.t_type
            if g.hero.y == y and g.hero.x == x:
                ch = PLAYER
            line.append(ch)
        rows.append("".join(line))
    sc = io.StatusCache()
    sc.hpwidth = len(str(g.pstats.s_maxhp)) if g.pstats.s_maxhp else 0
    arm = g.cur_armor.o_arm if g.cur_armor is not None else g.pstats.s_arm
    rows[STATLINE] = io.status_text(g, sc, arm)[:NUMCOLS].ljust(NUMCOLS)
    return rows


def render_truth_map(game, secrets: bool = False) -> str:
    """The whole level's truth (TRUTH: tests and debugging only). Player '@' > the monster's real type > map character.

    With secrets=True hidden things are marked too: hidden doors '&', hidden passage cells '~', trap types '0'..'7'.
    """
    g = game._g if hasattr(game, "_g") else game
    return "\n".join(truth_rows(g, secrets))


def screen_rows(g) -> list[str]:
    return [g.screen.row(y) for y in range(NUMLINES)]
