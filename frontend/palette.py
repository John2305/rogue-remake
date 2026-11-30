"""Fixed palette: DawnBringer 16 (DB16). Tiles, fonts and the interface use only these 16 colours.

DIM[i] is the "dimming table": colour i in a cell that is "remembered but not visible right now" becomes palette
colour DIM[i]. Cooler and darker overall (like a memory by moonlight), so bright things stay recognisable when dimmed
and dark things sink into the background. It is used for "remembered" text and the like in the interface.
"""

from __future__ import annotations

# indices 0..15 (also written as the hex digits '0'..'f')
HEX = (
    "#140c1c",  # 0 near black (outlines, background)
    "#442434",  # 1 dark purple-brown
    "#30346d",  # 2 dark blue
    "#4e4a4e",  # 3 dark grey
    "#854c30",  # 4 brown
    "#346524",  # 5 dark green
    "#d04648",  # 6 red
    "#757161",  # 7 grey-brown
    "#597dce",  # 8 blue
    "#d27d2c",  # 9 orange
    "#8595a1",  # a light grey-blue
    "#6daa2c",  # b green
    "#d2aa99",  # c skin
    "#6dc2ca",  # d cyan
    "#dad45e",  # e yellow
    "#deeed6",  # f near white
)


def _rgb(h: str) -> tuple[int, int, int]:
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


RGB = tuple(_rgb(h) for h in HEX)

# Dimming table: DIM[i] = the palette index colour i becomes when dimmed
DIM = (
    0,   # 0 near black       -> near black
    0,   # 1 dark purple-brown -> near black
    1,   # 2 dark blue        -> dark purple-brown
    2,   # 3 dark grey        -> dark blue
    1,   # 4 brown            -> dark purple-brown
    2,   # 5 dark green       -> dark blue
    1,   # 6 red              -> dark purple-brown
    3,   # 7 grey-brown       -> dark grey
    2,   # 8 blue             -> dark blue
    4,   # 9 orange           -> brown
    3,   # a light grey-blue  -> dark grey
    5,   # b green            -> dark green
    7,   # c skin             -> grey-brown
    8,   # d cyan             -> blue
    7,   # e yellow           -> grey-brown
    10,  # f near white       -> light grey-blue
)

# Interface colours (indices)
BG = 0
TEXT = 15
TEXT_DIM = 10
ACCENT = 14
WARN = 6
INFO = 13                       # light cyan #6DC2CA: ordinary informative hints (e.g. the path of the game logs folder), not like an error
PANEL = 2
PANEL_EDGE = 8
STANDOUT_BG = 2
STANDOUT_EDGE = 13


def rgb(i: int) -> tuple[int, int, int]:
    return RGB[i]


def dim_rgb(i: int) -> tuple[int, int, int]:
    return RGB[DIM[i]]
