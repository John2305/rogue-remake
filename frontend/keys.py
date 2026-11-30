"""pygame keyboard events -> "trigger" strings.

How triggers are written (the same in the settings file and the key settings screen):
- Keys that produce a character are written as that character, e.g. 'w', 'W', '?', '>'. The character comes from
  the system's text-input event (TEXTINPUT), so it is **what the key cap shows in the player's current keyboard
  layout** (US, Japanese JIS, German dead keys and so on all work). Space is written 'space'.
- Keys without a character are written by name: 'up' 'down' 'left' 'right' 'home' 'end' 'pageup' 'pagedown'
  'enter' 'esc' 'tab' 'backspace' 'delete' 'insert' 'f1'...'f12', keypad 'kp0'...'kp9' 'kp.' 'kp/' 'kp*' 'kp-' 'kp+'.
- Modifier prefixes: 'ctrl+', 'alt+', 'shift+' (always in the order ctrl, alt, shift). Ctrl / Alt with a letter use
  the lower-case letter ('ctrl+p', whether Shift is held or not); Shift with a character key has no prefix (Shift+w
  is 'W').
- Mouse: 'mouse:left' 'mouse:right' 'mouse:middle' 'mouse:x1' 'mouse:x2', optionally with modifier prefixes.

Chinese / Japanese IMEs: normally the IME is disabled in the game window (app.py detaches the window from the input
context with Windows' ImmAssociateContext, again whenever the window regains focus), so keys produce characters
straight from the layout. If an IME still composes (TEXTEDITING arrives), the key falls back to a key-code mapping
(KeyReader.fallback_char, US rules) and is not swallowed by the IME.
While a text box (the small name box, the note box) is open the IME is enabled (KeyReader.ime_mode): keys during
composition belong to the IME (no triggers), and the committed text is sent as a single trigger 'text:<text>'
(ordinary single-character keys as usual); the IME is disabled again as soon as the box closes.

Key auto-repeat is not used (app.py never calls set_repeat): TEXTINPUT produced by the system repeating a held key is
dropped; only the text after a real press (KEYDOWN) counts. What holding means is decided by the frontend itself
(bindings.HoldRunner).
"""

from __future__ import annotations

import pygame

SHIFTED_US = {
    "1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&", "8": "*", "9": "(",
    "0": ")", "-": "_", "=": "+", "[": "{", "]": "}", "\\": "|", ";": ":", "'": '"', ",": "<",
    ".": ">", "/": "?", "`": "~",
}

NAMED = {
    pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
    pygame.K_HOME: "home", pygame.K_END: "end", pygame.K_PAGEUP: "pageup",
    pygame.K_PAGEDOWN: "pagedown", pygame.K_RETURN: "enter", pygame.K_KP_ENTER: "enter",
    pygame.K_ESCAPE: "esc", pygame.K_TAB: "tab", pygame.K_BACKSPACE: "backspace",
    pygame.K_DELETE: "delete", pygame.K_INSERT: "insert",
}
for _i in range(1, 13):
    NAMED[getattr(pygame, "K_F%d" % _i)] = "f%d" % _i

# Keypad: handled on press (with NumLock on the system then also sends a digit TEXTINPUT, which must be eaten)
KEYPAD = {getattr(pygame, "K_KP%d" % _i): "kp%d" % _i for _i in range(10)}
KEYPAD.update({pygame.K_KP_PERIOD: "kp.", pygame.K_KP_DIVIDE: "kp/", pygame.K_KP_MULTIPLY: "kp*",
               pygame.K_KP_MINUS: "kp-", pygame.K_KP_PLUS: "kp+"})

MODIFIER_KEYS = {pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LALT,
                 pygame.K_RALT, pygame.K_LGUI, pygame.K_RGUI, pygame.K_CAPSLOCK, pygame.K_NUMLOCK,
                 pygame.K_MODE, pygame.K_SCROLLLOCK}

