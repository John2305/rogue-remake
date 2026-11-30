"""Frame pacing for smooth animation while holding a key to walk. Changes no game state and sends no keys.

FramePacer (used by the main loop in app.py):
- While an animation plays, or a direction key is held (walking, or waiting to start walking), one frame is
  drawn every 1/60 s on a fixed schedule: pygame.event.wait(ms) sleeps until about 2 ms before the next frame
  (events arriving meanwhile are handled at once), then a high-resolution clock (time.monotonic,
  QueryPerformanceCounter on Windows) is spun until the deadline. Deadlines are accumulated by `period` rather
  than restarted from the moment of waking, so errors do not add up; when more than a frame behind, missed
  frames are skipped and the phase is kept.
- During that time (and only then) the Windows timer resolution is raised to 1 ms (winmm timeBeginPeriod(1))
  and restored afterwards (timeEndPeriod) to save power: outside animations the main loop still blocks waiting
  for events instead of spinning.
- Works headless as well (SDL_VIDEODRIVER=dummy).
"""

from __future__ import annotations

import sys
import time

FPS = 60
SPIN_S = 0.002            # spin for the last this-many seconds (event.wait can still oversleep by 1-2 ms at 1 ms resolution)


class HiResTimer:
    """Windows: raise the system timer resolution to 1 ms during animations (timeBeginPeriod) and restore it
    afterwards. Does nothing on other systems."""

    def __init__(self) -> None:
        self.on = False
        self._winmm = None
        if sys.platform == "win32":
            try:
                import ctypes
                self._winmm = ctypes.WinDLL("winmm")
            except Exception:
                self._winmm = None

    def set(self, on: bool) -> None:
        if on == self.on:
            return
        self.on = on
        if self._winmm is None:
            return
        try:
            if on:
                self._winmm.timeBeginPeriod(1)
            else:
                self._winmm.timeEndPeriod(1)
        except Exception:
            pass


class FramePacer:
    """Produces frames on a fixed schedule. The clock can be replaced (tests)."""

    def __init__(self, fps: int = FPS, clock=time.monotonic, hires: bool = True) -> None:
        self.period = 1.0 / fps
        self.clock = clock
        self.deadline = None          # the next frame's deadline; None = not pacing frames
        self.timer = HiResTimer() if hires else None

    @property
    def active(self) -> bool:
        return self.deadline is not None

    def start(self, now: float) -> None:
        """Start pacing frames: the first frame is now."""
        if self.deadline is None:
            self.deadline = now
            if self.timer is not None:
                self.timer.set(True)

    def stop(self) -> None:
        if self.deadline is not None:
            self.deadline = None
            if self.timer is not None:
                self.timer.set(False)

    def timeout_ms(self, now: float) -> int:
        """How many ms the main loop may wait for events this time (it wakes about SPIN_S before the deadline and
        spins the rest); 0 = do not wait (the deadline is about now)."""
        if self.deadline is None:
            return 0
        return max(0, int((self.deadline - SPIN_S - now) * 1000))

    def due(self, now: float) -> bool:
        return self.deadline is not None and now >= self.deadline - SPIN_S

    def spin(self) -> float:
        """Spin until the deadline (at most a little over SPIN_S) and return the time just after it."""
        d = self.deadline
        now = self.clock()
        if d is None:
            return now
        while now < d:
            now = self.clock()
        return now

    def advance(self, now: float) -> None:
        """A frame was drawn: the next deadline = this deadline + one frame; deadlines already passed (this frame
        took long) are skipped, keeping the phase."""
        if self.deadline is None:
            return
        nxt = self.deadline + self.period
        if nxt <= now:
            nxt += self.period * (int((now - nxt) / self.period) + 1)
        self.deadline = nxt


def hero_drawn(session):
    """Where the hero is drawn right now (map pixels, 32 per cell): the screen cell plus the animation offset.
    None when there is no hero."""
    try:
        hero = session.hero_pos()
    except Exception:
        return None
    if hero is None:
        return None
    y, x = float(hero[0] * 32), float(hero[1] * 32)
    a = getattr(session, "anim", None)
    if a is not None and a.clips:
        for p in a.poses():
            if p.letter == "@":
                y, x = p.cell[0] * 32 + p.oy, p.cell[1] * 32 + p.ox
                break
    return (round(y, 2), round(x, 2))
