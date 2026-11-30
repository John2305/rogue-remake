"""Key recognition (frontend/keys.py).

Keys come from the system's text-input events (TEXTINPUT): whatever the key cap shows is what the game receives. The
US (kbdus.dll) and Japanese JIS (kbd106.dll) layout tables that ship with Windows (tools/kbd_layout.py only reads
them, nothing is installed or switched) simulate "pressing a physical key -> the system sends KEYDOWN + TEXTINPUT",
checking that the trigger read is the character on the key cap in that layout, especially symbol keys such as
* ^ > < ? / , .; and through the bindings, that with Original keys > is going down, ^ identifies a trap, and so on.
Also checked: the keypad does not produce characters twice, text from system key repeat is dropped, Ctrl+letter,
and the fallback while an IME is composing.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pygame  # noqa: E402

from frontend.bindings import Bindings  # noqa: E402
from frontend.keys import KeyReader, char_trigger, fallback_char, raw_char  # noqa: E402

SYMBOLS = "*^><?/,."


def keydown(key, sc, mod=0):
    return pygame.event.Event(pygame.KEYDOWN, key=key, scancode=sc, mod=mod, unicode="",
                              repeat=0)


def keyup(key, sc, mod=0):
    return pygame.event.Event(pygame.KEYUP, key=key, scancode=sc, mod=mod)


def textinput(t):
    return pygame.event.Event(pygame.TEXTINPUT, text=t)


def sdl_keycode(unshifted: str) -> int:
    """SDL key code: the character of this key without Shift in that layout (lower case for letters)."""
    return ord(unshifted.lower()) if unshifted and ord(unshifted) < 128 else 0x40000000


def press(reader, sc, chars, shift):
    """Simulate pressing the physical key with scancode sc (with or without shift); the system produces the character
    by the layout. Returns the triggers read."""
    plain, shifted = chars
    c = shifted if shift else plain
    if isinstance(c, tuple) or c is None:
        return []
    mod = pygame.KMOD_LSHIFT if shift else 0
    out = []
    out += reader.feed(keydown(sdl_keycode(plain if isinstance(plain, str) else "?"), sc, mod))
    out += reader.feed(textinput(c))
    out += reader.feed(keyup(sdl_keycode(plain if isinstance(plain, str) else "?"), sc, mod))
    return [t for k, t, _ in out if k == "down"]


@unittest.skipUnless(sys.platform == "win32", "needs Windows keyboard layout DLLs")
class LayoutTest(unittest.TestCase):
    def layout(self, dll):
        import kbd_layout
        try:
            return kbd_layout.load_layout(dll)
        except OSError as e:
            self.skipTest("%s: %s" % (dll, e))

    def check_layout(self, dll):
        table = self.layout(dll)
        r = KeyReader()
        seen = {}
        for sc, chars in table.items():
            if sc in (0x37, 0x4a, 0x4e):              # keypad * - +: tested separately
                continue
            for shift in (False, True):
                c = chars[1] if shift else chars[0]
                if not isinstance(c, str):
                    continue
                got = press(r, sc, chars, shift)
                self.assertEqual(got, [char_trigger(c)], (dll, hex(sc), shift, c))
                seen.setdefault(c, (sc, shift))
        for c in SYMBOLS:
            self.assertIn(c, seen, (dll, c))
        return table, seen

    def test_us(self):
        table, seen = self.check_layout("kbdus.dll")
        self.assertEqual(seen["^"], (0x07, True))           # US: ^ is Shift+6
        self.assertEqual(seen[">"], (0x34, True))

    def test_jis(self):
        table, seen = self.check_layout("kbd106.dll")
        self.assertEqual(seen["^"], (0x0d, False))          # JIS: ^ is a key of its own, without Shift
        self.assertEqual(seen["*"], (0x28, True))           # JIS: * is Shift+:
        self.assertEqual(seen["@"], (0x1a, False))
        # Mapping keys by US rules would get these keys wrong on JIS
        wrong = []
        for c in "^*@:+\"(":
            sc, shift = seen[c]
            plain = table[sc][0]
            old = fallback_char(sdl_keycode(plain), pygame.KMOD_LSHIFT if shift else 0)
            if old != c:
                wrong.append(c)
        self.assertTrue(set("*+\"(") <= set(wrong), wrong)

    def test_symbols_reach_commands(self):
        """Through the bindings: with Original keys, JIS > < ^ / ? , . are the original commands; with Modern keys
        / , . are aliases (> < ^ ? are not bound)."""
        table, seen = self.check_layout("kbd106.dll")
        o = Bindings({"preset": "original"})
        m = Bindings({"preset": "modern"})
        want = {">": "down_stairs", "<": "up_stairs", "^": "trap_id", "/": "whatis",
                "?": "help_orig", ",": "pickup", ".": "rest"}
        r = KeyReader()
        for c, fid in want.items():
            sc, shift = seen[c]
            trig = press(r, sc, table[sc], shift)[0]
            self.assertEqual(o.command(trig), (fid, None), c)
            if c in ",.":               # Modern keys: "what is this" has no default key (including the alias /)
                self.assertEqual(m.command(trig), (fid, None), c)
            else:                       # Modern keys have no symbol aliases that need Shift (> < ^ ?)
                self.assertIsNone(m.command(trig), c)
            self.assertEqual(o.keys_of(fid), c)


class ReaderTest(unittest.TestCase):
    def test_keypad_eats_text(self):
        r = KeyReader()
        out = r.feed(keydown(pygame.K_KP8, 0x48))
        out += r.feed(textinput("8"))                      # with NumLock on the system also sends an '8'
        self.assertEqual([t for _, t, _ in out], ["kp8"])
        self.assertEqual(raw_char("kp8"), "8")              # in choice modes (typing a name, ...) it is the digit

    def test_repeat_text_dropped(self):
        r = KeyReader()
        out = r.feed(keydown(ord("w"), 0x11))
        out += r.feed(textinput("w"))
        out += r.feed(textinput("w"))                      # held: text from system key repeat
        out += r.feed(textinput("w"))
        out += r.feed(keyup(ord("w"), 0x11))
        self.assertEqual(out, [("down", "w", 0x11), ("up", "w", 0x11)])

    def test_ctrl_letter_and_named(self):
        r = KeyReader()
        self.assertEqual(r.feed(keydown(ord("p"), 0x19, pygame.KMOD_LCTRL)), [("down", "ctrl+p", 0x19)])
        self.assertEqual(raw_char("ctrl+p"), "\x10")
        self.assertEqual(r.feed(keydown(pygame.K_UP, 0x48, pygame.KMOD_LSHIFT)),
                         [("down", "shift+up", 0x48)])
        self.assertEqual(r.feed(keydown(pygame.K_RETURN, 0x1c, pygame.KMOD_LALT)),
                         [("down", "alt+enter", 0x1c)])

    def test_altgr_is_text(self):
        r = KeyReader()
        out = r.feed(keydown(ord("q"), 0x10, pygame.KMOD_RALT | pygame.KMOD_LCTRL))
        out += r.feed(textinput("@"))                      # German layout AltGr+Q = @
        self.assertEqual([t for _, t, _ in out], ["@"])

    def test_dead_key(self):
        r = KeyReader()
        out = r.feed(keydown(0x40000000, 0x29))            # German ^ is a dead key: pressing it gives no character
        out += r.feed(keydown(ord(" "), 0x39))
        out += r.feed(textinput("^"))                      # space after it gives the ^
        self.assertEqual([t for _, t, _ in out], ["^"])

    def test_ime_composing_fallback(self):
        r = KeyReader()
        out = r.feed(keydown(ord("s"), 0x1f))
        out += r.feed(pygame.event.Event(pygame.TEXTEDITING, text="s", start=0, length=1))
        self.assertEqual([t for _, t, _ in out], ["s"])     # the IME was not disabled: fall back to the key code, nothing swallowed
        self.assertTrue(r.ime_composing)


if __name__ == "__main__":
    unittest.main()
