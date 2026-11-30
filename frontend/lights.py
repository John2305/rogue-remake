"""Decorative light: timing parameters, the orb and ring of light of the wand of light, and the orbs remembered by the
frontend. Does not depend on pygame.

Frontend only: sends no keys, never reads truth(), uses none of the game's random numbers; the recording, the game
data in saves and the state hash are not affected. Light never stands for anything in the rules and reveals nothing
beyond the screen:

- Torches on the upper wall of a lit room are decoration only (the whole room is equally lit); where they hang depends
  on the walls visible on screen (scene32.SceneCache).
- In dark rooms / corridors the warm light of the hero's lantern only falls on cells visible right now (the original's
  ring around the hero); places not reached stay pitch black.
- Wand of light (the original message zap.light.room: the room is lit by a shimmering blue light): the wand is raised
  -> an orb flies out -> floats above the middle of the room -> cold blue light spreads in rings -> the orb stays in
  the air. Zapped in a corridor (zap.light.corridor) the original lights nothing, and no orb appears.
  Which room the orb stays in and where is remembered by LightState and kept in the save's side file (like item
  notes); cleared on a new level.

All timing parameters (milliseconds, "normal" speed) are here; change them here.
"""

from __future__ import annotations

import math

T = 32                                      # pixels per cell

# ---------------------------------------------------------------- things that keep moving in the scenery
TORCH_MS = 130                              # per flame frame (a 6-frame loop: 3 flame frames + 3 light levels; each torch is out of step with the others)
TORCH_LEVELS = (1, 2, 1, 0, 1, 2)           # light level of the glow in each of the 6 frames
LIGHT_ORB_PHASE_MS = 160                    # light orb: one phase every 160 ms (bobbing 1 pixel, three glow levels in turn)
ORB_BOB = (0, -1, 0, 1)
LANTERN_AT = (22, 16)                       # where the lantern is within the hero's cell (facing right; facing left x is 32 - 22)

# ---------------------------------------------------------------- wand of light
LIGHT_RAISE_MS = 150
LIGHT_POINT_MS = 100
LIGHT_FLY_ARC_PX = 22                       # how much higher than the straight line the top of the arc is
LIGHT_BLOOM_MS = 50
LIGHT_SPREAD_MARGIN_PX = 16
LIGHT_EDGE_BANDS_PX = (7, 7)                # outside the ring: half-density dither, quarter-density dither
LIGHT_HERO_RELAX_MS = 300                   # how long after the ring starts the hero lowers the wand
LIGHT_ORB_UP_PX = 56                        # how far above the room's centre the orb floats (actually min(56, room height / 2 - 40))
LIGHT_ORB_GROUND_PX = 30                    # how far below the orb the centre of the ring is (on the floor)
LIGHT_CAM_DELAY_MS = 40                     # how long after the ring starts the camera starts moving
LIGHT_CAM_EXTRA_MS = 180                    # camera duration = ring duration + this
LIGHT_CAM_EASE = "sine"
LIGHT_TIP = (46, 2)                         # the wand's tip relative to the top-left corner of the hero's cell (facing right; facing left x is 32 - 46)
LIGHT_TRAIL_MS = (10, 22, 36, 52, 70, 90)   # the trail while flying: one dot at the position this many ms ago

# ---------------------------------------------------------------- camera transition between "hero centred" and "whole lit room centred"
CAM_ROOM_MS = 360                           # entering / leaving a lit room (through a door): how long the camera pans
CAM_ROOM_EASE = "outcubic"                  # fast first, then slower, stopping on arrival (no bounce); a new target midway continues from the current position


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def light_fly_ms(dist_px: float) -> int:
    return int(clamp(10 * round((160 + 0.5 * dist_px) / 10), 200, 320))


def light_spread_ms(r_max_px: float) -> int:
    return int(clamp(10 * round((300 + 0.9 * r_max_px) / 10), 360, 700))


def ease(name: str, u: float) -> float:
    u = clamp(u, 0.0, 1.0)
    if name == "sine":                      # easeInOutSine
        return (1.0 - math.cos(math.pi * u)) / 2.0
    if name == "outquad":
        return 1.0 - (1.0 - u) * (1.0 - u)
    if name == "outcubic":
        return 1.0 - (1.0 - u) ** 3
    return u


def room_px(rect) -> tuple:
    """A room's rectangle (walls included) (top, left, bottom, right) (screen cells) -> map pixels (x0, y0, x1, y1)
    (the top edge of row 1 is y = 0)."""
    top, left, bottom, right = rect
    return (left * T, (top - 1) * T, (right + 1) * T, bottom * T)


def orb_spot(rect) -> tuple:
    """Where the orb stops (map pixels): above the middle of the room; in very low rooms it does not go past the upper wall."""
    x0, y0, x1, y1 = room_px(rect)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return (int(round(cx)), int(round(cy - min(LIGHT_ORB_UP_PX, (y1 - y0) / 2.0 - 40))))


