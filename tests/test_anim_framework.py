"""The animation framework (frontend/animdata.py, animevents.py, anim.py).

What these tests guard:
- Animations only affect the picture: playing the same keys with animations "normal", "fast" and "off" (with ticks and
  redraws in between) gives exactly the same recording (chunks) and state hash.
- A key pressed while an animation plays fast-forwards it to the end at once and takes effect as usual (no swallowed
  keys, no waiting for the animation).
- Events are worked out only from visible changes: the two screens + messages + keys sent (fake-screen tests: one step,
  pairing monster moves, hitting / defeating, a monster hitting the hero, throwing, no pairing while hallucinating,
  standout cells not counted, multi-turn commands not replaying moves, no animation across levels).
- The frame-sequence format holds the intended timings (dragon fire 820 ms, a xeroc transforming 1200 ms, a mace hitting
  at frame 4 after 470 ms); rare big scenes are not compressed by the 0.6 s limit, ordinary actions beyond it are
  compressed as a whole.
- "Has it moved since it was seen" is recorded from the screen only.
"""

import os
import random
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core.msgrec import MsgRecord, Part, R  # noqa: E402
from frontend import animdata as AD  # noqa: E402
from frontend.anim import Animator, build  # noqa: E402
from frontend.animevents import UnitTracker, classify, derive  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def view(rows, hp=12, max_hp=12, level=1, visible=None, standout=(), inventory=()):
    screen = [" " * 80] + [r.ljust(80) for r in rows] + [" " * 80] * (23 - len(rows))
    if visible is None:
        visible = frozenset((y, x) for y in range(1, 23) for x in range(80))
    return SimpleNamespace(screen=tuple(screen), visible=visible, standout=tuple(standout),
                           status=SimpleNamespace(level=level, hp=hp, max_hp=max_hp),
                           inventory=tuple(inventory), settings={"terse": False})


def mon(name):
    return R("mon", name=R("w", c="monster", s=name))


def msgs(*recs):
    return tuple(MsgRecord(parts=(Part(r, "x"),)) for r in recs)


ROOM = ["|..........|"] * 6


def room(**put):
    rows = [list(r) for r in ROOM]
    for k, (y, x) in put.items():
        rows[y - 1][x] = "@" if k == "at" else k[0]
    return ["".join(r) for r in rows]


class FormatTest(unittest.TestCase):
    """The intended timings fit into a Seq."""

    def round3(self):
        mace = AD.Seq(AD.frames((90,), (120,), (60,), (110, 3), (90,)), hits=(3,), mirror=True)
        fire = AD.Seq(AD.frames((170,), (220,), (90,), (90,), (90,), (160,)), hits=(3, 4), launch=3, long=True)
        reveal = AD.Seq(AD.frames((120, 0, "was"), (120, 0, "was"), (140,), (160,), (200,), (160,), (300,)),
                        hits=(5,), long=True)
        claws = AD.Seq(AD.frames((90,), (80,), (90,), (80,), (110,), (110,)), hits=(1, 3, 5))
        return mace, fire, reveal, claws

    def test_totals_and_hits(self):
        mace, fire, reveal, claws = self.round3()
        self.assertEqual((mace.total_ms, fire.total_ms, reveal.total_ms, claws.total_ms), (470, 820, 1200, 560))
        self.assertEqual(mace.hit_ms(), (270,))                 # hits as frame 4 starts
        self.assertEqual(fire.launch_ms(), 480)
        self.assertEqual(claws.hit_ms(), (90, 260, 450))        # three hits a turn
        self.assertIs(mace.frame_at(275), mace.frames[3])
        self.assertIsNone(mace.frame_at(470))
        self.assertEqual(AD.sheet_ref("a1_attack_mace:3"), ("a1_attack_mace", 3))
        self.assertIsNone(AD.sheet_ref("tile:hero"))

    def test_long_not_compressed_but_normal_is(self):
        mace, fire, reveal, claws = self.round3()
        saved = dict(AD.SEQS)
        try:
            AD.SEQS[("D", "fire", None)] = fire
            AD.SEQS[("X", "reveal", None)] = reveal
            AD.SEQS[("hero", "attack", "mace")] = mace
            ev = [SimpleNamespace(kind="bolt", data={}, **{})]
            from frontend.animevents import Event
            breath = Event("bolt", {"src": (3, 9), "path": [(3, 8), (3, 7), (3, 6)], "name": "flame", "by": "D",
                                    "hit": True, "shake": 1})
            clips, _d = build([breath])
            act = next(c for c in clips if c.kind == "act")
            self.assertAlmostEqual(act.dur, 0.82)               # 820 ms of fire: not compressed
            xe = Event("reveal", {"cell": (3, 5), "letter": "X", "was": "!"})
            clips, _d = build([xe])
            self.assertAlmostEqual(clips[0].dur, 1.2)
            # Ordinary actions: five mace blows take 2.35 s and are squeezed under 0.6 s
            hits = [Event("attack", {"by": "hero", "at": (3, 3), "target": (3, 4), "victim": "O", "hit": True,
                                     "weapon": "mace"}) for _ in range(5)]
            clips, _d = build(hits)
            self.assertLessEqual(max(c.end for c in clips), 0.6 + 1e-9)
            # "fast" is half
            clips, _d = build(hits[:1], scale=0.5)
            self.assertAlmostEqual(next(c for c in clips if c.kind == "act").dur, 0.235)
            del ev
        finally:
            AD.SEQS.clear()
            AD.SEQS.update(saved)

    def test_lookup_fallbacks(self):
        self.assertIs(AD.seq("hero", "attack", "mace"), AD.SEQS[("hero", "attack", "mace")])
        self.assertIs(AD.seq("hero", "attack", "no such"), AD.SEQS[("hero", "attack", None)])
        self.assertIs(AD.seq("Q", "attack"), AD.SEQS[("Q", "attack", None)])
        self.assertIsNone(AD.seq("D", "pose_switch"))           # not registered: not played
        self.assertIsNone(AD.seq("bolt", "flame"))              # bolts are not drawn yet
        for w in AD.WEAPON_KINDS:                               # every weapon kind is registered
            self.assertIn(("hero", "attack", w), AD.SEQS)
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            self.assertIn((c, "attack", None), AD.SEQS)