MOUSE_BUTTONS = {1: "left", 2: "middle", 3: "right", 6: "x1", 7: "x2"}


def mod_prefix(mod: int, shift: bool = True) -> str:
    p = ""
    if mod & pygame.KMOD_CTRL:
        p += "ctrl+"
    if mod & pygame.KMOD_ALT:
        p += "alt+"
    if shift and mod & pygame.KMOD_SHIFT:
        p += "shift+"
    return p


def is_altgr(mod: int) -> bool:
    """AltGr (the right Alt of European layouts) is reported as Ctrl+Alt on Windows; it produces an ordinary
    character, so wait for TEXTINPUT."""
    return bool(mod & pygame.KMOD_RALT) and bool(mod & pygame.KMOD_CTRL)


def fallback_char(key: int, mod: int) -> str:
    """Fallback when the IME could not be disabled and is composing: map by key code with US rules."""
    if not 32 <= key < 127:
        return ""
    c = chr(key)
    shift = bool(mod & pygame.KMOD_SHIFT)
    if "a" <= c <= "z":
        if shift != bool(mod & pygame.KMOD_CAPS):
            c = c.upper()
        return c
    return SHIFTED_US.get(c, c) if shift else c


def mouse_trigger(button: int, mod: int) -> str:
    name = MOUSE_BUTTONS.get(button)
    if name is None:
        return ""
    return mod_prefix(mod) + "mouse:" + name


def char_trigger(c: str) -> str:
    return "space" if c == " " else c


