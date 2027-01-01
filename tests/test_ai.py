"""The computer player: it plays the same games as the finished players, by the same rules as core/, on a server
without a screen too, and the pixel version shows its games with its thoughts.

Tests that need the extension module are skipped until it is built (see the README).
"""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ai.run as run  # noqa: E402
from ai import batch  # noqa: E402
from ai.__main__ import CHECK_SEED, EXPECTED, keys_hash  # noqa: E402
from core import Game  # noqa: E402
from frontend import gamelog, watch  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.session import Session  # noqa: E402

try:
    import rogue_native
except ImportError:
    rogue_native = None
needs_native = unittest.skipIf(rogue_native is None, "rogue_native is not built (see the README)")


@needs_native
class SameGamesTest(unittest.TestCase):
    """One long game per recipe, key for key as the finished players played it."""

    def same_game(self, recipe):
        g = run.AiGame(recipe, CHECK_SEED).play()
        chunks = g.game.chunks()
        self.assertEqual((len(chunks), keys_hash(chunks)[:16], g.result["reason"], g.result["level"]), EXPECTED[recipe])

    def test_first_win(self):
        self.same_game("first-win")

    def test_second_win(self):
        self.same_game("second-win")

    def test_final(self):
        self.same_game("final")

    def test_unknown_recipe(self):
        with self.assertRaises(ValueError):
            rogue_native.Player("best")


@needs_native
class SameRulesTest(unittest.TestCase):
    """The rules exist twice, in Python (core/) and in Rust (native/src). Fed with the keys of a game the computer
    played, both must show the same screens and end up in the same state after every single input."""

    def test_python_and_rust_agree(self):
        for seed in (319, 366):
            with self.subTest(seed=seed):
                played = run.AiGame("final", seed).play()
                py, rust = Game(seed, played.options), rogue_native.Game(seed, played.options)
                for i, keys in enumerate(played.game.chunks()):
                    self.assertEqual(py.send(keys), rust.send(keys), "result of input %d" % (i + 1))
                    self.assertEqual(py.view(), rust.view(), "view after input %d" % (i + 1))
                    text = rust.canonical().encode()
                    self.assertEqual(py.state_digest(), hashlib.sha256(text).hexdigest(), "state after %d" % (i + 1))
                self.assertTrue(py.over and rust.over)
                self.assertEqual(py.result, rust.result)


@needs_native
class LogTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_the_log_is_the_game(self):
        g = run.AiGame("final", 11, self.dir.name).play()
        info = gamelog.read_log(g.path)
        self.assertEqual(tuple(info["chunks"]), g.game.chunks())
        self.assertEqual(info["header"]["player"], "AI (final)")
        self.assertTrue(gamelog.is_ai(info["header"]))
        self.assertTrue(all(info["thoughts"]))
        self.assertEqual(info["end"]["result"], "died")
        self.assertEqual(info["end"]["turns"], str(g.turn))
        self.assertEqual(info["marks"][-1][0], g.turn)
        self.assertTrue(os.path.basename(g.path).endswith("-AI-died.txt"))

    def test_the_best_of_several_games_is_written_down(self):
        played = []
        with mock.patch.object(run, "new_seed", side_effect=[21, 22, 23]):
            job = run.Job(tries=3, log_dir=self.dir.name)
            while not job.work(0.05):
                played.append(job.number)
        self.assertEqual(set(played) - {1, 2, 3}, set())
        ranks = {seed: run.AiGame("final", seed).play().rank() for seed in (21, 22, 23)}
        self.assertEqual(ranks[job.game.seed], max(ranks.values()))
        self.assertEqual(os.listdir(self.dir.name), [os.path.basename(job.path)])

    def test_the_recorded_win(self):
        info = gamelog.read_log(run.FIRST_WIN_LOG)
        chunks = info["chunks"]
        self.assertEqual((len(chunks), keys_hash(chunks)[:16], info["end"]["result"]), EXPECTED["first-win"][:3])
        rec = gamelog.log_recording(info)
        game = rogue_native.Game(rec.seed, rec.options)
        for keys, mark in zip(chunks, info["marks"]):
            game.send(keys)
            self.assertEqual(game.turn, mark[0])
        self.assertEqual((game.result["reason"], str(game.result["score"])), ("won", info["end"]["score"]))


