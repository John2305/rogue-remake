"""Hero body actions, hurt and death, overlay effects, the medusa's gaze, and the marks of searching.

What these tests guard:
- Registration: the medusa's idle / miss / light / gaze, the bat's new anchor, and the 22 strips each of heroes a1 /
  c3 can all be looked up; without a hurt strip for what is in hand, the empty-handed one is used.
- Triggers use only what the player can see: command key + one item fewer in the pack (quaff / read / eat), command
  key + message (rings, armor), messages (level up, dazed, gaze), the game ending with "killed" (death). Nothing is
  played when nothing was used up (Esc pressed, the wrong thing chosen).
- During a body action the hero's image becomes the strip (the empty-handed body = weapon put away), and the usual
  pose comes back afterwards.
- Hurt: the white flash only in frame 0, frame 1 is the "recovering" pose; when the hero dies only the flash is kept,
  followed by the fall.
- Death: stops on the last frame; the first key during the fall only fast-forwards, it does not go straight to the
  tombstone.
- All of this is picture only: playing the same keys with animations "normal" and "off" gives the same recording and
  state hash.
"""

import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core.msgrec import MsgRecord, Part, R  # noqa: E402
from frontend import animdata as AD  # noqa: E402
from frontend.anim import DEATH_HOLD_MS, Animator, build  # noqa: E402
from frontend.animevents import appeared, classify, derive, search_found, used_up  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def line(letter, type_char, n=1, in_use=""):
    return SimpleNamespace(letter=letter, type_char=type_char, in_use=in_use, name="x", appearance="",
                           name_record=R("item", t=type_char, n=n, drop=False))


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


def kinds(events):
    return [(e.kind, e.get("action") or e.get("name") or e.get("what")) for e in events]


class RegistryTest(unittest.TestCase):
    def test_round8_registered(self):
        self.assertTrue(AD.STAND[("M", None)].loop)
        self.assertEqual(AD.seq("M", "attack", "miss").frames[0].img, "M_attack_miss:0")
        self.assertEqual(AD.seq("M", "attack", "light").hits, (1, 3))
        self.assertEqual(AD.seq("M", "attack").frames[0].img, "M_attack_light:0")
        self.assertEqual(AD.seq("M", "gaze").total_ms, 600)
        self.assertEqual(AD.STATES["M_gaze"], ("", "", "gaze", "gaze2", "gaze3"))
        self.assertEqual(AD.TARGET_FX["gaze2"], ("dazed", 1))
        self.assertEqual(AD.SHEETS["B_idle"], (42, 40, 21, 40))          # bat: the cell is 1 pixel higher, anchor y + 1
        self.assertEqual(AD.SHEETS["D_fire"], (177, 95, 66, 95))
        for look in ("a1", "c3"):
            for act in ("quaff", "read", "eat", "ringon", "ringoff", "armoron", "armoroff", "death",
                        "levelup", "rest", "dazed"):
                sq = AD.seq(look, act)
                self.assertIsNotNone(sq, (look, act))
                self.assertTrue(all(AD.sheet_ref(f.img) for f in sq.frames), (look, act))
            self.assertTrue(AD.seq(look, "death").long)
            for w in (None,) + AD.WEAPON_KINDS + ("arrow",):
                sq = AD.seq(look, "hurt", w)
                self.assertEqual([f.ms for f in sq.frames], [70, 110], (look, w))
            # No image of its own for what is in hand: the empty-handed strip, never another weapon
            self.assertIs(AD.seq(look, "hurt", "crossbow"), AD.seq(look, "hurt", None))
        self.assertIs(AD.seq("hero", "hurt"), AD.HURT)                    # the placeholder unit has none of these strips
        self.assertIsNone(AD.seq("hero", "quaff"))

    def test_strip_files_match_registration(self):
        import pygame
        from frontend.world32 import ANIM_DIR
        from frontend.anim32 import hero_actions
        pygame.init()
        for name, (w, h, _ax, _ay) in hero_actions.SHEETS32.items():
            img = pygame.image.load(os.path.join(ANIM_DIR, name + ".png"))
            self.assertEqual(img.get_height(), h, name)
            self.assertEqual(img.get_width(), w * len(hero_actions.SEQS32[name].frames), name)


