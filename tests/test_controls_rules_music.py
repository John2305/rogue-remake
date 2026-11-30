"""Small fixes to controls and messages, fixed rule information, defeat animations and background music.

Tests grouped by topic; animations and music come last.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import replay  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language, ui  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def msg_ids(s):
    out = []
    for mr in s.result.message_records if s.result is not None else ():
        for p in mr.parts:
            if p.rec is not None:
                out.append(p.rec.id)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_b5_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=3, preset="modern", game=None, auto_more=True):
        s = Session(self.store, seed_fn=lambda: seed, bindings=Bindings({"preset": preset}))
        s.prefs["auto_more"] = auto_more
        if game is not None:
            s.start(game)
        else:
            s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def assert_replays(self, g):
        self.assertEqual(replay(g.recording).state_digest(), g.state_digest())


class NoAppropriateMessageTest(Base):
    """Pressing "quaff" at the start: "you don't have anything appropriate" appears in the message area as in the
    original (in both languages)."""

    def test_quaff_at_start_shows_message(self):
        for preset, key in (("modern", "p"), ("original", "q")):
            for lang, want in (("en", "You don't have anything appropriate"),
                               ("zh", "\u4f60\u6ca1\u6709\u5408\u9002\u7684\u4e1c\u897f")):
                for auto in (True, False):
                    set_language(lang)
                    s = self.session(5, preset, auto_more=auto)
                    s.trigger(key)
                    self.assertEqual(s.game.waiting.kind, "command")
                    self.assertEqual(list(s.chunks), ["q", "*"])
                    self.assertIn("inv.noappropriate", msg_ids(s))
                    rows = [r[0] for r in s.message_rows()]
                    self.assertIn(want, rows, (preset, lang, auto))
                    self.assert_replays(s.game)


class CtrlCEscTest(Base):
    """Ctrl+C is special only with Original keys; Esc works in layers (the same in both presets)."""

    def chunks(self, s, n0):
        return list(s.game.recording.chunks[n0:])

    def test_modern_ctrl_c_is_ordinary(self):
        s = self.session(11, "modern")
        n0 = len(s.game.recording.chunks)
        s.key_down("ctrl+c", 0.0)                     # reading a command: unbound, no keys sent
        self.assertEqual(self.chunks(s, n0), [])
        self.assertFalse(s.game.over)
        s.trigger("h")                                # wield: an item question
        self.assertEqual(s.game.waiting.kind, "item")
        n1 = len(s.game.recording.chunks)
        s.key_down("ctrl+c", 0.0)                     # choice mode: not sent as the original Ctrl-C either
        self.assertEqual(self.chunks(s, n1), [])
        self.assertEqual(s.game.waiting.kind, "item")
        s.trigger("esc")
        self.assertEqual(s.game.waiting.kind, "command")
        self.assert_replays(s.game)

    def test_modern_ctrl_c_careful_run_and_rebind(self):
        b = Bindings({"preset": "modern"})
        self.assertNotIn("ctrl+c", b.fixed())
        self.assertIsNone(b.command("ctrl+c"))
        b.set_modifier("careful", "ctrl")             # careful-run modifier Ctrl: Ctrl+C becomes careful run down-right again
        self.assertEqual(b.command("ctrl+c"), ("downright", "careful"))
        b2 = Bindings({"preset": "modern"})
        b2.assign("inventory", 2, "ctrl+c")           # can be rebound
        self.assertEqual(b2.command("ctrl+c"), ("inventory", None))
        b3 = Bindings({"preset": "modern", "overrides": {"modern": {"search": ["ctrl+c"]}}})
        self.assertEqual(b3.command("ctrl+c"), ("search", None))     # the rebinding in the settings file reads back
        o = Bindings({"preset": "original", "overrides": {"original": {"search": ["ctrl+c"]}}})
        self.assertIsNone(o.command("ctrl+c"))        # Original keys: Ctrl+C cannot be rebound
        self.assertIn("ctrl+c", o.fixed())
        s = self.session(11, "modern")
        s.bindings.set_modifier("careful", "ctrl")
        n0 = len(s.game.recording.chunks)
        s.key_down("ctrl+c", 0.0)
        self.assertEqual(self.chunks(s, n0), ["\x0e"])   # ^N: the original careful run down-right
        self.assert_replays(s.game)

    def test_original_ctrl_c_still_goes_to_core(self):
        s = self.session(11, "original")
        s.trigger("w")
        n0 = len(s.game.recording.chunks)
        s.key_down("ctrl+c", 0.0)
        self.assertEqual(self.chunks(s, n0), ["\x03"])
        self.assertEqual(s.game.waiting.kind, "yesno")
        s.trigger("n")
        self.assertFalse(s.game.over)

    def test_menu_quit_hint_per_preset(self):
        for preset, want in (("modern", ""), ("original", "Ctrl+C")):
            s = self.session(2, preset)
            s.open_menu()
            it = next(i for i in s.ui[-1].items if i.action == ("quit_confirm",))
            self.assertEqual(it.key, want)

    def test_esc_layers(self):
        for preset in ("modern", "original"):
            s = self.session(12, preset)
            # reading a command, nothing to cancel: open the menu (no keys)
            n0 = len(s.game.recording.chunks)
            s.trigger("esc")
            self.assertEqual(s.ui[-1].kind, "game")
            s.trigger("esc")                          # a popup is open: close the topmost one
            self.assertEqual(s.ui, [])
            self.assertEqual(self.chunks(s, n0), [])
            # Opening help during a question: Esc first closes help (top layer), pressing it again cancels the question as in the original
            s.trigger("t")
            self.assertEqual(s.game.waiting.kind, "direction")
            s.trigger("f1")
            self.assertEqual(s.ui[-1].kind, "codex")      # F1 opens the codex
            s.trigger("esc")
            self.assertEqual(s.ui, [])
            self.assertEqual(s.game.waiting.kind, "direction")
            s.trigger("esc")
            self.assertEqual(s.game.waiting.kind, "command")
            self.assertEqual(self.chunks(s, n0), ["t", "\x1b"])
            self.assertEqual(s.ui, [])
            # after a count prefix: cancel as in the original
            s.trigger("1")
            s.trigger("esc")
            self.assertEqual(s.game.waiting.kind, "command")
            self.assertEqual(self.chunks(s, n0)[-2:], ["1", "\x1b"])
            self.assertEqual(s.ui, [])
            self.assert_replays(s.game)

    def test_esc_stops_walk_and_search_without_menu(self):
        s = self.session(4, "modern")
        s.key_down("d", 0.0)
        s.tick(0.3)                                   # held: walking starts
        s.tick(0.4)
        self.assertTrue(s.hold.active() and s.hold.pending["walking"])
        s.key_down("esc", 0.45)
        self.assertFalse(s.hold.active())
        self.assertEqual(s.ui, [])                    # only stops, no menu opens
        s.start_rest("turns", 50)
        self.assertIsNotNone(s.resting)
        s.tick(1.0)
        s.key_down("esc", 1.01)
        self.assertIsNone(s.resting)
        self.assertEqual(s.ui, [])
        self.assert_replays(s.game)


class SearchButtonTest(Base):
    """Search takes the biggest button instead of rest; "rest until ..." lives in the search button's right-click menu."""

    def run_rest(self, s, steps=3000):
        t = 0.0
        for _ in range(steps):
            t += 0.05
            s.tick(t)
            if s.resting is None:
                break

    def test_layout(self):
        from frontend import layout as L
        rects = {b.id: L.btn_rect(b) for b in L.BUTTONS}
        x, y, w, h = rects["search"]
        self.assertEqual((y, h), (L.BOT_Y, L.BOT_H))            # the whole left column
        self.assertEqual(rects["rest"][2:], rects["help"][2:])  # rest is as big as discoveries / help / menu
        self.assertEqual(rects["rest"][2:], rects["discoveries"][2:])
        self.assertEqual(rects["rest"][2:], rects["menu"][2:])

    def test_menus(self):
        s = self.session(3)
        s.open_search_menu()
        self.assertEqual([it.action for it in s.ui[-1].items],
                         [("rest", "turns", 10), ("rest", "turns", 20), ("rest", "turns", 50),
                          ("rest", "found", 300), ("rest", "hp"), ("rest", "hunger")])
        s.ui = []
        s.do_function("rest_until")                   # the "rest until ..." function opens this menu too
        self.assertEqual(s.ui[-1].kind, "search")
        s.ui = []
        s.open_rest_menu()
        self.assertEqual([it.action for it in s.ui[-1].items], [("func", "rest")])
        n0 = len(s.game.recording.chunks)
        s.trigger("enter")
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["."])

    def test_every_goal_sends_only_s(self):
        for goal, n in (("turns", 20), ("hunger", 0), ("found", 300)):
            s = self.session(3)
            n0 = len(s.game.recording.chunks)
            s.start_rest(goal, n)
            self.run_rest(s, 400)
            s.stop_rest()
            got = set(s.game.recording.chunks[n0:])
            self.assertEqual(got, {"s"}, goal)
            self.assert_replays(s.game)

    def test_stops_when_something_is_found(self):
        """A hidden door right next to the start (debug start on level 12, seed 11): "50 turns" and "until the hunger
        state changes" both stop on finding it as in the original, saying "found something"."""
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        for goal, n in (("turns", 50), ("hunger", 0)):
            g = DEBUG_ONLY_new_game_at_depth(11, 12)
            s = self.session(game=g)
            n0 = len(s.game.recording.chunks)
            s.start_rest(goal, n)
            self.run_rest(s)
            self.assertIsNone(s.resting)
            self.assertEqual(s.note_flash[0], "search.end.found", goal)
            self.assertEqual(s.screen_char(8, 8), "+")
            k = len(s.game.recording.chunks) - n0
            self.assertLess(k, 50)