@needs_native
class ServerTest(unittest.TestCase):
    """Playing without pygame and without a screen: one game, or a batch in several processes."""

    # a system that is not Windows and has no pygame, as far as Python can tell
    SERVER = ("import sys; sys.platform = 'linux'; sys.modules['pygame'] = None; "
              "from ai.__main__ import main; sys.exit(main(sys.argv[1:]))")

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def run_python(self, *args):
        return subprocess.run([sys.executable, *args], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"), capture_output=True, text=True,
                              encoding="utf-8")

    def read(self, *names):
        with open(os.path.join(self.dir.name, *names), encoding="utf-8") as f:
            return f.read()

    def test_one_game_without_pygame(self):
        p = self.run_python("-c", self.SERVER, "play", "--no-watch", "--seed", "11", "--log-dir", self.dir.name)
        self.assertEqual((p.returncode, p.stderr, len(os.listdir(self.dir.name))), (0, "", 1))
        p = self.run_python("-c", self.SERVER, "replay")
        self.assertEqual(p.returncode, 2)
        self.assertIn("play --no-watch", p.stderr)

    def batch(self, first, games, workers, recipe="final"):
        p = self.run_python("-m", "ai", "batch", "--first", str(first), "--games", str(games),
                            "--workers", str(workers), "--recipe", recipe, "--out", self.dir.name)
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        return p.stdout, batch.table(self.dir.name)

    def test_a_batch_goes_on_where_it_stopped(self):
        _, rows = self.batch(5000, 5, 2)
        self.assertEqual({row[0] for row in rows}, set(range(5000, 5005)))
        with open(os.path.join(self.dir.name, "games.csv"), "a", encoding="utf-8") as f:
            f.write("5005,3,0,kil")                     # the computer was switched off in the middle of a line
        _, more = self.batch(5000, 9, 3)
        self.assertEqual(more[:5], rows)
        self.assertEqual(sorted(row[0] for row in more), list(range(5000, 5009)))
        for seed, level, _amulet, end in more[:3]:
            g = run.AiGame("final", seed).play()
            self.assertEqual((level, end), (g.deepest, "killed by " + g.result["killer"]))
        self.assertEqual(os.listdir(os.path.join(self.dir.name, "playing")), [])

    def test_a_batch_stops_at_a_win_and_keeps_its_keys(self):
        said, rows = self.batch(CHECK_SEED, 1000, 1, "first-win")
        self.assertIn("WON with seed %d" % CHECK_SEED, said)
        self.assertEqual(rows, [(CHECK_SEED, 26, 1, "won")])
        self.assertTrue(self.read("won", "%d-checked.txt" % CHECK_SEED).startswith("the same game, won: 19783 keys"))
        again = batch.replay(os.path.join(self.dir.name, "won", "%d-keys.json" % CHECK_SEED))
        self.assertEqual((again.result["reason"], keys_hash(again.chunks())[:16]), ("won", EXPECTED["first-win"][1]))
        self.assertEqual(sum(n.endswith("-AI-won.txt") for n in os.listdir(os.path.join(self.dir.name, "won"))), 1)
        with gzip.open(os.path.join(self.dir.name, "deep.jsonl.gz"), "rt", encoding="utf-8") as f:
            deep = [json.loads(line) for line in f]
        self.assertEqual([(d["seed"], d["level"], d["end"], len(d["keys"])) for d in deep],
                         [(CHECK_SEED, 26, "won", 19783)])
        self.assertIn("already won", self.batch(CHECK_SEED, 1000, 1, "first-win")[0])

    def test_the_keys_of_a_win_are_safe_when_everything_else_fails(self):
        os.mkdir(os.path.join(self.dir.name, "won"))
        g = run.AiGame("final", 11).play()
        with mock.patch.object(batch, "replay", lambda path: run.AiGame("final", 12).play().game), \
                mock.patch.object(run, "GameLogStore", side_effect=OSError("disk full")):
            batch.save_win(g, self.dir.name)
        self.assertEqual(json.loads(self.read("won", "11-keys.json"))["keys"], list(g.game.chunks()))
        self.assertTrue(self.read("won", "11-checked.txt").startswith("NOT THE SAME"))
        self.assertIn("disk full", self.read("won", "11-error.txt"))


