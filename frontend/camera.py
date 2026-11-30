"""The map camera. Does not depend on pygame.

- One cell is 32 canvas pixels (the whole level, 80x22, is 2560x704); the map area (canvas 0..1280 x
  MAP_Y..MAP_Y+352) shows 40x11 cells at a time. The camera = the position of the view's top-left corner within the
  whole map (32 per cell).
- Following: the camera is locked on the hero, with the centre of the hero's cell always in the middle of the map
  area; it does not shift to hug the map edge, and what lies outside the map is drawn dark (render.py).
- Dragging (free): dragging the main view with the left button / clicking or dragging the minimap only changes
  "where we look"; the hero does not move and no key is sent. Once away from the hero a "Back to you" button appears;
  Esc, F6 (rebindable), or any action of the hero (session._apply) jumps back.
- Positions are whole "scaled pixels", so dragging is accurate to one canvas pixel.

Smooth movement: while following, the camera aims at where the hero is *drawn*. While the hero slides from one cell
to the next, or the camera pans after a jump of several cells (original running, teleporting), the frontend's
animation (frontend/anim.py Animator.cam_drift()) gives how many cells are still left to the hero's cell by the rules
(drift); sync() adds it to the hero's cell before aiming. So the hero stays centred and the whole picture moves
smoothly, without wobble or bounce; when the animation is skipped / off, drift is 0 and the camera jumps straight
there. The computed goal is still assigned to pos directly (settle()).

- The map is drawn at 32 pixels per cell (frontend/world32.py); the smallest unit of position is one canvas pixel.
- The camera centres on "what is visible right now" (focus): when the hero is in a lit room (the whole room visible),
  the whole room is framed in the middle and the picture stays still while the hero moves inside; in corridors and
  dark rooms only the surroundings are visible and the hero stays centred. Only the terrain visible right now counts
  (scene32.lit_room), not detected monsters or remembered cells.
- Switching between the two kinds of target (walking through a door into or out of a lit room, a wand of light
  lighting the dark room the hero is in) is smooth (tween): from where the camera actually was at the switch, it moves
  to the new target with the given duration and easing; the tween is added on top of a moving target (following the
  hero), so together with the walking schedule the position stays a continuous function of time. A new switch during
  a tween continues from the current position without bouncing. With animations off there is no tween, it jumps.
  Time comes from tick(now) (called from Session.tick); a tween just created and not ticked yet counts as arrived
  (so when nothing ticks, as in tests and scripts, the camera does not stay at the old position).
"""

from __future__ import annotations

import math

from .lights import ease

CELL = 32                   # canvas pixels per cell
COLS, ROWS = 80, 22         # the whole level (screen rows 1..22)
VIEW_W, VIEW_H = 1280, 352  # the map area (canvas pixels)
MAP_Y = 124                 # top of the map area (same as layout.MAP_Y)


