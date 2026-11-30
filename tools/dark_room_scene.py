"""A fixed "dark room + wand of light" scene, for tests and measuring tools.

Uses core's debug start (test-only; the recording keeps debug_depth / debug_kit, so replays match): seed 1, level 10,
with a full kit; the hero starts in a 20x5 dark room with a wand of light in the pack and no monster in view (found
by trying seeds one by one under the current rules; if core's rules change, search again with `find()`).

    s = dark_room_session(Session(...))     # start this game
    zap_light(s)                            # send the original z, h and the wand's letter
"""

from __future__ import annotations

SEED, DEPTH = 1, 10


def dark_room_session(s):
    """Start this game on Session s (without the title screen). Returns s."""
    from core.debug_start import DEBUG_ONLY_new_game_at_depth
    from core.const import ISDARK
    s.store = s.main_store
    s.start(DEBUG_ONLY_new_game_at_depth(SEED, DEPTH, s.options, kit=True))
    r = s.game._g.proom
    assert r is not None and (r.r_flags & ISDARK), "scene changed: the hero is not in a dark room (did core's rules change? search again with find())"
    assert wand_letter(s) is not None, "scene changed: no wand of light in the pack"
    return s


def wand_letter(s):
    from core.const import STICK, WS_LIGHT
    for o in s.game._g.pack:
        if o.o_type == STICK and o.o_which == WS_LIGHT:
            return o.o_packch
    return None


def zap_light(s) -> None:
    """Zap the wand of light: the original z -> direction h -> the wand's letter (light ignores the direction, but the
    original still asks for one first)."""
    letter = wand_letter(s)
    s.press("z")
    s.press("h")
    s.press(letter)


def find(limit: int = 400):
    """Search for the scene again: the hero starts in a dark room, a wand of light in the pack, no monster in view."""
    from core.debug_start import DEBUG_ONLY_new_game_at_depth
    from core.const import ISDARK, ISGONE, STICK, WS_LIGHT
    for seed in range(1, limit):
        for depth in (6, 8, 10):
            g = DEBUG_ONLY_new_game_at_depth(seed, depth, kit=True)
            st = g._g
            r = st.proom
            if r is None or not (r.r_flags & ISDARK) or (r.r_flags & ISGONE) or r.r_max.x < 6:
                continue
            if not any(o.o_type == STICK and o.o_which == WS_LIGHT for o in st.pack):
                continue
            if any("A" <= ch <= "Z" for row in g.view().screen[1:23] for ch in row):
                continue
            return seed, depth
    return None
