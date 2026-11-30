Background music goes here (code: frontend/music.py).

- game.ogg: the track looped during play. It may also be .mp3 / .flac / .wav / .opus / .mod / .xm / .it / .s3m
  (any format pygame.mixer.music can play; with several files of that name the first in this order is used).
- It fades in when a game starts and fades out when leaving the game (title screen, end screen); volume and on / off
  are on the General settings page (on by default, volume 20%).
- With no track here, no sound device on the computer, or a file that cannot be played, the game stays silent and
  reports nothing.
- Changing tracks by level: MusicPlayer.track_for(level) is the hook for that (e.g. level_05.ogg, deep.ogg); for now
  the level is ignored.
- Nothing in this folder is generated; put files here by hand. The repository contains no music.