def wand_plan(hero, facing: int, rect) -> dict:
    """The geometry and timing of a wand of light: hero = the hero's cell; facing = 1 right / -1 left; rect = the room
    being lit. Returns {tip the wand's tip, orb where the orb stops, c the ring's centre, rmax the ring's largest radius,
    fly_ms, spread_ms} (all pixels are map pixels)."""
    hy, hx = hero
    tx = hx * T + (LIGHT_TIP[0] if facing >= 0 else T - LIGHT_TIP[0])
    ty = (hy - 1) * T + LIGHT_TIP[1]
    orb = orb_spot(rect)
    c = (orb[0], orb[1] + LIGHT_ORB_GROUND_PX)
    x0, y0, x1, y1 = room_px(rect)
    rmax = max(math.hypot(c[0] - px, c[1] - py) for px in (x0, x1) for py in (y0, y1)) + LIGHT_SPREAD_MARGIN_PX
    return {"tip": (tx, ty), "orb": orb, "c": c, "rmax": rmax,
            "fly_ms": light_fly_ms(math.hypot(orb[0] - tx, orb[1] - ty)), "spread_ms": light_spread_ms(rmax)}


def fly_pos(plan: dict, s: float) -> tuple:
    """The orb's position while flying; s = 0..1 (already eased)."""
    (tx, ty), (ox, oy) = plan["tip"], plan["orb"]
    return (tx + (ox - tx) * s, ty + (oy - ty) * s - math.sin(math.pi * s) * LIGHT_FLY_ARC_PX)


def light_room_zapped(res) -> bool:
    """Whether this step's message records contain "the wand of light lit the room" (zap.light.room)."""
    for mr in getattr(res, "message_records", None) or ():
        for part in getattr(mr, "parts", ()) or ():
            r = getattr(part, "rec", None)
            if r is not None and getattr(r, "id", None) == "zap.light.room":
                return True
    return False


class LightState:
    """Light remembered by the frontend: the orbs left by wands of light on this level (orbs), and the memory of wall
    directions (walls, not saved).

    Each orb: {"rect": [top, left, bottom, right] (the room with walls, screen cells), "pos": [x, y] (the orb's
    position, map pixels, 32 per cell), "torch": bool (the room was already lit before the zap: torches stay, the orb
    is just an extra)}."""

    def __init__(self) -> None:
        self.level = None
        self.orbs: list = []
        self.walls: dict = {}
        self.dark: set = set()          # rooms the hero was in while not blind that really are dark: (row, left corner column, right corner column) of the upper wall. Not saved

    def reset(self) -> None:
        self.level = None
        self.orbs = []
        self.walls = {}
        self.dark = set()

    def note_room(self, view, hero, lit_rect) -> None:
        """Record whether the room the hero is in right now is lit or dark (screen and currently visible cells only).
        Not blind, standing on a room's floor and only seeing the ring around = this room is dark: from then on it
        never gets torches just because some floor cells stay on screen (the original does not erase floor while
        blind). Once lit (wand of light) it is taken off this table."""
        from . import scene32
        if lit_rect is not None:
            self.dark.discard((lit_rect[0], lit_rect[1], lit_rect[3]))
            return
        vis = getattr(view, "visible", None)
        if hero is None or not vis or len(vis) <= 1 or not scene32.floorish(view.screen, hero[0], hero[1]):
            return
        run = scene32.room_above(view.screen, hero[0], hero[1])
        if run is not None:
            self.dark.add(run)

    def on_view(self, view) -> None:
        """On every screen update: clear on a new level (in the original every trip up or down is a new level)."""
        lv = getattr(getattr(view, "status", None), "level", None) if view is not None else None
        if lv != self.level:
            self.level = lv
            self.orbs = []
            self.walls = {}
            self.dark = set()

    def add_orb(self, rect, was_lit: bool) -> dict:
        rect = [int(v) for v in rect]
        self.orbs = [o for o in self.orbs if o["rect"] != rect]
        o = {"rect": rect, "pos": list(orb_spot(rect)), "torch": bool(was_lit)}
        self.orbs.append(o)
        return o

    def cold_rects(self) -> tuple:
        """Rooms drawn in cold light without torches (dark rooms lit by a wand of light)."""
        return tuple(tuple(o["rect"]) for o in self.orbs if not o.get("torch"))

    # ------------------------------------------------------------ kept in the save's side file
    def to_dict(self) -> dict:
        return {"level": self.level, "orbs": [dict(o) for o in self.orbs]}

    def trivial(self) -> bool:
        return not self.orbs

    @staticmethod
    def from_dict(d) -> "LightState":
        out = LightState()
        if not isinstance(d, dict):
            return out
        lv = d.get("level")
        out.level = lv if isinstance(lv, int) else None
        for o in d.get("orbs") or ():
            try:
                rect = [int(v) for v in o["rect"]]
                pos = [int(v) for v in o["pos"]]
                if len(rect) == 4 and len(pos) == 2 and 1 <= rect[0] <= rect[2] <= 22 and 0 <= rect[1] <= rect[3] < 80:
                    out.orbs.append({"rect": rect, "pos": pos, "torch": bool(o.get("torch"))})
            except (KeyError, TypeError, ValueError):
                continue
        return out
