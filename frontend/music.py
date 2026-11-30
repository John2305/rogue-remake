"""Background music (playback only).

Convention: tracks live in `frontend/assets/music/` (see the README.txt there):
- `game.<extension>`: the track looped during play (.ogg / .mp3 / .flac / .wav / .opus / .mod / .xm / .it / .s3m,
  whatever pygame.mixer.music can play; with several of the same name the first in this order is taken).
- With no track there, no sound device on the computer (the mixer cannot be opened), or a file that cannot be
  played, nothing plays and no error is raised.
- Changing tracks by level: `track_for(level)` is the hook for that (e.g. `level_05.ogg`, `deep.ogg`); for now the
  level is ignored and `game.*` is always used.

When it plays: fades in on entering a game (Session.mode == 'play'), fades out on leaving it (title screen, end
screen, ...); loops; volume and on / off are on the General settings page (`general.music`, `general.music_volume`,
on by default at 20%), and while the settings screen is open the values being edited are previewed. Frontend only:
not recorded, does not affect the game. Uses pygame's own `pygame.mixer.music` (streaming, little memory).
"""

from __future__ import annotations

import os

MUSIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "music")
EXTS = (".ogg", ".mp3", ".flac", ".wav", ".opus", ".mod", ".xm", ".it", ".s3m")
GAME_TRACK = "game"
FADE_MS = 1200            # fade in / out in milliseconds
DEFAULT_VOLUME = 20       # default volume (%), low


def find_track(directory: str, stem: str) -> str | None:
    for ext in EXTS:
        p = os.path.join(directory, stem + ext)
        if os.path.isfile(p):
            return p
    return None


class MusicPlayer:
    """Drives pygame.mixer.music by "should it play, at what volume". The mixer argument is for tests only (the same
    load / play / fadeout / stop / set_volume as pygame.mixer.music)."""

    def __init__(self, directory: str = MUSIC_DIR, mixer=None) -> None:
        self.dir = directory
        self._mixer = mixer
        self.current: str | None = None          # the file playing (or played before fading out)
        self.volume: int | None = None
        self.disabled = False                    # the mixer cannot be opened: never try again
        self.bad: set = set()                    # files that cannot be played: not retried

    def _music(self):
        if self._mixer is not None:
            return self._mixer
        if self.disabled:
            return None
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            return pygame.mixer.music
        except Exception:                        # no sound device, etc.: stay silent
            self.disabled = True
            return None

    def track_for(self, level: int | None = None) -> str | None:
        """Which track this level uses (hook for changing tracks by level). For now always game.* regardless of the
        level; None when there is none."""
        p = find_track(self.dir, GAME_TRACK)
        return None if p in self.bad else p

    def update(self, want: bool, volume: int = DEFAULT_VOLUME, level: int | None = None) -> None:
        """Called whenever the screen state may have changed (app.py's main loop). want = should play (in a game with
        music switched on)."""
        track = self.track_for(level) if want else None
        if track != self.current:
            m = self._music()
            if m is None:
                self.current = track
                return
            try:
                if self.current is not None:
                    m.fadeout(FADE_MS)
                if track is not None:
                    m.load(track)
                    m.play(loops=-1, fade_ms=FADE_MS)
                    self.volume = None
            except Exception:
                if track is not None:
                    self.bad.add(track)
                track = None
            self.current = track
        if self.current is not None and volume != self.volume:
            m = self._music()
            if m is not None:
                try:
                    m.set_volume(max(0, min(100, volume)) / 100.0)
                except Exception:
                    pass
            self.volume = volume

    def stop(self) -> None:
        if self.current is None:
            return
        m = self._music()
        if m is not None:
            try:
                m.stop()
            except Exception:
                pass
        self.current = None