class FixedRulesTest(Base):
    """Fixed rules that are the same in every game may be shown (weapon damage dice, fixed monster values)."""

    def test_tables_match_source(self):
        """The static tables of frontend/rules.py match core's tables (both copied from the original source) entry by entry."""
        from core import tables as T
        from core.const import ISFLY, ISGREED, ISINVIS, ISMEAN
        from frontend import rules
        for i, m in enumerate(T.MONSTERS):
            ch = chr(65 + i)
            name, lvl, arm, dmg, flags = rules.MONSTERS[ch]
            self.assertEqual((name, lvl, arm, dmg), (m.name, m.lvl, m.arm, m.dmg), ch)
            want = {f for f, bit in (("mean", ISMEAN), ("fly", ISFLY), ("greed", ISGREED),
                                     ("invis", ISINVIS)) if m.flags & bit}
            self.assertEqual(set(flags), want, ch)
        for i, w in enumerate(T.INIT_DAM):
            name = T.WEAP_INFO[i].name
            wield, hurl, launcher = rules.WEAPONS[name]
            self.assertEqual((wield, hurl), (w.dam, w.hrl), name)
            self.assertEqual(launcher, None if w.launch < 0 else T.WEAP_INFO[w.launch].name, name)
        self.assertEqual(rules.STR_PLUS, tuple(T.STR_PLUS))
        self.assertEqual(rules.ADD_DAM, tuple(T.ADD_DAM))
        self.assertEqual(sorted(rules.WEAPON_ORDER), sorted(rules.WEAPONS))

    def test_shown_armor_matches_core_table(self):
        """The armor shown for each monster = 10 - the armor in core's table (the same as the status line's
        Arm = 10 - s_arm); the source value used by the rules is unchanged; the codex's monster page uses the shown value."""
        from core import tables as T
        from frontend import rules
        from frontend import codex_text
        for i, m in enumerate(T.MONSTERS):
            ch = chr(65 + i)
            for depth in (1, 26, 27, 31):
                st = rules.monster_stats(ch, depth)
                add = max(0, depth - 26)
                self.assertEqual(st["arm_src"], m.arm - add, ch)
                self.assertEqual(st["arm"], 10 - (m.arm - add), ch)
        for lang in ("zh", "en"):
            set_language(lang)
            for i, m in enumerate(T.MONSTERS):
                ch = chr(65 + i)
                line = codex_text.monster_line(ch)
                self.assertIn(str(10 - m.arm), line.split()[3], (ch, line))
        set_language("zh")

    def test_monster_depth_formula(self):
        from frontend import rules
        # Armor shown to the player = 10 - the source value, the same direction as the status line; the rules use arm_src
        self.assertEqual((rules.monster_stats("E", 3)["arm"], rules.monster_stats("E", 3)["arm_src"]), (3, 7))
        st = rules.monster_stats("E", 28)                    # below level 26: level +2, source armor -2 (shown +2)
        self.assertEqual((st["lvl"], st["arm"], st["arm_src"], st["haste"]), (3, 5, 5, False))
        self.assertTrue(rules.monster_stats("D", 30)["haste"])
        self.assertEqual(rules.appear_levels("K"), (1, 6))
        self.assertEqual(rules.appear_levels("H"), (1, 10))
        self.assertEqual(rules.appear_levels("U"), (17, 26))
        self.assertEqual(rules.appear_levels("D"), (22, None))

    def test_tooltips(self):
        s = self.session(7)
        tips = {l.letter: s.item_tip(l.letter) for l in s.view.inventory}
        flat = [x for v in tips.values() for x in v]
        self.assertIn(("tip.dice", {"w": "2d4", "t": "1d3"}), flat)           # mace
        self.assertIn(("tip.dice.arrow", {"w": "1d1", "t": "2d3"}), flat)     # arrows
        lines = s.monster_rule("E")
        self.assertEqual(lines[0][0], ("mon.stats", {"lvl": 1, "arm": 3, "dmg": "1d2"}))
        self.assertEqual(s.monster_rule("F")[0][0][1]["dmg"], ui("mon.dmg.flytrap"))
        self.assertEqual(s.monster_rule("I")[0][0][1]["dmg"], ui("mon.dmg.none"))
        self.assertEqual(s.monster_rule("."), [])

    def test_monster_tip_follows_screen_letter_and_depth(self):
        """The popup only follows the letter on screen (whatever is shown while hallucinating); deep levels use the
        current level."""
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        s = self.session(game=DEBUG_ONLY_new_game_at_depth(5, 28))
        st = s.monster_rule("S")[0][0][1]
        self.assertEqual((st["lvl"], st["arm"]), (3, 7))
        self.assertTrue(any(k == "dim" for _x, k in s.monster_rule("S")))

    def test_discoveries_list_pack_weapons(self):
        s = self.session(7)
        rows = s.disc_entries(0)
        rules_by = {r["app"]: r.get("rule") for r in rows if r["t"] == ")"}
        self.assertEqual(rules_by.get("mace"), ("tip.dice", {"w": "2d4", "t": "1d3"}))
        self.assertIn("short bow", rules_by)
        self.assertIn("arrow", rules_by)