class DeriveTest(unittest.TestCase):
    def test_classify(self):
        for k, act in (("qf", "quaff"), ("rj", "read"), ("ea", "eat"), ("Ph", "ringon"), ("Rh", "ringoff"),
                       ("Wb", "armoron"), ("T", "armoroff"), (".", "rest"), ("s", "search"), ("10s", "search")):
            self.assertEqual(classify(k)["act"], act, k)
            self.assertEqual(classify(k)["kind"], "other")
        self.assertIsNone(classify("h")["act"])
        self.assertIsNone(classify("tle")["act"])

    def test_quaff_read_eat_need_the_item_gone(self):
        v0 = view(room(at=(3, 3)), inventory=(line("f", "!", 2), line("j", "?"), line("a", ":")))
        self.assertEqual(kinds(derive(v0, view(room(at=(3, 3)), inventory=(line("f", "!", 1), line("j", "?"),
                                                                           line("a", ":"))), (), "qf")),
                         [("hero_act", "quaff")])
        self.assertEqual(kinds(derive(v0, view(room(at=(3, 3)), inventory=(line("f", "!", 2), line("a", ":"))),
                                      (), "rj")), [("hero_act", "read")])
        self.assertEqual(kinds(derive(v0, view(room(at=(3, 3)), inventory=(line("f", "!", 2), line("j", "?"))),
                                      (), "ea")), [("hero_act", "eat")])
        # Not used up (Esc pressed, not a potion chosen): the pack did not change -> nothing played
        self.assertEqual(derive(v0, v0, (), "q\x1b"), [])
        self.assertEqual(derive(v0, v0, msgs(R("quaff.bad")), "qj"), [])
        # Something of another type went down (a scroll while quaffing): does not count
        self.assertEqual(derive(v0, view(room(at=(3, 3)), inventory=(line("f", "!", 2), line("a", ":"))), (), "qf"),
                         [])
        self.assertTrue(used_up(v0, view([], inventory=(line("j", "?"), line("a", ":"))), "!"))
        self.assertFalse(used_up(v0, v0, "!"))

    def test_read_teleport_is_not_played(self):
        v0 = view(room(at=(3, 3)), inventory=(line("j", "?"),))
        ev = derive(v0, view(room(at=(5, 8))), (), "rj")
        self.assertEqual([e.kind for e in ev], ["pan"])

    def test_ring_and_armor_need_the_message(self):
        v = view(room(at=(3, 3)))
        for keys, mid, act in (("Ph", "ring.on", "ringon"), ("Rh", "ring.off", "ringoff"),
                               ("Wb", "wear.now", "armoron"), ("T", "takeoff.done", "armoroff")):
            self.assertEqual(kinds(derive(v, v, msgs(R(mid)), keys)), [("hero_act", act)], keys)
            self.assertEqual(derive(v, v, (), keys), [], keys)
        self.assertEqual(derive(v, v, msgs(R("ring.on")), "i"), [])        # wrong command key: nothing played

    def test_fx_rest_levelup_dazed(self):
        v = view(room(at=(3, 3)))
        self.assertEqual(kinds(derive(v, v, (), ".")), [("hero_fx", "rest")])
        self.assertEqual(derive(v, v, (), "5."), [])                        # with a count prefix: not played
        v0 = view(room(at=(3, 3), K=(3, 4)))
        ev = derive(v0, view(room(at=(3, 3))), msgs(R("defeated", mon=mon("kestrel")), R("level.welcome", n=2)),
                    "l")
        self.assertEqual(kinds(ev)[-1], ("hero_fx", "levelup"))
        self.assertEqual([e.kind for e in ev][:2], ["attack", "death"])
        vq = view(room(at=(3, 3)), inventory=(line("f", "!"),))
        ev = derive(vq, view(room(at=(3, 3))), msgs(R("pot.confuse")), "qf")
        self.assertEqual(kinds(ev), [("hero_act", "quaff"), ("hero_fx", "dazed")])

    def test_gaze(self):
        v0 = view(room(at=(3, 3)))
        v1 = view(room(at=(3, 4), M=(3, 8)))
        ev = derive(v0, v1, msgs(R("gaze", mon=mon("medusa"))), "l")
        self.assertEqual([e.kind for e in ev], ["hero_move", "gaze"])
        self.assertEqual((ev[1]["at"], ev[1]["target"]), ((3, 8), (3, 4)))
        # She cannot be found on screen: played only on the hero
        ev = derive(v0, view(room(at=(3, 4))), msgs(R("gaze", mon=mon("medusa"))), "l")
        self.assertIsNone(ev[1]["at"])
        clips, _ = build(ev, hero_unit="a1")
        self.assertEqual([(c.kind, c.data.get("name")) for c in clips if c.kind == "fx"], [("fx", "dazed")])

    def test_death_comes_last(self):
        v0 = view(room(at=(3, 3), H=(3, 4)), hp=3)
        v1 = view(room(at=(3, 3), H=(3, 4)), hp=0)
        ev = derive(v0, v1, msgs(R("hit", er=mon("hobgoblin"), ee=None)), "s", died=True)
        self.assertEqual([e.kind for e in ev], ["attack", "hero_death", "mark"])
        self.assertEqual([e.kind for e in derive(v0, v1, msgs(R("hit", er=mon("hobgoblin"), ee=None)), "s")],
                         ["attack", "mark"])


