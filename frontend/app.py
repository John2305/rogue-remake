"""Window and event loop. The canvas is a fixed 1280x720 (layout.py), scaled up by the largest integer factor the
screen allows (nearest neighbour: no blurring, no stretching).

- Keys come from the system's text-input events (whatever is printed on the key cap, keys.py). Chinese /
  Japanese input methods are disabled for the game window (Windows: ImmAssociateContext(window, NULL), again
  every time the window regains focus), so an IME never swallows game keys.
- System key repeat is not used; what holding a direction key means is decided by Session.key_down / key_up /
  tick (hold to run).
- Mouse: button down -> Session.click (canvas coordinates), motion -> Session.motion, button up ->
  Session.release (dragging the map / minimap), wheel -> Session.wheel.
- Alt+Enter toggles fullscreen / windowed (fullscreen scales the canvas by an integer factor and centres it on
  black). "Fullscreen" is a borderless window covering the desktop rather than exclusive fullscreen, so the IME
  candidate window is never hidden.
- IME: SDL_IME_SHOW_UI=1 is set before pygame.init() so the IME draws its own candidate window and
  composition. While a text box is open, pygame.key.set_text_input_rect() puts the candidate window right
  below the cursor (converted to window coordinates at the current scale); uncommitted TEXTEDITING text is
  handed to the Session (ime_preedit) and drawn at the cursor (underlined, accent colour).
"""

from __future__ import annotations

import argparse
import os
import sys
import time


def _dpi_aware() -> None:
    """On Windows, declare that we work in physical pixels; otherwise system scaling (e.g. 150%) stretches the
    window a second time and blurs it."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def disable_ime(pygame) -> None:
    """Detach the game window from its input-method context: Chinese / Japanese IMEs do not compose in this
    window, and the keyboard produces characters straight from the layout. Affects only this window, not the
    system settings, and ends when the window closes."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = pygame.display.get_wm_info().get("window")
        if not hwnd:
            return
        imm = ctypes.WinDLL("imm32")
        imm.ImmAssociateContext.restype = ctypes.c_void_p
        imm.ImmAssociateContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        imm.ImmAssociateContext(hwnd, None)
    except Exception:
        pass