class DeriveTest(unittest.TestCase):
    def test_hero_step_and_monster_follow(self):
        old = view(room(at=(3, 3), O=(3, 7)))
        new = view(room(at=(3, 4), O=(3, 6)))
        ev = derive(old, new, (), "l")
        kinds = [e.kind for e in ev]
        self.assertEqual(kinds, ["hero_move", "mon_move"])
        self.assertEqual((ev[0]["src"], ev[0]["dst"]), ((3, 3), (3, 4)))
        self.assertEqual((ev[1]["src"], ev[1]["dst"], ev[1]["letter"]), ((3, 7), (3, 6), "O"))
        self.assertTrue(ev[1]["with_hero"])                     # just a step: the monster and the hero move together
        clips, _ = build(ev)
        self.assertEqual([c.start for c in clips], [0.0, 0.0])

    def test_attack_then_defeat(self):
        old = view(room(at=(3, 3), E=(3, 4)))
        new = view(room(at=(3, 3)))
        ev = derive(old, new, msgs(R("defeated", mon=mon("emu"), cont=False, terse=False)), "l")
        self.assertEqual([e.kind for e in ev], ["attack", "death"])
        self.assertEqual((ev[0]["target"], ev[0]["hit"]), ((3, 4), True))
        clips, deaths = build(ev)
        hurt = next(c for c in clips if c.kind == "hurt")
        self.assertEqual(deaths, [((3, 4), "E", hurt.end)])     # the dissolve follows the white flash

    def test_miss_no_flash_and_monster_hits_hero(self):
        old = view(room(at=(3, 3), O=(3, 4)), hp=12)
        new = view(room(at=(3, 3), O=(3, 4)), hp=4)
        ev = derive(old, new, msgs(R("miss", er=None, ee=mon("orc"), i=1, terse=False),
                                   R("hit", er=mon("orc"), ee=None, i=5, terse=False)), "l")
        self.assertEqual([(e.kind, e["by"], e["hit"]) for e in ev], [("attack", "hero", False),
                                                                     ("attack", "O", True)])
        self.assertEqual(ev[1]["shake"], 2)                     # lost two thirds of the hit points: the strongest tier
        clips, _ = build(ev)
        hurts = [c for c in clips if c.kind == "hurt"]
        self.assertEqual([c.unit for c in hurts], ["@"])        # a miss does not flash
        act = [c for c in clips if c.kind == "act"]
        self.assertLessEqual(act[0].end, act[1].start + 1e-9)   # the hero first, then the monster
        self.assertTrue(any(c.kind == "shake" for c in clips))

    def test_throw_flies_to_monster(self):
        dart = SimpleNamespace(letter="e", type_char=")", in_use="", name="5 darts",
                               name_record=R("item", kind=R("w", c="weapon", s="dart")), appearance="")
        old = view(room(at=(3, 2), O=(3, 8)), inventory=(dart,))
        new = view(room(at=(3, 2), O=(3, 8)), inventory=(dart,))
        ev = derive(old, new, msgs(R("thunk", weapon="dart", mon=mon("orc"))), "tle")
        m = next(e for e in ev if e.kind == "missile")
        self.assertEqual(m["path"], [(3, 3), (3, 4), (3, 5), (3, 6), (3, 7), (3, 8)])
        self.assertTrue(m["hit"])
        self.assertEqual(classify("tle"), {"kind": "throw", "dir": (0, 1), "item": "e", "multi": False,
                                           "act": None})

    def test_hallucination_standout_multi_level(self):
        old = view(room(at=(3, 3), O=(3, 7)))
        self.assertEqual([e.kind for e in derive(old, view(room(at=(3, 3), K=(3, 6))), (), "i")], [])
        so = view(room(at=(3, 3), O=(3, 7)), standout=((3, 7),))
        so2 = view(room(at=(3, 3), O=(3, 6)), standout=((3, 6),))
        self.assertEqual(derive(so, so2, (), "i"), [])           # detected (standout) monsters are not animated
        # Multi-turn commands: no slides and no monster moves; when the hero moved only the camera pans
        self.assertEqual([e.kind for e in derive(old, view(room(at=(3, 4), O=(3, 6))), (), "5s")], ["pan"])
        self.assertEqual(derive(old, view(room(at=(3, 4), O=(3, 6)), level=2), (), "l"), [])
        far = view(room(at=(3, 9)))
        self.assertEqual([e.kind for e in derive(view(room(at=(3, 2))), far, (), "L")], ["pan"])

    def test_hit_then_move_is_one_monster(self):
        """A monster first hit by an arrow (in its old cell), then taking a step: drawn as one monster (flashing in the
        old cell first, then sliding over), never two."""
        from frontend.animevents import Event
        ev = [Event("missile", {"src": (3, 2), "path": [(3, 3), (3, 4), (3, 5)], "item": None, "type": ")",
                                "kind": "arrow", "hit": True, "target": (3, 5), "victim": "I", "shown": [],
                                "action": "throw", "weapon": "arrow"}),
              Event("mon_move", {"src": (3, 5), "dst": (3, 4), "letter": "I", "fly": False, "with_hero": False})]
        clips, _ = build(ev)
        a = Animator()
        a.play(clips)
        a.tick(5.0)
        hurt = next(c for c in clips if c.kind == "hurt")
        a.tick(5.0 + hurt.start + 0.01)
        ps = [p for p in a.poses() if p.letter == "I"]
        self.assertEqual(len(ps), 1)
        self.assertEqual(ps[0].cell, (3, 4))
        self.assertGreater(ps[0].flash, 0)
        self.assertGreater(ps[0].ox, 10)                         # still in the old cell (one to the right)

    def test_invisible_cells_not_animated(self):
        vis_old = frozenset({(3, 3), (3, 4)})
        old = view(room(at=(3, 3), O=(3, 7)), visible=vis_old)
        new = view(room(at=(3, 3), O=(3, 6)), visible=vis_old)
        self.assertEqual(derive(old, new, (), "i"), [])

    def test_tracker(self):
        tr = UnitTracker()
        a = view(room(at=(3, 3), D=(3, 8)))
        b = view(room(at=(3, 4), D=(3, 8)))
        c = view(room(at=(3, 4), D=(3, 7)))
        tr.update(None, a)
        self.assertIs(tr.moved((3, 8)), False)
        tr.update(a, b)
        self.assertIs(tr.moved((3, 8)), False)
        tr.update(b, c)
        self.assertIs(tr.moved((3, 7)), True)
        tr.update(b, c)                                          # the same step settled again (resent): the same result
        self.assertIs(tr.moved((3, 7)), True)
        self.assertIsNone(tr.moved((3, 8)))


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