class MarkEventTest(unittest.TestCase):
    def test_search_mark_every_search(self):
        v = view(room(at=(3, 3)))
        self.assertEqual(kinds(derive(v, v, (), "s")), [("mark", "search")])
        self.assertEqual(kinds(derive(v, v, (), "10s")), [("mark", "search")])
        self.assertEqual(derive(v, v, (), "."), derive(v, v, (), ".")[:1])   # resting shows no question mark
        self.assertNotIn(("mark", "search"), kinds(derive(v, v, (), ".")))

    def test_found_only_for_hidden_things(self):
        rows = ["|.....|", "|..@..|", "-------"]
        f1 = ["|.....|", "|..@..|", "--+----"]                # secret door: wall -> door
        f2 = ["|.....|", "|.^@..|", "-------"]                # trap: floor -> trap
        hero = (2, 3)
        self.assertEqual(search_found(view(rows).screen, view(f1).screen, hero), [(3, 2)])
        self.assertEqual(search_found(view(rows).screen, view(f2).screen, hero), [(2, 2)])
        self.assertEqual(kinds(derive(view(rows), view(f1), (), "s")), [("mark", "search"), ("mark", "found")])
        self.assertEqual(search_found(view(["  @  "]).screen, view([" #@  "]).screen, (1, 2)), [(1, 1)])
        # A monster moving away uncovers a door underneath: not found by searching
        k0 = ["|.....|", "|..@..|", "--K----"]
        self.assertEqual(search_found(view(k0).screen, view(f1).screen, hero), [])
        # Not searching (another command): no mark
        self.assertEqual(derive(view(rows), view(f1), (), "i"), [])

    def test_alert_only_when_standing_still(self):
        v0 = view(room(at=(3, 3)))
        v1 = view(room(at=(3, 3), H=(3, 9)))
        for keys in ("s", "."):
            ev = [e for e in derive(v0, v1, (), keys) if e.get("what") == "alert"]
            self.assertEqual([(e["cell"], e["letter"]) for e in ev], [((3, 9), "H")], keys)
        # Seen after the hero took a step: no mark (would reveal whether it walked over awake or was there all along)
        ev = derive(v0, view(room(at=(3, 4), H=(3, 9))), (), "l")
        self.assertEqual([e.kind for e in ev], ["hero_move"])
        # A monster already visible took a step: not a newcomer
        v2 = view(room(at=(3, 3), H=(3, 8)))
        self.assertEqual([e for e in derive(v1, v2, (), "s") if e.get("what") == "alert"], [])
        # Letters changing while hallucinating: not newcomers either
        self.assertEqual(appeared({(3, 9): "H"}, {(3, 8): "Q"}), [])
        self.assertEqual(appeared({(3, 9): "H"}, {(3, 8): "Q", (5, 1): "B"}), [(5, 1)])
        # Detected ones (standout) and ones in cells not visible: do not count
        v3 = view(room(at=(3, 3), H=(3, 9)), standout=((3, 9),))
        self.assertEqual([e for e in derive(v0, v3, (), "s") if e.get("what") == "alert"], [])