def enable_ime(pygame) -> None:
    """While a text box is open: re-attach the window to the default input-method context (Chinese / Japanese
    IMEs can compose)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = pygame.display.get_wm_info().get("window")
        if not hwnd:
            return
        imm = ctypes.WinDLL("imm32")
        imm.ImmAssociateContextEx.restype = ctypes.c_int
        imm.ImmAssociateContextEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        IACE_DEFAULT = 0x0010
        imm.ImmAssociateContextEx(hwnd, None, IACE_DEFAULT)
    except Exception:
        pass


def choose_scale(desk_w: int, desk_h: int, w: int, h: int) -> int:
    """The largest integer factor that fits (the 1280x720 canvas is 16:9, so 4K gets 3x and 1440p 2x, filling the
    screen exactly; 1080p gets 1x). When the scaled window plus its title bar does not fit, open_window uses a
    borderless window covering the screen instead."""
    return max(1, min(desk_w // w, desk_h // h))


# Used when the language packs cannot be loaded.
CRASH_TEXT = ("ROGUE ran into a problem",
              "Something went wrong and the game has to close. Sorry!\n\n"
              "The details were saved in this file:\n{path}\n\n"
              "If you can, please send this file to the author. Thank you!")


def write_crash_log(exc: BaseException) -> str | None:
    """Append an uncaught error to error.log in the user directory (%APPDATA%\\ROGUE\\error.log in the packaged
    build, userdata/error.log when running from source). Returns the file path, or None if even the log could
    not be written."""
    import traceback
    from .paths import error_log
    from .version import version_text
    path = error_log()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("==== %s  %s  Python %s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), version_text(),
                                                     sys.version.split()[0], sys.platform))
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            f.write("\n")
        return path
    except OSError:
        return None


def show_crash_dialog(path: str | None) -> None:
    """Show a short explanation (in the language from the settings; English if they cannot be read). Headless
    runs (SDL_VIDEODRIVER=dummy) only print it."""
    lang = "en"
    try:
        from .settings import Settings
        lang = Settings().language or "en"
    except Exception:
        pass
    title, body = CRASH_TEXT
    try:
        from .i18n import set_language, ui
        set_language(lang)
        title, body = ui("crash.title"), ui("crash.body")
    except Exception:
        pass
    text = body.format(path=path or "?")
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        print(title + "\n" + text, file=sys.stderr)
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)     # MB_ICONERROR
        return
    except Exception:
        pass
    try:
        import pygame
        pygame.display.message_box(title, text, message_type="error")
    except Exception:
        print(title + "\n" + text, file=sys.stderr)


def main(argv=None) -> int:
    """Entry point. An uncaught error does not just close the window: it is written to error.log in the user
    directory, a short explanation is shown, and then the game exits."""
    try:
        return _main(argv)
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as e:
        path = write_crash_log(e)
        show_crash_dialog(path)
        return 1


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m frontend", description="Rogue 5.4.4 pixel remake")
    ap.add_argument("--scale", type=int, default=0, help="scale factor (default: chosen from the screen size)")
    ap.add_argument("--load", metavar="FILE", help="load this save file directly")
    ap.add_argument("--seed", type=int, help="start a new game with this seed (ignored by the packaged build)")
    ap.add_argument("--saves", metavar="DIR",
                    help="save directory (default: saves/ when running from source, %%APPDATA%%/ROGUE/saves "
                         "in the packaged build)")
    ap.add_argument("--lang", choices=("en", "zh"), help="interface language (en English / zh Simplified Chinese)")
    ap.add_argument("--fullscreen", action="store_true", help="start in fullscreen (Alt+Enter toggles)")
    ap.add_argument("--watch", metavar="LOG", help="play back this game log right away")
    ap.add_argument("--watch-speed", type=float, metavar="X",
                    help="playback speed (0.25 / 0.5 / 1 / 2 / 4 / 8; default: the last one used)")
    ap.add_argument("--watch-clean", action="store_true",
                    help="hide the playback controls from the start (H or Esc brings them back)")
    args = ap.parse_args(argv)

    _dpi_aware()
    os.environ.setdefault("SDL_IME_SHOW_UI", "1")      # must be set before pygame.init(): the IME draws its own candidates
    import pygame
    from .render import Renderer, W, H
    from .saves import SaveStore
    from .session import Session
    from .settings import Settings
    from .scores import ScoreBoard
    from .keys import KeyReader
    from .paths import frozen

    pygame.init()
    settings = Settings()
    if args.lang:
        settings.language = args.lang
    desk = pygame.display.get_desktop_sizes()[0]
    scale = args.scale or choose_scale(desk[0], desk[1], W, H)
    state = {"full": bool(args.fullscreen), "window": None, "off": (0, 0), "scale": scale}

    def place(x: int, y: int) -> None:
        try:
            pygame.Window.from_display_module().position = (x, y)
        except Exception:
            pass

    def open_window():
        if state["full"]:
            # A borderless window covering the desktop (not exclusive FULLSCREEN, which can hide the IME
            # candidate window)
            fs = max(1, min(desk[0] // W, desk[1] // H))
            os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
            win = pygame.display.set_mode(desk, pygame.NOFRAME)
            place(0, 0)
            state["scale"] = fs
            state["off"] = ((desk[0] - W * fs) // 2, (desk[1] - H * fs) // 2)
        else:
            size = (W * scale, H * scale)
            flags = 0
            if size[0] >= desk[0] - 16 or size[1] >= desk[1] - 40:
                flags = pygame.NOFRAME          # no room for the window frame: use a borderless window
                pos = ((desk[0] - size[0]) // 2, max(0, (desk[1] - size[1]) // 2))
            else:
                pos = ((desk[0] - size[0]) // 2, max(0, (desk[1] - size[1]) // 2 - 20))
            os.environ["SDL_VIDEO_WINDOW_POS"] = "%d,%d" % pos
            win = pygame.display.set_mode(size, flags)
            place(*pos)
            state["scale"] = scale
            state["off"] = (0, 0)
        state["window"] = win
        pygame.display.set_caption("Rogue")
        pygame.key.start_text_input()       # we want text-input events (characters from the current layout)...
        disable_ime(pygame)                 # ...but no IME composition (enabled separately for text boxes)

    open_window()

    from .i18n import ui as ui_text
    from .gamelog import GameLogStore
    session = Session(SaveStore(args.saves) if args.saves else None, settings=settings,
                      scores=ScoreBoard(), gamelogs=GameLogStore())
    if hasattr(os, "startfile"):
        session.folder_opener = os.startfile    # "Open the game logs folder": open it in Explorer
    if args.watch:
        from .watch import SPEEDS
        if args.watch_speed in SPEEDS:
            settings.watch["speed"] = float(args.watch_speed)     # this run only (not written to the settings)
        if args.watch_clean:
            settings.watch["bar"] = False
        session.watch_open(os.path.abspath(args.watch), origin="cli")
    elif args.load:
        session.load(args.load)
    elif args.seed is not None and not frozen():     # the packaged build ignores --seed
        from core import Game
        session.start(Game(args.seed, session.options))

    renderer = Renderer()
    canvas = pygame.Surface((W, H))
    reader = KeyReader()

    ime_rect = {"r": None}

    def place_candidates() -> None:
        """Put the IME candidate window right below the cursor: the renderer stores the cursor's canvas position
        in session.ime_spot (x, bottom of the text, text height); convert it to window coordinates using the
        current scale and offset."""
        spot = getattr(session, "ime_spot", None)
        if not reader.ime_mode or spot is None:
            return
        s, (ox, oy) = state["scale"], state["off"]
        x, bottom, h = spot
        r = pygame.Rect(ox + x * s, oy + (bottom - h) * s, max(1, 8 * s), h * s)
        if r != ime_rect["r"]:
            ime_rect["r"] = r
            try:
                pygame.key.set_text_input_rect(r)
            except Exception:
                pass

    def sync_ime(force: bool = False) -> None:
        """Enable the IME only while a text box (the name box, the note box) is open, and disable it again as
        soon as it closes."""
        want = bool(session.wants_ime())
        if want == reader.ime_mode and not force:
            return
        reader.set_ime(want)
        session.ime_preedit = ""
        ime_rect["r"] = None
        if want:
            enable_ime(pygame)
            place_candidates()
        else:
            disable_ime(pygame)

    def to_canvas(pos):
        x = (pos[0] - state["off"][0]) // state["scale"]
        y = (pos[1] - state["off"][1]) // state["scale"]
        return x, y

    def mods_now(mod):
        out = set()
        if mod & pygame.KMOD_SHIFT:
            out.add("shift")
        if mod & pygame.KMOD_CTRL:
            out.add("ctrl")
        if mod & pygame.KMOD_ALT:
            out.add("alt")
        return out

    from .pacing import FramePacer
    pacer = FramePacer()                    # during animations / walking: one frame every 1/60 s on an exact schedule

    def redraw():
        renderer.draw(canvas, session)
        win = state["window"]
        s = state["scale"]
        if state["full"]:
            win.fill((0, 0, 0))
            win.blit(pygame.transform.scale(canvas, (W * s, H * s)), state["off"])
        else:
            pygame.transform.scale(canvas, (W * s, H * s), win)
        pygame.display.flip()

    def frame_paced() -> bool:
        """Frames must follow the frame clock: an animation is playing, or (with animations on) a direction key
        is held (walking, or waiting to start walking). With animations off this is as before (walking wakes up
        every 30 ms); the packaged build's self-test keeps using the plain loop."""
        if selftest is not None or session.want_exit:
            return False
        a = getattr(session, "anim", None)
        if a is not None and a.running():
            return True
        if session.cam.moving():                # the camera is panning between two targets
            return True
        if a is not None and a.marks:           # the small marks above heads (?, !) are still floating up
            return True
        return bool(session.hold.active() and session.anim_mode() != "off")

    from .music import MusicPlayer
    music = MusicPlayer()                   # background music (silent when there is no track or no audio device)
    redraw()
    from . import selftest as _selftest
    selftest = _selftest.load()                 # packaged build's self-test: only when ROGUE_SELFTEST is set (frontend/selftest.py)
    if selftest is not None:
        selftest.attach(renderer, canvas)
    while not session.want_exit:
        if selftest is not None:
            if selftest.step(session):
                break
            redraw()
        # While an animation plays or a direction key is held, draw one frame every 1/60 s on an exact schedule
        # (frontend/pacing.py: sleep until about 2 ms before, then spin until the deadline; events arriving
        # meanwhile are handled at once and shown at the next frame). Otherwise block waiting for events.
        paced = frame_paced()
        if paced:
            pacer.start(time.monotonic())
            to = pacer.timeout_ms(time.monotonic())
            ev = pygame.event.wait(to) if to > 0 else pygame.event.poll()
        else:
            pacer.stop()
            if session.busy() or selftest is not None:
                ev = pygame.event.wait(30)
            else:
                # Something on screen keeps moving (flames, light orbs, idle poses): sleep until its next frame,
                # otherwise block waiting for events
                amb = session.ambient_wait_ms(time.monotonic())
                ev = pygame.event.wait(amb) if amb is not None else pygame.event.wait()
        dirty = False
        batch = ([ev] if ev.type != pygame.NOEVENT else []) + pygame.event.get()
        for e in batch:
            now = time.monotonic()
            if e.type == pygame.QUIT:
                # Closing the window = the original receiving a hangup signal: autosave (save.c auto_save), then exit
                try:
                    path = session.on_close()
                    if path:
                        print(ui_text("end.autosaved", path=path))
                except OSError as err:              # exit even if it cannot be written (the original does not ask again either)
                    print("auto save failed: %s" % err)
                session.want_exit = True
            elif e.type in (pygame.KEYDOWN, pygame.KEYUP, pygame.TEXTINPUT, pygame.TEXTEDITING):
                if e.type == pygame.TEXTEDITING and e.text and not reader.ime_mode:
                    disable_ime(pygame)             # the IME is composing anyway: disable it again
                if e.type == pygame.TEXTEDITING:
                    dirty = True
                    if reader.ime_mode:             # uncommitted composition: drawn at the cursor
                        session.ime_preedit = e.text or ""
                elif e.type == pygame.TEXTINPUT and reader.ime_mode:
                    session.ime_preedit = ""
                for kind, trig, _sc in reader.feed(e):
                    if kind == "down":
                        if trig == "alt+enter":
                            state["full"] = not state["full"]
                            open_window()
                            sync_ime(force=True)
                        else:
                            session.key_down(trig, now)
                    else:
                        session.key_up(trig, now)
                    dirty = True
                    sync_ime()
            elif e.type == pygame.MOUSEBUTTONDOWN:
                if e.button in (4, 5):
                    continue                        # the wheel also sends MOUSEWHEEL events
                name = {1: "left", 2: "middle", 3: "right", 6: "x1", 7: "x2"}.get(e.button)
                if name:
                    x, y = to_canvas(e.pos)
                    session.click(x, y, name, mods_now(pygame.key.get_mods()))
                    dirty = True
                    sync_ime()
            elif e.type == pygame.MOUSEBUTTONUP:
                name = {1: "left", 2: "middle", 3: "right", 6: "x1", 7: "x2"}.get(e.button)
                if name:
                    x, y = to_canvas(e.pos)
                    dragged = session.drag is not None
                    session.release(x, y, name)         # ends dragging the map / minimap
                    dirty = dirty or dragged
            elif e.type == pygame.MOUSEMOTION:
                x, y = to_canvas(e.pos)
                old = session.hover
                drag = session.drag is not None
                session.motion(x, y, held=bool(e.buttons[0]))   # left button held = dragging
                dirty = dirty or session.hover != old or bool(session.ui) or drag
            elif e.type == pygame.MOUSEWHEEL:
                session.wheel(e.y)
                dirty = True
            elif e.type in (pygame.WINDOWFOCUSGAINED,):
                reader.reset()
                sync_ime(force=True)                # SDL re-enables the IME on focus: disable / enable as needed
                dirty = True
            elif e.type == pygame.WINDOWFOCUSLOST:
                reader.reset()
                session.cancel_holds()              # held direction and search keys count as released
            elif e.type in (pygame.WINDOWEXPOSED, pygame.WINDOWRESTORED, pygame.VIDEOEXPOSE):
                dirty = True
        if paced and frame_paced():
            # On the frame clock: draw nothing before this frame's deadline (events are already handled and show
            # up together at the deadline)
            if pacer.due(time.monotonic()):
                now = pacer.spin()
                if session.busy():
                    session.tick(now)
                session.ambient_due(now)                # ambient animations follow this frame's clock
                if not session.want_exit:
                    sync_ime()
                    redraw()
                    place_candidates()
                pacer.advance(time.monotonic())
        else:
            if session.busy():
                session.tick(time.monotonic())
                dirty = True                            # walking / resting progress and the stop message need a redraw
            if session.ambient_due(time.monotonic()):
                dirty = True                            # flames / light orbs / idle poses changed frame
            if dirty and not session.want_exit:
                sync_ime()
                redraw()
                place_candidates()
                if frame_paced():               # this started an animation / walk: the next frame is one frame later (never two in a row)
                    t = time.monotonic()
                    pacer.start(t)
                    pacer.advance(t)
        music.update(*session.music_state())   # fades in / out and volume (touches the mixer only when the state changes)
    pacer.stop()
    music.stop()
    pygame.quit()
    return 0