class DeathAnimTest(Base):
    """A defeated monster fades out on the spot with a burst of pixel particles; with manual --More-- confirmation it
    waits first; it can be skipped and switched off; frontend only (recording and turns unchanged)."""

    def small_fight(self, auto_more=True, anim=True, stop_on_kill=False):
        """A fixed small fight: an emu and a snake next to the hero, both with 1 hit point; fight the emu first, then the
        snake, until both are defeated."""
        import sys
        sys.path.insert(0, os.path.dirname(__file__))
        from test_items import DIRS, empty_game, put_monster
        from core.const import FLOOR, F_REAL
        s = Session(self.store, seed_fn=lambda: 7, bindings=Bindings({"preset": "modern"}))
        s.prefs["auto_more"] = auto_more
        s.prefs["anim"] = anim
        game = empty_game(12345)
        g = game._g
        dirs = []
        for k, (dy, dx) in sorted(DIRS.items()):
            y, x = g.hero.y + dy, g.hero.x + dx
            if g.chat(y, x) == FLOOR and g.moat(y, x) is None and (g.flat(y, x) & F_REAL):
                dirs.append((k, y, x))
        (k1, y1, x1), (k2, y2, x2) = dirs[:2]
        put_monster(g, "E", y1, x1, hp=1)
        put_monster(g, "S", y2, x2, hp=1)
        s.start(game)
        seen = []
        orig = s._apply
        n_fx = [0]

        def hook(res, start, s=s, orig=orig):
            orig(res, start)                  # look only after this step has been fully handled (automatic confirmation is in the second half of _apply)
            if len(s.anim.fx) != n_fx[0] or any(f.t0 is None and not f.hold for f in s.anim.fx):
                n_fx[0] = len(s.anim.fx)
                if s.anim.fx:
                    seen.append([(f.cell, f.letter, f.hold) for f in s.anim.fx])
                    if stop_on_kill:
                        raise StopIteration
        s._apply = hook
        try:
            for key, y, x in ((k1, y1, x1), (k2, y2, x2)):
                for _ in range(60):
                    if g.moat(y, x) is None:
                        break
                    while s.more_active:
                        s.press(" ")
                    s.press(key)
        except StopIteration:
            pass
        return s, seen

    def test_kill_starts_fade_and_particles(self):
        s, seen = self.small_fight(stop_on_kill=True)
        (cell, letter, hold), = seen[0]
        self.assertEqual((letter, hold), ("E", False))
        self.assertTrue(s.busy())
        s.tick(10.0)
        f = s.anim.fx[0]
        # The dissolve follows the white flash of the hit that killed it (f.delay; with the long sword strip the hit is frame 4)
        start = 10.0 + f.delay
        self.assertEqual(f.tile_alpha(start), 255)
        self.assertLess(f.tile_alpha(start + 0.2), 255)
        self.assertTrue(f.particle_states(start + 0.1))
        s.tick(start + 0.6)
        self.assertEqual(s.anim.fx, [])

    def test_route_unchanged_and_toggle(self):
        s1, seen1 = self.small_fight(anim=True)
        s2, seen2 = self.small_fight(anim=False)
        self.assertEqual(seen2, [])
        self.assertEqual({f[1] for snap in seen1 for f in snap}, {"E", "S"})
        self.assertEqual(s1.game.recording.chunks, s2.game.recording.chunks)   # animations do not change the recording
        self.assertEqual(s1.game.state_digest(), s2.game.state_digest())

    def test_skip_on_key(self):
        s, _seen = self.small_fight(stop_on_kill=True)
        s.tick(1.0)
        self.assertTrue(s.anim.fx)
        s.key_down("x", 1.05)
        self.assertEqual(s.anim.fx, [])

    def test_manual_more_holds_tile(self):
        from frontend.anim import Animator
        a = Animator()
        a.add((5, 5), "E", hold=True)
        self.assertFalse(a.active())
        a.tick(1.0)
        self.assertEqual(a.fx[0].tile_alpha(2.0), 255)       # held: stays full
        a.release()
        a.tick(3.0)
        self.assertLess(a.fx[0].tile_alpha(3.2), 255)
        a.tick(3.6)
        self.assertEqual(a.fx, [])

    def test_manual_more_in_session(self):
        """Automatic confirmation off: when the step of the defeat stops at a --More--, the tile stays until confirmed,
        then dissolves."""
        s, seen = self.small_fight(auto_more=False, stop_on_kill=True)
        holds = [h for (_c, _l, h) in seen[0]]
        if s.more_active:
            self.assertEqual(holds, [True])
            self.assertFalse(s.anim.active())
            while s.more_active:
                s.trigger("space")
            self.assertTrue(s.busy())
            s.tick(5.0)
            self.assertFalse(s.anim.fx[0].hold)
        else:
            self.assertEqual(holds, [False])                 # no --More-- in this step: starts right away

    def test_death_cells(self):
        from frontend.anim import death_cells
        old = [""] + ["." * 10] * 22
        new = list(old)
        old = list(old)
        old[3] = "..E...S..."
        new[3] = "..)...S..."
        self.assertEqual(death_cells(old, new, ["E"], (3, 3)), [(3, 2, "E")])
        # The name cannot be recognised while hallucinating (None): take the vanished letter nearest to @
        old[3] = "..Q.....Z."
        new[3] = ".........."
        self.assertEqual(death_cells(old, new, [None], (3, 1)), [(3, 2, "Q")])