class BuildTest(unittest.TestCase):
    def test_body_action_swaps_the_hero_image_then_back(self):
        v0 = view(room(at=(3, 3)), inventory=(line("f", "!"),))
        ev = derive(v0, view(room(at=(3, 3))), (), "qf")
        clips, _ = build(ev, hero_unit="a1", hero_weapon="mace")
        self.assertEqual([(c.kind, c.unit, c.data.get("action")) for c in clips], [("act", "@", "quaff")])
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        a.tick(1.2)
        p = a.poses()[0]
        self.assertEqual(AD.sheet_ref(p.frame.img)[0], "hero_quaff")      # the empty-handed body: the weapon is put away for this part
        a.tick(1.0 + clips[0].end + 0.01)
        self.assertEqual(a.poses(), [])                                    # finished: back to the usual pose holding the weapon
        # Placeholder units (no 32-pixel images): nothing played
        self.assertEqual(build(ev, hero_unit="hero")[0], [])

    def test_hurt_uses_the_strip_and_flashes_only_first_frame(self):
        v0 = view(room(at=(3, 3), H=(3, 4)), hp=10)
        v1 = view(room(at=(3, 3), H=(3, 4)), hp=8)
        ev = derive(v0, v1, msgs(R("hit", er=mon("hobgoblin"), ee=None)), "i")
        clips, _ = build(ev, hero_unit="a1", hero_weapon="long sword")
        h = next(c for c in clips if c.kind == "hurt")
        self.assertEqual(h.seq.frames[0].img, "hero_hurt_sword:0")
        self.assertAlmostEqual(h.dur, 0.18)
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        a.tick(1.0 + h.start + 0.02)
        p = next(p for p in a.poses() if p.letter == "@")
        self.assertEqual((p.flash, p.frame.img), (1.0, "hero_hurt_sword:0"))
        self.assertNotEqual(p.ox, 0)                                       # during the flash: knocked back with a slight shake as usual
        a.tick(1.0 + h.start + 0.10)
        p = next(p for p in a.poses() if p.letter == "@")
        self.assertEqual((p.flash, p.frame.img, p.ox), (0.0, "hero_hurt_sword:1", 0.0))   # recovering: no flash
        # A monster being hit, a placeholder hero: still the same flash as before
        clips2, _ = build(ev, hero_unit="hero")
        self.assertIs(next(c for c in clips2 if c.kind == "hurt").seq, AD.HURT)

    def test_death_holds_last_frame(self):
        v0 = view(room(at=(3, 3), H=(3, 4)), hp=3)
        v1 = view(room(at=(3, 3), H=(3, 4)), hp=0)
        ev = derive(v0, v1, msgs(R("hit", er=mon("hobgoblin"), ee=None)), "i", died=True)
        clips, _ = build(ev, hero_unit="c3")
        d = clips[-1]
        self.assertEqual((d.kind, d.data["action"], d.data["hold"]), ("act", "death", True))
        self.assertAlmostEqual(d.dur, (900 + DEATH_HOLD_MS) / 1000.0)
        h = next(c for c in clips if c.kind == "hurt")
        self.assertEqual(len(h.seq.frames), 1)                             # died: the last hit keeps only the flash
        self.assertGreaterEqual(d.start, h.end - 1e-9)
        a = Animator()
        a.play(clips)
        self.assertFalse(a.dying())                                        # timing not started yet (never ticked): does not count
        a.tick(10.0)
        self.assertTrue(a.dying())
        a.tick(10.0 + d.start + 0.95)
        p = next(p for p in a.poses() if p.letter == "@")
        self.assertEqual(p.frame.img, "c3_death:4")                        # the strip has finished but the clip continues: the last frame
        a.tick(10.0 + d.end + 0.01)
        self.assertFalse(a.running())
        self.assertEqual([p.frame.img for p in a.poses()], ["c3_death:4"])  # the timeline is over: stays on the last frame
        a.play([])
        self.assertEqual(a.poses(), [])
        # Fast-forward (a key): also stops on the last frame
        a.play(clips)
        a.tick(20.0)
        a.skip()
        self.assertEqual([p.frame.img for p in a.poses()], ["c3_death:4"])
        a.clear()
        self.assertEqual(a.poses(), [])

    def test_fx_overlays_do_not_block(self):
        v = view(room(at=(3, 3)))
        clips, _ = build(derive(v, v, (), "."), hero_unit="a1")
        self.assertEqual([(c.kind, c.data["name"]) for c in clips], [("fx", "rest")])
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        a.tick(1.0 + 0.15)
        p = a.poses()[0]
        self.assertEqual((p.letter, p.frame, p.fx), ("@", None, ("rest", 1)))   # the hero's own image does not change
        # The medusa's gaze: each frame of her strip gives the effect on the hero
        ev = derive(view(room(at=(3, 3))), view(room(at=(3, 4), M=(3, 8))), msgs(R("gaze", mon=mon("medusa"))), "l")
        clips, _ = build(ev, hero_unit="a1")
        gz = next(c for c in clips if c.data.get("action") == "gaze")
        a.play(clips)
        a.tick(5.0)
        a.tick(5.0 + gz.start + gz.dur * 0.55)
        ps = {p.letter: p for p in a.poses()}
        self.assertEqual(AD.sheet_ref(ps["M"].frame.img)[0], "M_gaze")
        self.assertEqual(ps["@"].fx[0], "dazed")
        self.assertEqual(ps["@"].flash, 0.0)                               # no damage, no flash


class SessionTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_actions_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, anim="normal"):
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 5,
                    bindings=Bindings({"preset": "original"}))
        s.prefs["hints"] = False
        s.prefs["anim"] = anim
        s.press("\r")
        s.start(DEBUG_ONLY_new_game_at_depth(3, 2, kit=True))
        return s

    def play(self, s):
        pot = next(l.letter for l in s.view.inventory if l.type_char == "!")
        acts = []
        for keys in ("q" + pot, "ea", ".", "s", "q\x1b"):
            for k in keys:
                s.press(k)
            acts.append([c.data.get("action") or c.data.get("name") for c in s.anim.clips
                         if c.kind in ("act", "fx") and c.unit == "@"])
            s.tick(100.0 + len(acts))
        return acts

    def test_real_game_triggers_and_recording_unchanged(self):
        s1, s2 = self.session("normal"), self.session("off")
        acts = self.play(s1)
        self.assertEqual(acts[0][:1], ["quaff"])
        self.assertEqual(acts[1][:1], ["eat"])
        self.assertEqual(acts[2], ["rest"])
        self.assertEqual(acts[3], [])
        self.assertEqual(acts[4], [])                                      # Esc pressed: nothing quaffed, nothing played
        self.assertEqual(self.play(s2), [[], [], [], [], []])               # animations "off": nothing plays
        self.assertEqual(s1.game.recording.chunks, s2.game.recording.chunks)
        self.assertEqual(s1.game.state_digest(), s2.game.state_digest())

    def test_first_key_while_dying_only_fast_forwards(self):
        s = self.session()
        v = s.view
        hero = s.hero_pos()
        from frontend.animevents import Event
        clips, _ = build([Event("hero_death", {"cell": hero})], hero_unit=AD.hero_unit(s.hero_look(), None))
        s.anim.play(clips)
        s.end_wait = True
        s.tick(50.0)
        self.assertTrue(s.anim.dying())
        n = len(s.game.recording.chunks)
        s.key_down("x", 50.1)                                              # during the fall: only fast-forwards, no tombstone yet
        self.assertTrue(s.end_wait)
        self.assertFalse(s.anim.dying())
        self.assertIsNotNone(s.anim.held)
        self.assertEqual(len(s.game.recording.chunks), n)
        self.assertIs(s.view, v)


