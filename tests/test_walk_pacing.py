"""Animation timing while holding a key to walk (frontend/pacing.py, the due of bindings.HoldRunner.poll, fit_s of
anim.build, t0 of Animator.play, camera rounding, the cached base image).

What these tests guard:
- Each walking step follows an exact schedule (when walking started + k x one step's interval); waking up a little late
  does not add up errors.
- A plain walking step: the slide lasts exactly one step's interval and its timeline starts at the step's scheduled
  time; the hero's drawn position changes at a steady speed with no pauses between steps; with the camera following,
  the hero is always drawn exactly in the middle (no one-pixel jitter).
- Frame pacing: deadlines accumulate by one frame; frames that took long skip the missed ones and keep the phase.
- The recording is unaffected: the same held walk gives the same recording and state hash with animations normal /
  fast / off.
- The cached base image: the picture is pixel-identical to drawing without the cache.
"""

import math
import os
import shutil
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from frontend.bindings import HOLD_DELAY, Bindings, HoldRunner  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.pacing import FramePacer, hero_drawn  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402

FRAME = 1.0 / 60


class HoldScheduleTest(unittest.TestCase):
    def test_due_on_exact_grid(self):
        h = HoldRunner()
        h.rate = 12.0
        P = 1.0 / 12
        h.press("right", "d", 0.0)
        dues = []
        t = 0.0
        # frames wake irregularly (16.7 ms per frame, sometimes 5 ms late)
        for i in range(200):
            t += FRAME + (0.005 if i % 7 == 3 else 0.0)
            if h.poll(t, True):
                dues.append(h.pending["due"])
        self.assertGreater(len(dues), 10)
        start = dues[0]
        for k, d in enumerate(dues):
            self.assertAlmostEqual(d, start + k * P, places=6)

    def test_far_behind_restarts(self):
        h = HoldRunner()
        h.rate = 10.0
        h.press("right", "d", 0.0)
        self.assertEqual(h.poll(HOLD_DELAY, True), "right")
        self.assertEqual(h.poll(HOLD_DELAY + 0.3, True), "right")       # stuck for 0.3 s: only one step is made up
        self.assertAlmostEqual(h.pending["due"], HOLD_DELAY + 0.3)
        self.assertIsNone(h.poll(HOLD_DELAY + 0.31, True))


class PacerTest(unittest.TestCase):
    def test_phase_kept(self):
        p = FramePacer(fps=60, hires=False)
        p.start(1.0)
        self.assertTrue(p.due(1.0))
        p.advance(1.005)
        self.assertAlmostEqual(p.deadline, 1.0 + FRAME)
        self.assertGreater(p.timeout_ms(1.006), 5)
        p.advance(1.0 + 2.5 * FRAME)                     # this frame took long: missed ones skipped, still on the 1/60 grid
        self.assertAlmostEqual(p.deadline, 1.0 + 3 * FRAME)
        p.stop()
        self.assertFalse(p.active)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        set_language("en")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed, anim="normal"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "modern"}))
        s.press("n")
        s.prefs["anim"] = anim
        return s

    @staticmethod
    def reach(s, d):
        dy, dx = {"w": (-1, 0), "s": (1, 0), "a": (0, -1), "d": (0, 1)}[d]
        y, x = s.hero_pos()
        n = 0
        while s.screen_char(y + dy * (n + 1), x + dx * (n + 1)) in ".#+":
            n += 1
        return n

    def walk(self, s, render=None, holds=4, secs=1.5):
        """Hold the key several times (each time in the direction that goes furthest), ticking a fake 60-frame clock;
        returns per frame (time, where the hero is drawn, whether this frame's timeline is only walking, whether
        walking)."""
        frames = []
        t = 1.0
        for _ in range(holds):
            if s.game.over:
                break
            while s.more_active:
                s.trigger("space")
            d = max("wasd", key=lambda k: (self.reach(s, k), k))
            s.key_down(d, t)
            end = t + secs
            while t < end + 0.3:
                t += FRAME
                if t >= end and s.hold.active():
                    s.key_up(d, t)
                if s.busy():
                    s.tick(t)
                if render is not None:
                    render()
                p = s.hold.pending
                frames.append((t, hero_drawn(s), all(c.kind == "move" for c in s.anim.clips),
                               bool(p is not None and p["walking"] and not p["stopped"])))
            t += 0.5
            if s.busy():
                s.tick(t)
        return frames


