"""Display-only fields of core's interface: PlayerView.visible, InputRequest.text / cursor, StepResult.more_esc. They
change no game state, and their content follows spec 08 §6.1."""

import unittest

from core import Game, GameOptions, replay


def _walk(g, keys):
    for k in keys:
        if g.over:
            break
        g.send(k)


class ViewFieldsTest(unittest.TestCase):
    def test_view_does_not_change_state(self):
        for seed in (1, 2, 3, 77):
            g = Game(seed)
            _walk(g, "hjklyubn" * 6 + "s" * 5)
            d0 = g.state_digest()
            for _ in range(3):
                v = g.view()
                self.assertIsInstance(v.visible, frozenset)
            self.assertEqual(d0, g.state_digest())
            self.assertEqual(d0, replay(g.recording).state_digest())

    def test_visible_contains_hero_and_shown_cells(self):
        for seed in range(1, 21):
            g = Game(seed)
            v = g.view()
            hero = [(y, x) for y in range(1, 23) for x in range(80) if v.screen[y][x] == "@"]
            self.assertEqual(len(hero), 1)
            self.assertIn(hero[0], v.visible)
            for (y, x) in v.visible:
                self.assertTrue(1 <= y <= 22 and 0 <= x < 80)
            # Standing in a room at the start (cannot be blind): all 8 neighbours are in view
            hy, hx = hero[0]
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    self.assertIn((hy + dy, hx + dx), v.visible)

    def test_line_input_echo(self):
        g = Game(5)
        g.send("S")
        self.assertEqual(g.waiting.kind, "yesno")
        g.send("n")
        self.assertEqual(g.waiting.kind, "line")
        g.send("ab")
        self.assertEqual(g.waiting.text, "ab")
        g.send("\b")
        self.assertEqual(g.waiting.text, "a")
        g.send("\x1b")
        self.assertEqual(g.waiting.kind, "command")

    def test_line_echo_on_screen(self):
        """get_str echoes the typed text on screen row 0 (in the screen buffer) as the original does."""
        g = Game(5)
        g.send("Sn")
        self.assertEqual(g.view().screen[0].rstrip(), "File name:")
        g.send("ab")
        self.assertEqual(g.view().screen[0].rstrip(), "File name: ab")
        self.assertEqual(g.waiting.cursor, len("File name: ab"))
        g.send("\b")
        self.assertEqual(g.view().screen[0].rstrip(), "File name: a")
        g.send("\x15")                                   # Ctrl-U: clear
        self.assertEqual(g.view().screen[0].rstrip(), "File name:")
        g.send("\x1b")
        self.assertEqual(g.view().screen[0].rstrip(), "")

    def test_call_echo_stays_on_screen(self):
        """After naming (the original's mvwprintw(oy, ox, "%s\\n", opt)) the prompt and the name stay on row 0."""
        g = Game(5)
        letter = next(l.letter for l in g.view().inventory if l.type_char == ")")
        g.send("c" + letter)
        self.assertEqual(g.waiting.kind, "line")
        g.send("foo\r")
        self.assertEqual(g.waiting.kind, "command")
        self.assertEqual(g.view().screen[0].rstrip(), "What do you want to call it? foo")

    def test_echo_does_not_change_rng_or_replay(self):
        from core.game import Recording, replay
        g = Game(6)
        g.send("Sn")
        g.send("xyz")
        g.send("\x1b")
        g.send("hjkl")
        again = replay(Recording.from_json(g.recording.to_json()))
        self.assertEqual(again.state_digest(), g.state_digest())
        self.assertEqual(again._debug_rng_state(), g._debug_rng_state())

    def test_settings_and_new_options(self):
        """view().settings gives the current values of the 'o' command's options; GameOptions can set the starting
        values of flush / tombstone / file; older recordings (without these three options) still load."""
        from core.game import Recording
        g = Game(5, GameOptions(tombstone=False, file="x.sav", flush=True, name="Ann"))
        st = g.view().settings
        self.assertEqual((st["tombstone"], st["file"], st["flush"], st["name"]),
                         (False, "x.sav", True, "Ann"))
        g.send("o")
        g.send("t")                                    # terse = True
        g.send("\x1b")
        g.send(" ")
        self.assertTrue(g.view().settings["terse"])
        d = g.recording.to_json().replace('"flush": true, ', "")
        self.assertTrue(Recording.from_json(d).options.tombstone is False)

    def test_option_cursor(self):
        g = Game(5)
        g.send("o")
        self.assertEqual(g.waiting.kind, "option")
        self.assertEqual(g.waiting.cursor, 0)
        g.send("\r")
        self.assertEqual(g.waiting.cursor, 1)
        g.send("-")
        self.assertEqual(g.waiting.cursor, 0)
        g.send("\x1b")
        self.assertEqual(g.waiting.kind, "more")

    def test_more_esc_parallel(self):
        g = Game(9, GameOptions(inven="slow"))
        _walk(g, "jjjjkkkk")
        r = g.send("i")
        self.assertEqual(len(r.more_points), len(r.more_esc))
        if r.more_points:
            self.assertTrue(all(r.more_esc))


if __name__ == "__main__":
    unittest.main()