class KeyReader:
    """Turns KEYDOWN / TEXTINPUT / TEXTEDITING / KEYUP events into triggers. feed() returns a list of events, each
    ('down', trigger, scancode) or ('up', trigger, scancode). One physical key press gives exactly one 'down' (no
    repeat)."""

    def __init__(self) -> None:
        self._expect = None        # a KEYDOWN waiting for its TEXTINPUT: (key, mod, scancode)
        self._eat = False          # just handled a key that also produces text (keypad): eat the next TEXTINPUT
        self._down: dict[int, str] = {}     # scancode -> the trigger produced when pressed (reported on KEYUP)
        self.ime_composing = False          # a non-empty TEXTEDITING was received (the IME is composing)
        self.ime_mode = False               # a text box is open and the IME is enabled
        self._commit_t = -1.0               # when the IME last committed text (seconds)
        self.clock = None                   # function returning the time (replaceable in tests); None = time.monotonic

    def reset(self) -> None:
        self._expect = None
        self._eat = False
        self._down.clear()
        self.ime_composing = False

    def _now(self) -> float:
        import time
        return (self.clock or time.monotonic)()

    def set_ime(self, on: bool) -> None:
        """Enable / disable "IME mode" (app.py calls it when a text box opens / closes)."""
        if on != self.ime_mode:
            self.ime_mode = on
            self.ime_composing = False
            self._expect = None

    def feed(self, e) -> list:
        t = e.type
        if t == pygame.KEYDOWN:
            return self._keydown(e)
        if t == pygame.TEXTINPUT:
            return self._text(e.text)
        if t == pygame.TEXTEDITING:
            if self.ime_mode:
                # IME mode: keys during composition belong to the IME, not to the game
                self.ime_composing = bool(e.text)
                if e.text:
                    self._expect = None
                return []
            if e.text:
                self.ime_composing = True
                if self._expect is not None:            # the IME swallowed this key: map it by key code
                    key, mod, sc = self._expect
                    self._expect = None
                    c = fallback_char(key, mod)
                    if c:
                        return self._emit(char_trigger(c), sc)
            return []
        if t == pygame.KEYUP:
            sc = getattr(e, "scancode", None)
            trig = self._down.pop(sc, None)
            if self._expect is not None and self._expect[2] == sc:
                self._expect = None
            return [("up", trig, sc)] if trig else []
        return []

    def _emit(self, trig: str, sc) -> list:
        if sc is not None:
            self._down[sc] = trig
        return [("down", trig, sc)]

    def _keydown(self, e) -> list:
        key, mod = e.key, e.mod
        sc = getattr(e, "scancode", None)
        if getattr(e, "repeat", 0) or (sc is not None and sc in self._down):
            return []                                   # system repeat: not a new press
        self._eat = False
        if key in MODIFIER_KEYS:
            return []
        if self.ime_mode and self.ime_composing:
            return []                                   # the IME is composing: Enter, Backspace, arrows and so on belong to it
        if self.ime_mode and key in (pygame.K_RETURN, pygame.K_KP_ENTER) and \
                self._now() - self._commit_t < 0.15:
            return []                                   # the Enter that picks a candidate right after a commit is not "save"
        if key in NAMED:
            self._expect = None
            return self._emit(mod_prefix(mod) + NAMED[key], sc)
        if key in KEYPAD:
            self._expect = None
            self._eat = True
            return self._emit(mod_prefix(mod) + KEYPAD[key], sc)
        ctrl = bool(mod & pygame.KMOD_CTRL)
        alt = bool(mod & pygame.KMOD_ALT)
        if (ctrl or alt) and not is_altgr(mod):
            self._expect = None
            if not 32 < key < 127:
                return []
            c = chr(key).lower()
            p = ("ctrl+" if ctrl else "") + ("alt+" if alt else "")
            if not c.isalpha() and mod & pygame.KMOD_SHIFT:
                p += "shift+"
            return self._emit(p + c, sc)
        # Keys that produce a character: wait for the TEXTINPUT the system gives for the current layout (a dead key
        # may wait until the next key)
        self._expect = (key, mod, sc)
        return []

    def _text(self, text: str) -> list:
        if self._eat:
            self._eat = False
            return []
        if self.ime_mode:
            was_composing = self.ime_composing
            self.ime_composing = False
            clean = "".join(c for c in text if c != "\x7f" and ord(c) >= 32)
            if was_composing or self._expect is None:
                self._commit_t = self._now()
            else:
                self._commit_t = -1.0                   # an ordinary key: Enter works as usual afterwards
            if not clean:
                return []
            if self._expect is not None and len(clean) == 1:
                pass                                    # an ordinary key: as usual (with a scancode, so release gives an up)
            else:
                self._expect = None
                return [("down", "text:" + clean, None)]   # a string committed by the IME
        if self._expect is None:
            return []                                   # repeat, or text unrelated to a key press: dropped
        sc = self._expect[2]
        self._expect = None
        out = []
        for c in text:
            if c == "\x7f" or ord(c) < 32:
                continue
            out += self._emit(char_trigger(c), sc)
        return out


def raw_char(trig: str) -> str:
    """The key character a trigger stands for as is in a choice mode (choosing an item, yes / no, typing text, ...);
    '' when there is none."""
    if not trig or trig.startswith("mouse:") or "mouse:" in trig:
        return ""
    if len(trig) == 1:
        return trig
    if trig == "space":
        return " "
    simple = {"enter": "\r", "esc": "\x1b", "backspace": "\b", "tab": "\t", "delete": "\x7f",
              "kp.": ".", "kp/": "/", "kp*": "*", "kp-": "-", "kp+": "+"}
    if trig in simple:
        return simple[trig]
    if len(trig) == 3 and trig.startswith("kp") and trig[2].isdigit():
        return trig[2]
    if trig.startswith("ctrl+"):
        rest = trig[5:]
        if rest.startswith("shift+"):
            rest = rest[6:]
        if len(rest) == 1 and "a" <= rest <= "z":
            return chr(ord(rest) - 96)
    if trig.startswith("shift+"):
        return raw_char(trig[6:]) if trig[6:] in simple or trig[6:] == "space" else ""
    return ""


def trigger_label(trig: str) -> str:
    """The display name of a trigger (the language-independent part: the key name itself). The interface translates
    "Keypad", "Left mouse button" and so on through the language packs."""
    return trig