class SessionTest(Base):
    def play(self, seed, anim, render=False):
        import pygame
        from frontend.render import H, Renderer, W
        s = self.session(seed, anim)
        r = canvas = None
        if render:
            pygame.init()
            r, canvas = Renderer(), pygame.Surface((W, H))
        rng = random.Random(seed)
        now = 1.0
        n_clips = 0
        for _ in range(160):
            t = rng.choice("wasdqezcx")
            s.key_down(t, now)
            s.key_up(t, now + 0.01)
            n_clips += len(s.anim.clips)
            for _k in range(rng.randrange(0, 4)):              # sometimes played to the end, sometimes the next key comes halfway
                now += 0.03
                if s.busy():
                    s.tick(now)
                if render:
                    r.draw(canvas, s)
            now += 0.05
            if s.more_active:
                s.trigger("space")
            if s.game.over:
                break
        return list(s.game.recording.chunks), s.game.state_digest(), n_clips

    def test_same_recording_any_anim_speed(self):
        for seed in (5, 11):
            a = self.play(seed, "normal", render=True)
            b = self.play(seed, "off")
            c = self.play(seed, "fast")
            self.assertGreater(a[2], 0)                          # with "normal" there really are animations
            self.assertEqual(b[2], 0)                            # "off": none at all
            self.assertEqual(a[:2], b[:2], seed)
            self.assertEqual(a[:2], c[:2], seed)

    def test_key_fast_forwards(self):
        s = self.session(5)
        rng = random.Random(3)
        for _ in range(200):
            n0 = len(s.game.recording.chunks)
            t = rng.choice("wasdqezc")
            s.key_down(t, 1.0)
            s.key_up(t, 1.01)
            if s.anim.clips:
                s.tick(1.02)                                     # just started playing
                self.assertTrue(s.anim.running())
                n1 = len(s.game.recording.chunks)
                s.key_down("x", 1.03)                            # a key: the animation ends at once and the key takes effect
                self.assertEqual(s.anim.clips, [])
                self.assertEqual(s.anim.cam_drift(), (0.0, 0.0))
                self.assertGreaterEqual(len(s.game.recording.chunks), n1)
                self.assertGreater(n1, n0)
                return
            if s.more_active:
                s.trigger("space")
        self.fail("no animation happened")

    def test_camera_follows_drawn_hero(self):
        """In corridors / dark rooms the camera follows where the hero is drawn; in a lit room the camera frames the
        whole room and does not move while the hero slides."""
        import random
        seen_room = False
        for seed in (3, 5, 7, 11):
            s = self.session(seed)
            rng = random.Random(seed)
            for _ in range(500):
                if s.game.over:
                    break
                while s.more_active:
                    s.trigger("space")
                s.anim.skip()
                s.cam.snap()
                s.camera()
                lit0, hero0 = s.lit_rect(), s.hero_pos()
                t = rng.choice("wasd")
                s.key_down(t, 2.0)
                s.key_up(t, 2.01)
                mv = [c for c in s.anim.clips if c.kind == "move" and c.unit == "@"]
                if not mv:
                    continue
                if lit0 is not None and s.lit_rect() == lit0:
                    s.tick(2.0)
                    p0 = s.camera().pos
                    s.tick(2.04)
                    self.assertEqual(s.camera().pos, p0)             # walking inside the room: the camera stays
                    seen_room = True
                    continue
                if lit0 is not None or s.lit_rect() is not None:
                    continue                                         # the step entering / leaving a lit room has its own transition
                s.tick(2.0)
                cam = s.camera()
                start = cam.pos
                self.assertEqual(start, tuple(int(round(v)) for v in cam.centered(hero0)))
                s.tick(2.04)                                         # halfway through the slide: the camera is halfway too
                mid = s.camera().pos
                s.tick(2.2)
                end = s.camera().pos
                self.assertEqual(end, s.cam.centered(s.hero_pos()))
                self.assertTrue(min(start[0], end[0]) <= mid[0] <= max(start[0], end[0]))
                self.assertTrue(min(start[1], end[1]) <= mid[1] <= max(start[1], end[1]))
                self.assertNotEqual(mid, start)
                self.assertTrue(seen_room)
                return
        self.fail("hero never walked outside a lit room")

    def test_animator_skip_keeps_held_deaths(self):
        a = Animator()
        a.play([], [((3, 3), "E", 0.0)], hold=True)
        a.skip()
        self.assertEqual(len(a.fx), 1)
        self.assertFalse(a.active())


if __name__ == "__main__":
    unittest.main()
