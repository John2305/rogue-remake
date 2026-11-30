"""Holding a key to walk.

What these tests guard (the frontend only sends direction keys for the player, deciding from what is visible on screen):
- Corridor junctions: every branch already on the map before this step and the current direction still open -> no
  stop; the current direction is a dead end -> stop; a branch seen for the first time this step -> stop. Turning at
  bends works as before.
- Holding works with monsters in view: the next step would bump into a monster -> stop (never attacking for the
  player); a monster not seen during this hold appears -> stop; ones already seen do not stop it; being hit by
  monsters does not stop it; losing hit points without a monster attacking (a trap) still stops it.
- A step with a monster in view: the animation is not compressed and the next step waits for it; plain walking steps
  follow one another as before.
"""

import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core.msgrec import MsgRecord, Part, R  # noqa: E402
from frontend.bindings import DIR_DELTA, HOLD_DELAY, MOVE_KEYS, Bindings, HoldRunner  # noqa: E402
from frontend.controls import ControlsMixin  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.i18n.records import Msg  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def hit_msg():
    return Msg("x", MsgRecord(parts=(Part(R("hit", er=R("mon", name=R("w", c="monster", s="bat")), ee=None), "x"),)))


class World(ControlsMixin):
    """A fake level: rows is the real terrain; with fog=True the player's screen only shows cells next to where the hero
    has been (diagonals included), as in a corridor in the original. on_step(self, step number) is called after each
    step (tests use it to place monsters and take hit points)."""
    modern = True

    def __init__(self, rows, hero, fog=False, on_step=None):
        self.rows = [list(r.ljust(80)) for r in rows]
        self.pos = hero
        self.fog = fog
        self.known = set()
        self.on_step = on_step
        self.hold = HoldRunner()
        self.sent = []
        self.ui = []
        self.hp = 10
        self.msgs = ()
        self.mons = {}                                 # (row, column) -> letter (monsters visible on screen)
        self.game = SimpleNamespace(recording=SimpleNamespace(chunks=self.sent))
        self.result = SimpleNamespace(messages=(), more_points=())
        self._view()

    def _view(self):
        y, x = self.pos
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                self.known.add((y + dy, x + dx))
        scr = []
        for r, row in enumerate(self.rows):
            line = []
            for c, ch in enumerate(row):
                if (r, c) == self.pos:
                    ch = "@"
                elif (r, c) in self.mons:
                    ch = self.mons[(r, c)]
                elif self.fog and (r, c) not in self.known:
                    ch = " "
                line.append(ch)
            scr.append("".join(line))
        self.view = SimpleNamespace(screen=tuple([""] + scr + [""] * (23 - len(scr))),
                                    status=SimpleNamespace(hp=self.hp))

    def at_command(self):
        return True

    def hero_pos(self):
        return (self.pos[0] + 1, self.pos[1])

    def screen_char(self, y, x):
        row = self.view.screen[y] if 0 <= y < len(self.view.screen) else ""
        return row[x] if 0 <= x < len(row) else " "

    def _move(self, fid, variant):
        k = MOVE_KEYS[fid]
        self.sent.append(k)
        self.msgs = ()
        dy, dx = DIR_DELTA[k]
        y, x = self.pos
        if self.rows[y + dy][x + dx] in "#+." and (y + dy, x + dx) not in self.mons:
            self.pos = (y + dy, x + dx)
        if self.on_step is not None:
            self.on_step(self, len(self.sent))
        self._view()

    def run(self, fid="right", polls=40):
        self.hold.press(fid, "d", 0.0)
        t = HOLD_DELAY
        for _ in range(polls):
            f = self.hold.poll(t, True)
            if f:
                self._walk_step(f)
            t += 0.1
        self.hold.cancel()
        return "".join(self.sent)


FORK = ["          ",
        " ######   ",
        "   #      ",
        "   #      "]
TEE = ["   #      ",
       " ###      ",
       "   #      "]
BEND = ["          ",
        " ####     ",
        "    #     ",
        "    ###   "]


class ForkTest(unittest.TestCase):
    def test_first_visit_stops_then_known_fork_passes(self):
        w = World(FORK, (1, 1), fog=True)
        # Reaching the junction for the first time: the branch to the right is seen for the first time this step -> stop
        self.assertEqual(w.run(), "ll")
        self.assertEqual(w.pos, (1, 3))
        # Keep holding: walk right from the junction to the end (so that stretch has been seen)
        w.sent.clear()
        self.assertEqual(w.run(), "lll")
        # Back to the start and again: every branch of this junction is on the map and the held direction is open -> no
        # stop, all the way to the end
        w.pos = (1, 1)
        w._view()
        w.sent.clear()
        self.assertEqual(w.run(), "lllll")
        self.assertEqual(w.pos, (1, 6))

    def test_side_branch_never_visited_still_counts_as_known(self):
        """A branch never walked into but shown on the map long ago (seen when passing): counts as known, no stop."""
        w = World(FORK, (1, 1), fog=True)
        w.run()
        w.sent.clear()
        w.run()
        self.assertNotIn((3, 3), w.known)                    # the far end of the branch going down was never visited
        w.pos = (1, 6)
        w._view()
        w.sent.clear()
        self.assertEqual(w.run("left"), "hhhhh")             # walking back from the other end: no stop either

    def test_dead_ahead_stops_even_when_known(self):
        w = World(TEE, (1, 1))                               # the whole map has been shown for a long time
        self.assertEqual(w.run(), "ll")                      # the held direction is a dead end (a T junction) -> stop, never choosing for the player
        self.assertEqual(w.pos, (1, 3))

    def test_bend_still_turns(self):
        w = World(BEND, (1, 1), fog=True)
        self.assertEqual(w.run(), "llljjll")                 # turning at bends works as before
        self.assertEqual(w.pos, (3, 6))

    def test_unknown_branch_revealed_this_step_stops(self):
        """A branch of the junction only shows up in this step (blank there before) -> stop."""
        w = World(FORK, (1, 1))
        w.rows[1][4] = " "                                   # the cell to the right is not on the map yet

        def reveal(world, n):
            if n == 2:
                world.rows[1][4] = "#"                       # seen only in the step reaching the junction
        w.on_step = reveal
        self.assertEqual(w.run(), "ll")