class SearchTest(unittest.TestCase):
    """Searching: continuous searching speeds up (the first turn as usual), holding the search key / button, question
    and exclamation marks."""

    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_search_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=7, preset="original"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": preset}))
        s.prefs["hints"] = False
        s.press(chr(13))
        self.assertEqual(s.mode, "play")
        return s

    @staticmethod
    def n(s):
        return len(s.game.recording.chunks)

    def test_first_turn_normal_then_fast(self):
        from frontend import controls as C
        s = self.session()
        n0 = self.n(s)
        s.start_rest("turns", 40)
        s.tick(10.0)
        self.assertEqual(self.n(s) - n0, 1)                                # the first turn as usual
        s.tick(10.0 + C.SEARCH_FIRST_GAP - 0.05)
        self.assertEqual(self.n(s) - n0, 1)                                # a pause (the question mark pops up)
        t, ticks = 10.0 + C.SEARCH_FIRST_GAP, 0
        while s.resting is not None and ticks < 200:
            s.tick(t)
            t += 1.0 / 60
            ticks += 1
        self.assertEqual(self.n(s) - n0, 40)
        self.assertEqual(set(s.game.recording.chunks[n0:]), {"s"})          # the recording is only a series of original s
        # Much faster afterwards: 39 turns take well under half a second
        self.assertLess(t - (10.0 + C.SEARCH_FIRST_GAP), 0.5)
        self.assertLessEqual(C.SEARCH_BURST, 4)

    def test_hold_search_key(self):
        from frontend import controls as C
        s = self.session()
        n0 = self.n(s)
        s.key_down("s", 1.0)
        self.assertEqual(self.n(s) - n0, 1)                                # pressed: one search as usual
        s.tick(1.0 + C.SEARCH_HOLD_DELAY - 0.05)
        self.assertEqual(self.n(s) - n0, 1)
        self.assertIsNone(s.resting)
        s.tick(1.0 + C.SEARCH_HOLD_DELAY + 0.01)                           # held: continuous searching starts
        self.assertEqual(s.resting["goal"], "hold")
        self.assertGreater(self.n(s) - n0, 1)
        s.tick(1.0 + C.SEARCH_HOLD_DELAY + 0.05)
        k = self.n(s)
        s.key_up("s", 2.0)                                                 # released: stops
        self.assertIsNone(s.resting)
        self.assertIsNone(s.search_hold)
        s.tick(2.5)
        self.assertEqual(self.n(s), k)
        self.assertEqual(set(s.game.recording.chunks[n0:]), {"s"})
        # A tap (released quickly): searches once
        s.key_down("s", 3.0)
        s.key_up("s", 3.05)
        s.tick(3.6)
        self.assertEqual(self.n(s), k + 1)

    def test_hold_stops_itself_and_stays_stopped(self):
        from frontend import controls as C
        s = self.session()
        s.key_down("s", 1.0)
        s.tick(1.0 + C.SEARCH_HOLD_DELAY + 0.01)
        self.assertIsNotNone(s.resting)
        s.stop_rest()                                                      # stopped by itself (a monster came, a message, ...)
        k = self.n(s)
        s.tick(2.0)
        s.tick(2.5)
        self.assertIsNone(s.resting)                                       # no more searching while the key is still held
        self.assertEqual(self.n(s), k)
        self.assertFalse(s.busy() and s.search_hold is not None and not s.search_hold["stopped"])
        s.key_up("s", 3.0)
        s.cancel_holds()
        self.assertIsNone(s.search_hold)

    def test_hold_search_button_with_mouse(self):
        from frontend import controls as C
        s = self.session(preset="modern")
        rect = s.bottom().buttons["search"]
        x, y = rect[0] + 4, rect[1] + 4
        n0 = self.n(s)
        s.click(x, y, "left")
        self.assertEqual(self.n(s) - n0, 1)
        s.tick(5.0)
        s.tick(5.0 + C.SEARCH_HOLD_DELAY + 0.01)
        self.assertEqual((s.resting or {}).get("goal"), "hold")
        s.release(x, y, "left")
        self.assertIsNone(s.resting)

    def test_question_marks_are_throttled(self):
        a = Animator()
        self.assertTrue(a.add_mark("q", (3, 3)))
        self.assertFalse(a.add_mark("q", (3, 3)))                          # the previous one has not started timing: no pile-up
        a.tick(1.0)
        self.assertFalse(a.add_mark("q", (3, 3)))                          # just popped up: no pile-up
        a.tick(1.2)
        self.assertTrue(a.add_mark("q", (3, 3)))
        a.tick(1.21)
        a.tick(1.4)
        self.assertTrue(a.add_mark("q", (3, 3)))
        a.tick(1.41)
        self.assertEqual(len(a.marks), 3)                                  # at most 3 at once
        a.tick(1.49)
        self.assertFalse(a.add_mark("q", (3, 3)))                          # gap x 3 > half a second: at most 3 at once
        a.tick(1.51)                                                       # the first has stayed half a second: gone
        self.assertEqual(len(a.marks), 2)
        st = a.mark_states()
        self.assertTrue(all(k == "q" and hero for k, _c, hero, _r, _al in st))
        self.assertGreater(st[0][3], st[1][3])                             # the earlier one has floated higher
        self.assertTrue(a.due(False))
        self.assertFalse(a.due(False, decor=False))                        # question marks are decoration: no timed frames needed for them
        self.assertTrue(a.add_mark("alert", (3, 9), hero=False))
        self.assertTrue(a.due(False, decor=False))
        a.skip()                                                           # a key fast-forwards: marks still disappear on their own
        self.assertEqual(len(a.marks), 3)
        a.tick(9.0)
        a.tick(10.0)
        self.assertEqual(a.marks, [])

    def test_session_marks_and_drawing(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session()
        r, c = Renderer(), pygame.Surface((W, H))
        s.press("s")
        self.assertEqual([m.kind for m in s.anim.marks], ["q"])
        self.assertEqual(s.anim.marks[0].cell, s.hero_pos())
        s.tick(1.0)
        r.draw(c, s)
        with_mark = pygame.image.tobytes(c, "RGB")
        s.tick(5.0)
        self.assertEqual(s.anim.marks, [])
        r.draw(c, s)
        self.assertNotEqual(with_mark, pygame.image.tobytes(c, "RGB"))      # the question mark really is drawn
        # Found something: only the yellow exclamation mark, no question mark; with animations "off" no question mark
        # but the exclamation mark still shows
        from frontend.animevents import Event
        hero = s.hero_pos()
        s._marks([Event("mark", {"what": "search", "cell": hero}), Event("mark", {"what": "found", "cell": hero})])
        self.assertEqual([m.kind for m in s.anim.marks], ["found"])
        s.anim.clear()
        s.prefs["anim"] = "off"
        s.press("s")
        self.assertEqual(s.anim.marks, [])
        s._marks([Event("mark", {"what": "alert", "cell": (hero[0], hero[1] + 1), "letter": "H"})])
        self.assertEqual([(m.kind, m.hero) for m in s.anim.marks], [("alert", False)])
        s.tick(6.0)
        r.draw(c, s)                                                       # the one above a monster can be drawn too (no error)


if __name__ == "__main__":
    unittest.main()