class FakeMusic:
    """A fake mixer with the same interface as pygame.mixer.music (records the calls)."""

    def __init__(self, fail_load=False):
        self.calls = []
        self.fail_load = fail_load

    def load(self, p):
        if self.fail_load:
            raise OSError("cannot open")
        self.calls.append(("load", os.path.basename(p)))

    def play(self, loops=0, fade_ms=0):
        self.calls.append(("play", loops, fade_ms))

    def fadeout(self, ms):
        self.calls.append(("fadeout", ms))

    def stop(self):
        self.calls.append(("stop",))

    def set_volume(self, v):
        self.calls.append(("volume", round(v, 2)))


class MusicTest(Base):
    """Background music, playback only: looping, a low default volume, switch and volume, fading in and out of the
    game, silence without a track."""

    def music_dir(self, name="game.ogg"):
        d = os.path.join(self.dir, "music")
        os.makedirs(d, exist_ok=True)
        if name:
            open(os.path.join(d, name), "wb").close()
        return d

    def test_fade_in_loop_volume_fade_out(self):
        from frontend.music import FADE_MS, MusicPlayer
        m = FakeMusic()
        mp = MusicPlayer(self.music_dir(), mixer=m)
        mp.update(True, 20, 1)
        self.assertEqual(m.calls, [("load", "game.ogg"), ("play", -1, FADE_MS), ("volume", 0.2)])
        mp.update(True, 20, 2)                            # new level: no track change for now (the hook exists)
        self.assertEqual(len(m.calls), 3)
        mp.update(True, 45, 2)
        self.assertEqual(m.calls[-1], ("volume", 0.45))
        mp.update(False, 45)
        self.assertEqual(m.calls[-1], ("fadeout", FADE_MS))
        self.assertIsNone(mp.current)

    def test_silent_without_music_or_on_errors(self):
        from frontend.music import MusicPlayer
        m = FakeMusic()
        mp = MusicPlayer(self.music_dir(None), mixer=m)    # no track in the folder
        mp.update(True, 20)
        self.assertEqual(m.calls, [])
        bad = MusicPlayer(self.music_dir("game.mp3"), mixer=FakeMusic(fail_load=True))
        bad.update(True, 20)                              # a file that cannot be played: no error, not retried
        bad.update(True, 20)
        self.assertIsNone(bad.current)
        MusicPlayer(os.path.join(self.dir, "nowhere")).update(True, 20)   # the real mixer, no folder

    def test_real_mixer_with_dummy_audio(self):
        """The real pygame.mixer.music (SDL dummy audio driver): play a generated WAV, fading out does not block."""
        import math
        import struct
        import time
        import wave
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame
        try:
            pygame.mixer.init()
        except pygame.error:
            self.skipTest("no mixer")
        d = self.music_dir(None)
        w = wave.open(os.path.join(d, "game.wav"), "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(11025)
        w.writeframes(b"".join(struct.pack("<h", int(2000 * math.sin(i / 9))) for i in range(11025)))
        w.close()
        from frontend.music import MusicPlayer
        mp = MusicPlayer(d)
        mp.update(True, 20)
        self.assertTrue(pygame.mixer.music.get_busy())
        self.assertAlmostEqual(pygame.mixer.music.get_volume(), 0.2, places=1)
        t = time.time()
        mp.update(False, 20)
        self.assertLess(time.time() - t, 0.5)             # fading out does not block
        mp.stop()
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()

    def test_session_state_and_settings(self):
        from frontend.settings_ui import SettingsScreen
        s = self.session(3)
        self.assertEqual(s.music_state(), (True, 20, 1))  # in a game, on by default, volume 20%
        s.prefs["music"] = False
        self.assertFalse(s.music_state()[0])
        s.prefs["music"] = True
        st = SettingsScreen(s, in_game=True)
        s.ui.append(st)
        st.activate(("music_volume",), 1)
        self.assertEqual(s.music_state()[1], 25)          # settings screen open: previews the value being edited
        st.activate(("music",), 1)
        self.assertFalse(s.music_state()[0])
        s.ui = []
        self.assertEqual(s.music_state(), (True, 20, 1))  # not saved: back to the old value
        s.mode = "title"
        self.assertFalse(s.music_state()[0])              # leaving the game: fade out

    def test_settings_file_roundtrip(self):
        from frontend.settings import Settings
        st = Settings(os.path.join(self.dir, "ud"))
        # anim is the "animation speed" normal / fast / off (default normal)
        self.assertEqual((st.general["music"], st.general["music_volume"], st.general["anim"]), (True, 20, "normal"))
        st.general.update(music=False, music_volume=65, anim="off")
        st.save()
        st2 = Settings(os.path.join(self.dir, "ud"))
        st2.load()
        self.assertEqual((st2.general["music"], st2.general["music_volume"], st2.general["anim"]),
                         (False, 65, "off"))
        st2.general["anim"] = True            # older settings files: true -> normal, false -> off
        st2.save()
        self.assertEqual(Settings(os.path.join(self.dir, "ud")).general["anim"], "normal")
        st2.general["anim"] = False
        st2.save()
        self.assertEqual(Settings(os.path.join(self.dir, "ud")).general["anim"], "off")




# ================================================================ crash fixes in the frontend
class StackedMenuCrashTest(Base):
    """Right-clicking a line of the original inventory list, then another line, used to stack two item menus, and moving
    the mouse over the lower menu's lines raised IndexError. Now the open item menu is replaced; ('menu', i) is only
    registered for the topmost menu; motion checks the index range."""

    def test_second_right_click_replaces_menu_and_motion_is_safe(self):
        import pygame
        from frontend import layout as L
        from frontend.controls import Menu
        from frontend.render import H, Renderer, W
        pygame.init()
        pygame.display.set_mode((8, 8))
        r = Renderer()
        c = pygame.Surface((W, H))
        s = self.session(3)
        s.trigger("i")
        r.draw(c, s)
        rows = {a[1]: x for x, a in s.hits if a[0] == "pick"}
        s.click(rows["a"][0] + 5, rows["a"][1] + 2, "right")
        r.draw(c, s)
        box = [x for x, a in s.hits if a == ("noop",)][-1]
        rc = rows["c"]
        p = next((x, rc[1] + 1) for x in range(rc[0], rc[0] + rc[2], 4) if not L.inside(box, x, rc[1] + 1))
        s.click(*p, "right")
        r.draw(c, s)
        self.assertEqual(sum(1 for u in s.ui if isinstance(u, Menu) and u.kind == "item"), 1)
        for rect, _a in list(s.hits):                       # the mouse sweeps over every clickable area: no exception
            s.motion(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
        # Two menus forced on top of each other (if some other path stacked them): the lower one registers no lines and motion stays in range
        s.ui = []
        s.open_item_menu("a")
        s.ui.append(Menu("game", ("menu.title", {}), s.ui[-1].items[:2]))
        r.draw(c, s)
        self.assertTrue(all(a[1] < 2 for _x, a in s.hits if a[0] == "menu"))
        for rect, _a in list(s.hits):
            s.motion(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)


if __name__ == "__main__":
    unittest.main()