class ThoughtTextTest(unittest.TestCase):
    def test_one_language_without_the_tag(self):
        raw = "[get.gold n=11] \u90a3\u8fb9\u6709\u91d1\u5b50 \uff0f Gold over there"
        self.assertEqual(gamelog.thought_text(raw, "en"), "Gold over there")
        self.assertEqual(gamelog.thought_text(raw, "zh"), "\u90a3\u8fb9\u6709\u91d1\u5b50")
        self.assertEqual(gamelog.thought_text("", "en"), "")

    def test_repeated_thoughts_and_people(self):
        info = gamelog.read_log(run.FIRST_WIN_LOG)
        self.assertTrue(info["thoughts"][1].startswith("[get.item"))
        self.assertEqual(info["thoughts"][2], info["thoughts"][1])
        self.assertFalse(gamelog.is_ai({"player": gamelog.PLAYER_HUMAN}))
        self.assertFalse(gamelog.is_ai({}))


class WatchTheAiTest(unittest.TestCase):
    """The title menu "Watch the AI" and the thoughts during playback (no window needed)."""

    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "zh")
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patch = mock.patch.object(run, "games_dir", lambda: os.path.join(self.dir.name, "ai"))
        patch.start()
        self.addCleanup(patch.stop)
        self.s = Session(gamelogs=gamelog.GameLogStore(os.path.join(self.dir.name, "logs")))

    def choose(self, i):
        self.s._title_choose("ai")
        self.s.trigger(str(i))

    def test_the_recorded_win_with_thoughts(self):
        self.choose(1)
        s, w = self.s, self.s.watch
        self.assertEqual((s.mode, w.total, w.origin), ("play", EXPECTED["first-win"][0], "ai"))
        self.assertEqual(w.thought(), "")               # nothing played yet
        s.watch_step()
        self.assertTrue(w.thought().startswith("Here we go."))
        self.assertTrue(s.watch_thoughts)
        s.trigger("t")
        self.assertFalse(s.watch_thoughts)
        set_language("zh")
        self.assertTrue(w.thought().startswith("\u5f00\u59cb"))
        s.trigger("esc")
        self.assertEqual((s.mode, s.ui[-1].kind), ("title", "ai"))

    def test_jump_to_a_level(self):
        """51 levels on the way down and up again: more than fit on the screen."""
        self.choose(1)
        s = self.s
        s.watch_seek(11078)                             # level 25
        s.trigger("l")
        menu = s.ui[-1]
        self.assertEqual((menu.kind, len(menu.items), menu.sel), ("watchlevels", 51, 24))
        self.assertEqual(menu.fit(20), range(5, 25))    # the level on screen is selected and in view
        s.wheel(1)
        self.assertEqual((menu.sel, menu.fit(20)), (24, range(2, 22)))
        s.trigger("pagedown")
        self.assertEqual((menu.sel, menu.fit(20)), (43, range(24, 44)))
        s.trigger("end")
        self.assertEqual((menu.sel, menu.fit(20)), (50, range(31, 51)))
        s.trigger("down")
        self.assertEqual((menu.sel, menu.fit(20)), (0, range(0, 20)))
        s.trigger("enter")
        self.assertEqual((s.ui, s.watch.idx), ([], 1))

    def test_the_result_page_names_the_player(self):
        self.choose(1)
        page = [m.text for m in self.s.watch_result_page()]
        self.assertIn("Player: AI (first-win)", page)

    def play_to_the_end(self):
        for _ in range(4000):
            if self.s.ai_job is None:
                return
            self.assertTrue(self.s.busy())
            self.s.tick(0.0)
        self.fail("the computer did not finish")

    @needs_native
    def test_a_new_game(self):
        self.choose(2)
        self.assertIn("game 1 of 1", self.s.notice)
        self.play_to_the_end()
        self.assertEqual(self.s.mode, "play")
        self.assertTrue(gamelog.is_ai(self.s.watch.header))
        _kept, recent = watch.list_logs(self.s.watch_store(), self.s.ai_store())
        self.assertEqual([r["path"] for r in recent], [self.s.watch.path])
        self.assertIn("  AI  ", watch.row_text(recent[0]))

    @needs_native
    def test_esc_stops_the_computer(self):
        self.choose(3)
        self.s.tick(0.0)
        self.s.trigger("n")                             # other keys do nothing meanwhile
        self.assertIsNotNone(self.s.ai_job)
        self.s.trigger("esc")
        self.assertIsNone(self.s.ai_job)
        self.assertEqual((self.s.mode, self.s.notice), ("title", None))

    def test_without_the_extension(self):
        with mock.patch.dict(sys.modules, {"rogue_native": None}):
            self.choose(2)
        self.assertIsNone(self.s.ai_job)
        self.assertIn("not built", self.s.notice)


if __name__ == "__main__":
    unittest.main()