class Camera:
    def __init__(self) -> None:
        self.free = False           # True = dragged away from the hero
        self.anchor = None          # the hero's screen cell (row 1..22, column 0..79); None = no hero on screen
        self.goal = (0, 0)          # where the view's top-left corner should be (scaled pixels)
        self.pos = (0, 0)           # where the view's top-left corner is actually drawn
        self.focus = None           # centring a whole lit room = the room's centre (row, column, may end in .5); None = follow the hero
        self.smooth = True          # smooth transition when the target changes (False with animations off)
        self.tween = None           # transition in progress: {"off": start offset from the target, "t0", "delay", "dur", "ease"}
        self.plan = None            # transition parameters for the next target change (wand of light: follows the light's timing); cleared once used
        self.now = 0.0              # time of the last tick
        self._tkey = None           # the last target aimed at (("hero",) / ("room", room centre))
        self._snap = True           # jump straight there at the next aim (new level, back to the hero, at the start)

    # ------------------------------------------------------------ state
    @property
    def cs(self) -> int:
        """Canvas pixels per cell."""
        return CELL

    def centered(self, cell) -> tuple:
        """The view position that puts the centre of cell in the middle of the map area."""
        cs = self.cs
        row, col = cell
        return (col * cs + cs // 2 - VIEW_W // 2, (row - 1) * cs + cs // 2 - VIEW_H // 2)

    def sync(self, hero, drift=(0.0, 0.0), focus=None) -> None:
        """Call before every draw / after the state changes: records the hero's cell; while following, aims the view at
        the target: focus (the centre of a whole lit room) when it is not None, otherwise the hero (plus the
        animation's drift, in cells). A changed target starts a transition."""
        if hero is not None:
            self.anchor = tuple(hero)
        self.focus = focus
        if not self.free:
            if focus is not None:
                key = ("room", tuple(focus))
                gx, gy = self.centered(focus)
            elif self.anchor is not None:
                key = ("hero",)
                if drift and (drift[0] or drift[1]):
                    gx, gy = self.centered((self.anchor[0] + drift[0], self.anchor[1] + drift[1]))
                else:
                    gx, gy = self.centered(self.anchor)
            else:
                key = None
                gx, gy = self.centered((11.5, 39.5))        # no hero (not drawn yet): aim at the middle of the level
            # Snap to whole pixels (the hero is drawn on the map with the same rule, so while following the
            # hero is always exactly centred)
            goal = (_px(gx), _px(gy))
            if key != self._tkey:
                if self._snap or self._tkey is None or key is None or not self.smooth:
                    self.tween = None
                else:
                    self._retarget(goal)
                self._tkey = key
                self.plan = None
            self._snap = False
            self.goal = goal
        self.settle()

    def _retarget(self, goal) -> None:
        """The target changed: transition from the current actual position to the new target."""
        off = (self.pos[0] - goal[0], self.pos[1] - goal[1])
        if not (off[0] or off[1]):
            self.tween = None
            return
        p = self.plan or {}
        self.tween = {"off": off, "t0": None, "delay": float(p.get("delay", 0.0)),
                      "dur": max(0.001, float(p.get("dur", 0.36))), "ease": p.get("ease", "outcubic")}

    def tick(self, now: float) -> None:
        """Set the time (Session.tick): a transition is timed from the first tick after it was created."""
        self.now = now
        tw = self.tween
        if tw is not None and tw["t0"] is None:
            tw["t0"] = now

    def moving(self) -> bool:
        """A transition is in progress (app.py then paces frames)."""
        return self.tween is not None and not self.free

    def snap(self) -> None:
        """Jump straight there at the next aim (new level, loading a save, a new game)."""
        self.tween = None
        self.plan = None
        self._snap = True

    def settle(self) -> None:
        """Work out the actual drawing position (pos) from the goal and the transition."""
        tw = self.tween
        if tw is None or self.free:
            self.pos = self.goal
            return
        if tw["t0"] is None:
            u = 1.0                                         # not ticked yet: counts as arrived (see the module notes)
        else:
            u = (self.now - tw["t0"] - tw["delay"]) / tw["dur"]
        if u >= 1.0:
            if tw["t0"] is not None:
                self.tween = None
            self.pos = self.goal
            return
        k = 1.0 - ease(tw["ease"], u)
        self.pos = (self.goal[0] + _px(tw["off"][0] * k), self.goal[1] + _px(tw["off"][1] * k))

    def recenter(self) -> bool:
        """Back to the hero (to where the camera should be right now: in a lit room, the whole room centred). Returns
        whether the view had left the hero. Does nothing when it had not (every action of the hero calls it; a
        transition in progress finishes as usual)."""
        was = self.free
        if not was:
            return False
        self.free = False
        self.tween = None
        self.plan = None
        self._snap = True
        if self.anchor is not None:
            self.goal = self.centered(self.focus if self.focus is not None else self.anchor)
            self.goal = (_px(self.goal[0]), _px(self.goal[1]))
            self.pos = self.goal
        return was

    # ------------------------------------------------------------ dragging
    def _clamp(self, ox: int, oy: int) -> tuple:
        """The centre of the view never leaves the level (at most half a screen beyond the map is visible)."""
        cs = self.cs
        ox = max(-VIEW_W // 2, min(COLS * cs - VIEW_W // 2, ox))
        oy = max(-VIEW_H // 2, min(ROWS * cs - VIEW_H // 2, oy))
        return (int(ox), int(oy))

    def look_at(self, ox: int, oy: int) -> None:
        """Move the view's top-left corner to (ox, oy) (scaled pixels): leaves the hero (still counts as following when
        it coincides exactly with the hero being centred)."""
        self.goal = self._clamp(ox, oy)
        home = self.centered(self.focus if self.focus is not None else self.anchor) if self.anchor is not None else None
        self.free = home is None or self.goal != (_px(home[0]), _px(home[1]))
        self.tween = None
        self.pos = self.goal

    def look_at_cell(self, fy: float, fx: float) -> None:
        """Centre the view on a point of the map (in cells; fy = 0..22 from the top edge of row 1, fx = 0..80). Used by
        the minimap."""
        cs = self.cs
        self.look_at(int(round(fx * cs - VIEW_W / 2)), int(round(fy * cs - VIEW_H / 2)))

    # ------------------------------------------------------------ conversions
    def cell_rect(self, row: int, col: int) -> tuple:
        """Screen cell -> canvas rectangle (x, y, w, h) (part or all of it may be outside the map area)."""
        cs = self.cs
        ox, oy = self.pos
        return (col * cs - ox, MAP_Y + (row - 1) * cs - oy, cs, cs)

    def map_cell(self, x: int, y: int):
        """Canvas coordinates -> screen cell (row 1..22, column 0..79); None outside the map area or beyond the map."""
        if not (MAP_Y <= y < MAP_Y + VIEW_H and 0 <= x < VIEW_W):
            return None
        cs = self.cs
        ox, oy = self.pos
        mx, my = x + ox, y - MAP_Y + oy
        if mx < 0 or my < 0:
            return None
        col, row = mx // cs, my // cs + 1
        if not (1 <= row <= ROWS and 0 <= col < COLS):
            return None
        return (row, col)

    def view_cells(self) -> tuple:
        """The range visible now (in cells, may be fractional and beyond the level): (top, left, bottom, right), top /
        bottom measured from the top edge of row 1."""
        cs = self.cs
        ox, oy = self.pos
        return (oy / cs, ox / cs, (oy + VIEW_H) / cs, (ox + VIEW_W) / cs)

    def origin(self) -> tuple:
        """Where the map (top-left corner of row 1, column 0) is drawn on the canvas (32 per cell, drawn right there)."""
        return (-self.pos[0], MAP_Y - self.pos[1])


def _px(v: float) -> int:
    """Snap to whole pixels (to nearest, .5 always up: the same rule as drawing the hero on the map, so the two never
    differ by a pixel)."""
    return int(math.floor(v + 0.5))