class MonsterTest(unittest.TestCase):
    LINE = ["            ",
            " ########## ",
            "            "]

    def test_known_monster_does_not_stop_but_new_one_does(self):
        w = World(self.LINE, (1, 1))
        w.mons[(0, 9)] = "B"                                 # a monster visible from the start (not on the way)
        w._view()

        def step(world, n):
            if n == 2:
                world.mons.pop((0, 9))                       # it moves away for a moment
            if n == 3:
                world.mons[(0, 8)] = "B"                     # and comes back: seen during this hold, no stop
            if n == 5:
                world.mons[(2, 9)] = "S"                     # a monster not seen before arrives -> stop
        w.on_step = step
        self.assertEqual(w.run(), "lllll")

    def test_never_attacks(self):
        w = World(self.LINE, (1, 1))
        w.mons[(1, 5)] = "H"                                 # blocking the way
        w._view()
        self.assertEqual(w.run(), "lll")                     # stops right in front of it: one more step would attack
        self.assertEqual(w.pos, (1, 4))

    def test_monster_hits_do_not_stop_but_trap_damage_does(self):
        w = World(self.LINE, (1, 1))
        w.mons[(0, 3)] = "B"
        w._view()

        def step(world, n):
            if n in (2, 3):
                world.hp -= 1                                # a bat bit: being hit does not stop it
                world.msgs = (hit_msg(),)
            if n == 6:
                world.hp -= 2                                # hit points lost without a monster attacking (a trap): stops as before
        w.on_step = step
        self.assertEqual(w.run(), "llllll")

    def test_hallucination_compares_totals(self):
        w = World(self.LINE, (1, 1))
        w.stats = SimpleNamespace(tags={"halu": None})
        w.mons[(0, 9)] = "B"
        w._view()
        letters = iter("QZKAX")

        def step(world, n):
            world.mons[(0, 9)] = next(letters)               # letters change every step while hallucinating: not newcomers
            if n == 4:
                world.mons[(2, 9)] = "E"                     # one more -> stop
        w.on_step = step
        self.assertEqual(w.run(), "llll")


class PacingTest(unittest.TestCase):
    """A real game: with a monster in view each step's animation is not compressed and the next step waits for it; plain
    walking steps as before."""

    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_hold_r8_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "modern"}))
        s.prefs["hints"] = False
        s.press("n")
        return s

    def test_cap_only_without_monsters(self):
        from frontend import anim as A
        from frontend.animevents import Event
        s = self.session(3)
        real = A.build
        seen = []

        def spy(events, **kw):
            seen.append(kw.get("cap_s"))
            return real(events, **kw)
        A.build = spy
        try:
            hero = s.hero_pos()
            s.hold.press("right", "d", 10.0)
            s.hold.poll(10.0 + HOLD_DELAY + 0.01, True)
            self.assertTrue(s.hold.walking())
            old = s.view
            # No monsters: squeezed into one step's interval as before
            s._animate(old, s.result)
            self.assertAlmostEqual(seen[-1], 0.95 * s.hold.period())
            self.assertFalse(s.hold.pending.get("wait_anim"))
            # A monster in view (only in the screen copy the frontend sees): not compressed
            rows = list(old.screen)
            y, x = hero
            rows[y] = rows[y][:x + 3] + "H" + rows[y][x + 4:]
            fake = SimpleNamespace(**{k: getattr(old, k) for k in dir(old) if not k.startswith("_")})
            fake.screen = tuple(rows)
            fake.visible = None
            s.view = fake
            s._animate(old, s.result)
            self.assertIsNone(seen[-1])
            self.assertFalse(s.hold.pending.get("wait_anim"))        # no animation at all in this step: no waiting
            # The timeline is longer than one step's interval (a monster attacked): wait for it to finish
            A.build = lambda events, **kw: ([A.Clip("act", ("m", (y, x + 3)), "H", (y, x + 3), 0.0, 0.4)], [])
            s._animate(old, s.result)
            self.assertTrue(s.hold.pending["wait_anim"])
            n0 = len(s.game.recording.chunks)
            s.view = old
            s.tick(10.0 + HOLD_DELAY + 0.1)
            s.tick(10.0 + HOLD_DELAY + 0.3)                           # still playing (0.4 s): the next step is not sent
            self.assertEqual(len(s.game.recording.chunks), n0)
            self.assertTrue(s.hold.pending["wait_anim"])
            A.build = real
            s.tick(10.0 + HOLD_DELAY + 0.45)                          # finished: walking goes on
            self.assertEqual(len(s.game.recording.chunks), n0 + 1)
        finally:
            A.build = real
        del Event


if __name__ == "__main__":
    unittest.main()