class WalkAnimTest(Base):
    def test_slide_fills_step_and_is_uniform(self):
        s = self.session(3)
        steps = []
        orig = s._walk_step

        def spy(fid):
            orig(fid)
            hero = [c for c in s.anim.clips if c.kind == "move" and c.unit == "@"]
            if hero and all(c.kind == "move" for c in s.anim.clips):
                steps.append((s.hold.pending["due"] if s.hold.pending else None, s.anim.t0, hero[0].dur))
        s._walk_step = spy
        frames = self.walk(s)
        self.assertGreater(len(steps), 8)
        P = s.hold.period()
        for due, t0, dur in steps:
            self.assertAlmostEqual(dur, P)                   # the slide fills exactly one step
            self.assertEqual(t0, due)                        # timed from the step's scheduled time
        # While walking, plain walking: the hero moves every frame, the same distance per frame (one cell / frames per step)
        moved = []
        for a, b in zip(frames, frames[1:]):
            if a[3] and b[3] and a[2] and b[2] and a[1] and b[1]:
                moved.append(abs(b[1][0] - a[1][0]) + abs(b[1][1] - a[1][1]))
        self.assertGreater(len(moved), 30)
        self.assertEqual(sum(1 for m in moved if m == 0), 0, moved)
        per = 32.0 * FRAME / P                               # the hero's drawn position counts 32 pixels per cell
        self.assertTrue(all(abs(m - per) < 0.05 or abs(m - 2 * per) < 0.05 for m in moved), moved)

    def test_camera_keeps_hero_centered(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        r, canvas = Renderer(), pygame.Surface((W, H))
        s = self.session(3)
        offs = set()

        def render():
            r.draw(canvas, s)
            cam = s.camera()
            pos = hero_drawn(s)
            if pos is None or cam.focus is not None or cam.tween is not None:
                return          # in a lit room the camera frames the whole room (the hero walks inside it); transitions through doors do not count
            # hero_drawn and the camera both count in 32-pixel map pixels and snap to whole pixels the same way
            offs.add((int(math.floor(pos[1] + 0.5)) - cam.pos[0], int(math.floor(pos[0] + 0.5)) - 32 - cam.pos[1]))
        self.walk(s, render=render, holds=3, secs=1.0)
        self.assertEqual(len(offs), 1, offs)                 # while the camera follows the hero, the hero is always drawn at the same canvas position

    def walk_steps(self, s, holds=5, steps=12):
        """Hold the key several times, releasing it after `steps` steps each time (or when walking stops by itself).
        Released by step count rather than by time: with a monster in view each step waits for its animation, so holding
        for one second gives different step counts with animations normal / fast / off, while what each step does is
        still decided only by the screen, independent of the animation."""
        t = 1.0
        for _ in range(holds):
            if s.game.over:
                break
            while s.more_active:
                s.trigger("space")
            d = max("wasd", key=lambda k: (self.reach(s, k), k))
            n0 = len(s.game.recording.chunks)
            s.key_down(d, t)
            for _ in range(3000):
                t += FRAME
                if s.busy():
                    s.tick(t)
                p = s.hold.pending
                if p is None or p["stopped"] or len(s.game.recording.chunks) - n0 >= steps:
                    break
            s.key_up(d, t)
            for _ in range(90):
                t += FRAME
                if s.busy():
                    s.tick(t)

    def test_same_recording_any_anim(self):
        out = []
        for anim in ("normal", "fast", "off"):
            s = self.session(7, anim)
            self.walk_steps(s, holds=5)
            out.append((list(s.game.recording.chunks), s.game.state_digest()))
        self.assertGreater(len(out[0][0]), 10)
        self.assertEqual(out[0], out[1])
        self.assertEqual(out[0], out[2])


class MapCacheTest(Base):
    def test_cached_draw_matches_uncached(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        r = Renderer()
        a, b = pygame.Surface((W, H)), pygame.Surface((W, H))
        s = self.session(5)
        n = 0

        def render():
            nonlocal n
            n += 1
            if n % 3:
                return
            r.draw(a, s)
            r._mbase = None                                  # draw again without the cache
            r.draw(b, s)
            self.assertEqual(pygame.image.tobytes(a, "RGB"), pygame.image.tobytes(b, "RGB"))
        self.walk(s, render=render, holds=2, secs=0.8)
        self.assertGreater(n, 30)


if __name__ == "__main__":
    unittest.main()
