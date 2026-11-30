# -*- coding: utf-8 -*-
# Registered after dragon_medusa and monsters (see MODULES in frontend/anim32/__init__.py); same-named entries
# replace theirs.
"""Registration of the hero strips (every weapon of looks a1 / c3, throwing, zapping, the rust effect) and of newer
dragon, griffin, ice monster, phantom, jabberwock and aquator strips.

Hero strip names follow animdata.key_of, so no KEYS32 is needed:
  hero_walk[_weapon], hero_attack[_weapon], hero_throw[_item thrown], hero_zap; the same for c3_...
  Weapons: mace sword sword2h bow dagger spear dart shuriken arrow; **no weapon name = empty-handed**.
  hero_attack_bow shows shooting (register() registers it as shoot); launch = the release frame, after which the
  arrow is no longer drawn in the image.
  The variant of hero_throw_* = the kind of item thrown; hero_throw (no variant) = throwing anything else.
  launch = the release frame.
  The hero_zap strip has 3 frames (frame 0 standing with the wand); the Seq plays only frames 1 and 2.

Armor rust: the rust is drawn on the icons in the equipment bar / pack. On the hero there is only the effect of
being drenched: the strips hero_rusted and c3_rusted (3 frames without the hero, drawn over the hero's standing
frame). The "rust" / "rust2" / "rust3" frames in A_attack_contact's STATES32 = frames 0 / 1 / 2 of that effect
(TARGET_FX32). A_attack_contact is used only when the armor really got worse (message rust.weaker); otherwise
A_attack_touch.

Dragon: D_melee and D_fire replace the same-named strips (frame counts, milliseconds per frame, hit frames and
release frames are unchanged; only the frame sizes changed: wings spread and off the ground when breathing fire,
wings spread to threaten in melee). D_walk and D_coiled are not here.
Monsters: ice monster I, phantom P, jabberwock J, aquator A; griffin G redrawn (body 1.0, hovering, shadow flyl).
The only fliers (shadow fly / flyl) are bat B, kestrel K and griffin G.
The tier tables and function are unchanged (DMAX / HEAVY_AT / tiers() in frontend/tiers.py)."""

from frontend.animdata import Frame, Seq

SHEETS32 = {}      # strip -> (frame width, height, anchor x, anchor y)
SEQS32 = {}        # strip -> Seq
KEYS32 = {}        # (unit, action, variant) -> strip (not needed for heroes)
UNITS32 = {"hero": {"shadow": "m", "big": False, "team": "hero"}, "c3": {"shadow": "m", "big": False, "team": "hero"}}
STATES32 = {}      # strip -> the target's state per frame
CARRY32 = {}       # strip -> where the taken item is drawn in each frame
ALPHA32 = {}       # strip -> opacity (already drawn into the image)

# state in STATES32 -> effect drawn over the hero being attacked: (action name, frame). Look a1 uses hero_rusted, c3 uses c3_rusted
TARGET_FX32 = {"rust": ("rusted", 0), "rust2": ("rusted", 1), "rust3": ("rusted", 2)}

SHEETS32["hero_walk"] = (32, 51, 17, 51)      # empty-handed: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk"] = Seq((Frame(150, "hero_walk:0"), Frame(150, "hero_walk:1"), Frame(150, "hero_walk:2"), Frame(150, "hero_walk:3"),), loop=True, mirror=True)
SHEETS32["hero_attack"] = (54, 49, 16, 49)      # empty-handed: pulls back a fist and punches
SEQS32["hero_attack"] = Seq((Frame(70, "hero_attack:0"), Frame(50, "hero_attack:1"), Frame(90, "hero_attack:2"), Frame(80, "hero_attack:3"),), hits=(2,), mirror=True)
SHEETS32["hero_walk_mace"] = (44, 51, 17, 51)      # mace: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_mace"] = Seq((Frame(150, "hero_walk_mace:0"), Frame(150, "hero_walk_mace:1"), Frame(150, "hero_walk_mace:2"), Frame(150, "hero_walk_mace:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_mace"] = (64, 57, 18, 57)      # mace: raised overhead and brought down
SEQS32["hero_attack_mace"] = Seq((Frame(90, "hero_attack_mace:0"), Frame(120, "hero_attack_mace:1"), Frame(60, "hero_attack_mace:2"), Frame(110, "hero_attack_mace:3"), Frame(90, "hero_attack_mace:4"),), hits=(3,), mirror=True)
SHEETS32["hero_walk_sword"] = (40, 51, 17, 51)      # long sword: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_sword"] = Seq((Frame(150, "hero_walk_sword:0"), Frame(150, "hero_walk_sword:1"), Frame(150, "hero_walk_sword:2"), Frame(150, "hero_walk_sword:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_sword"] = (69, 62, 19, 61)      # long sword (one hand): a diagonal cut from behind the shoulder, quick in and out
SEQS32["hero_attack_sword"] = Seq((Frame(70, "hero_attack_sword:0"), Frame(90, "hero_attack_sword:1"), Frame(50, "hero_attack_sword:2"), Frame(100, "hero_attack_sword:3"), Frame(80, "hero_attack_sword:4"),), hits=(3,), mirror=True)
SHEETS32["hero_walk_sword2h"] = (40, 57, 17, 57)      # two-handed sword: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_sword2h"] = Seq((Frame(150, "hero_walk_sword2h:0"), Frame(150, "hero_walk_sword2h:1"), Frame(150, "hero_walk_sword2h:2"), Frame(150, "hero_walk_sword2h:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_sword2h"] = (84, 70, 19, 70)      # two-handed sword: raised overhead with both hands, a longer wind-up, one vertical cut down into the floor
SEQS32["hero_attack_sword2h"] = Seq((Frame(110, "hero_attack_sword2h:0"), Frame(150, "hero_attack_sword2h:1"), Frame(60, "hero_attack_sword2h:2"), Frame(80, "hero_attack_sword2h:3"), Frame(110, "hero_attack_sword2h:4"), Frame(90, "hero_attack_sword2h:5"),), hits=(3,), mirror=True)
SHEETS32["hero_walk_dagger"] = (39, 51, 17, 51)      # dagger: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_dagger"] = Seq((Frame(150, "hero_walk_dagger:0"), Frame(150, "hero_walk_dagger:1"), Frame(150, "hero_walk_dagger:2"), Frame(150, "hero_walk_dagger:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_dagger"] = (56, 49, 16, 49)      # dagger: pulls back and stabs
SEQS32["hero_attack_dagger"] = Seq((Frame(70, "hero_attack_dagger:0"), Frame(60, "hero_attack_dagger:1"), Frame(90, "hero_attack_dagger:2"), Frame(80, "hero_attack_dagger:3"),), hits=(2,), mirror=True)
SHEETS32["hero_walk_spear"] = (50, 51, 17, 51)      # spear: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_spear"] = Seq((Frame(150, "hero_walk_spear:0"), Frame(150, "hero_walk_spear:1"), Frame(150, "hero_walk_spear:2"), Frame(150, "hero_walk_spear:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_spear"] = (71, 49, 16, 49)      # spear (two hands): levelled, drawn back, thrust with both hands
SEQS32["hero_attack_spear"] = Seq((Frame(100, "hero_attack_spear:0"), Frame(60, "hero_attack_spear:1"), Frame(110, "hero_attack_spear:2"), Frame(90, "hero_attack_spear:3"),), hits=(2,), mirror=True)
SHEETS32["hero_walk_bow"] = (32, 51, 17, 51)      # short bow: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_bow"] = Seq((Frame(150, "hero_walk_bow:0"), Frame(150, "hero_walk_bow:1"), Frame(150, "hero_walk_bow:2"), Frame(150, "hero_walk_bow:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_bow"] = (43, 49, 16, 49)      # short bow: nock, draw, full draw, release
SEQS32["hero_attack_bow"] = Seq((Frame(110, "hero_attack_bow:0"), Frame(130, "hero_attack_bow:1"), Frame(160, "hero_attack_bow:2"), Frame(70, "hero_attack_bow:3"), Frame(120, "hero_attack_bow:4"),), hits=(4,), launch=3, mirror=True)
SHEETS32["hero_walk_dart"] = (38, 51, 17, 51)      # dart: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_dart"] = Seq((Frame(150, "hero_walk_dart:0"), Frame(150, "hero_walk_dart:1"), Frame(150, "hero_walk_dart:2"), Frame(150, "hero_walk_dart:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_dart"] = (56, 49, 16, 49)      # dart held in hand: a jab forward
SEQS32["hero_attack_dart"] = Seq((Frame(70, "hero_attack_dart:0"), Frame(60, "hero_attack_dart:1"), Frame(90, "hero_attack_dart:2"), Frame(80, "hero_attack_dart:3"),), hits=(2,), mirror=True)
SHEETS32["hero_walk_shuriken"] = (34, 51, 17, 51)      # shuriken: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_shuriken"] = Seq((Frame(150, "hero_walk_shuriken:0"), Frame(150, "hero_walk_shuriken:1"), Frame(150, "hero_walk_shuriken:2"), Frame(150, "hero_walk_shuriken:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_shuriken"] = (56, 49, 16, 49)      # shuriken held in hand: a sideways slash
SEQS32["hero_attack_shuriken"] = Seq((Frame(70, "hero_attack_shuriken:0"), Frame(50, "hero_attack_shuriken:1"), Frame(90, "hero_attack_shuriken:2"), Frame(80, "hero_attack_shuriken:3"),), hits=(2,), mirror=True)
SHEETS32["hero_walk_arrow"] = (42, 51, 17, 51)      # arrow: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["hero_walk_arrow"] = Seq((Frame(150, "hero_walk_arrow:0"), Frame(150, "hero_walk_arrow:1"), Frame(150, "hero_walk_arrow:2"), Frame(150, "hero_walk_arrow:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_arrow"] = (59, 49, 16, 49)      # arrow held in hand: a jab forward
SEQS32["hero_attack_arrow"] = Seq((Frame(70, "hero_attack_arrow:0"), Frame(60, "hero_attack_arrow:1"), Frame(90, "hero_attack_arrow:2"), Frame(80, "hero_attack_arrow:3"),), hits=(2,), mirror=True)
SHEETS32["hero_throw"] = (53, 49, 16, 49)      # throwing anything else (potions and such): wind-up, swing, release
SEQS32["hero_throw"] = Seq((Frame(100, "hero_throw:0"), Frame(70, "hero_throw:1"), Frame(80, "hero_throw:2"), Frame(100, "hero_throw:3"),), launch=2, mirror=True)
SHEETS32["hero_throw_dart"] = (56, 49, 19, 49)      # throwing a dart: wind-up, swing, release
SEQS32["hero_throw_dart"] = Seq((Frame(100, "hero_throw_dart:0"), Frame(70, "hero_throw_dart:1"), Frame(80, "hero_throw_dart:2"), Frame(100, "hero_throw_dart:3"),), launch=2, mirror=True)
SHEETS32["hero_throw_dagger"] = (56, 49, 19, 49)      # throwing a dagger: wind-up, swing, release
SEQS32["hero_throw_dagger"] = Seq((Frame(100, "hero_throw_dagger:0"), Frame(70, "hero_throw_dagger:1"), Frame(80, "hero_throw_dagger:2"), Frame(100, "hero_throw_dagger:3"),), launch=2, mirror=True)
SHEETS32["hero_throw_shuriken"] = (53, 49, 16, 49)      # throwing a shuriken: wind-up, swing, release
SEQS32["hero_throw_shuriken"] = Seq((Frame(100, "hero_throw_shuriken:0"), Frame(70, "hero_throw_shuriken:1"), Frame(80, "hero_throw_shuriken:2"), Frame(100, "hero_throw_shuriken:3"),), launch=2, mirror=True)
SHEETS32["hero_throw_spear"] = (70, 49, 25, 49)      # throwing a spear: over the shoulder, drawn back, hurled
SEQS32["hero_throw_spear"] = Seq((Frame(110, "hero_throw_spear:0"), Frame(90, "hero_throw_spear:1"), Frame(70, "hero_throw_spear:2"), Frame(100, "hero_throw_spear:3"),), launch=2, mirror=True)
SHEETS32["hero_throw_arrow"] = (63, 49, 26, 49)      # throwing an arrow: wind-up, swing, release
SEQS32["hero_throw_arrow"] = Seq((Frame(100, "hero_throw_arrow:0"), Frame(70, "hero_throw_arrow:1"), Frame(80, "hero_throw_arrow:2"), Frame(100, "hero_throw_arrow:3"),), launch=2, mirror=True)
SHEETS32["hero_zap"] = (47, 49, 16, 49)      # wand: frame 0 standing with the wand, frame 1 raising it, frame 2 pointing it (only the last two are played)
SEQS32["hero_zap"] = Seq((Frame(90, "hero_zap:1"), Frame(150, "hero_zap:2"),), launch=1, mirror=True)
SHEETS32["c3_walk"] = (36, 45, 15, 45)      # empty-handed: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk"] = Seq((Frame(150, "c3_walk:0"), Frame(150, "c3_walk:1"), Frame(150, "c3_walk:2"), Frame(150, "c3_walk:3"),), loop=True, mirror=True)
SHEETS32["c3_attack"] = (65, 39, 17, 39)      # empty-handed: rams forward with its whole body, the ball at the tip of its whisker swings ahead
SEQS32["c3_attack"] = Seq((Frame(80, "c3_attack:0"), Frame(50, "c3_attack:1"), Frame(100, "c3_attack:2"), Frame(90, "c3_attack:3"),), hits=(2,), mirror=True)
SHEETS32["c3_walk_mace"] = (46, 68, 15, 68)      # mace: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_mace"] = Seq((Frame(150, "c3_walk_mace:0"), Frame(150, "c3_walk_mace:1"), Frame(150, "c3_walk_mace:2"), Frame(150, "c3_walk_mace:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_mace"] = (74, 69, 23, 67)      # mace "meteor": swings around behind, one circle just over the head, smashes down
SEQS32["c3_attack_mace"] = Seq((Frame(90, "c3_attack_mace:0"), Frame(80, "c3_attack_mace:1"), Frame(80, "c3_attack_mace:2"), Frame(60, "c3_attack_mace:3"), Frame(110, "c3_attack_mace:4"), Frame(100, "c3_attack_mace:5"),), hits=(4,), mirror=True)
SHEETS32["c3_walk_sword"] = (43, 66, 15, 66)      # long sword: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_sword"] = Seq((Frame(150, "c3_walk_sword:0"), Frame(150, "c3_walk_sword:1"), Frame(150, "c3_walk_sword:2"), Frame(150, "c3_walk_sword:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_sword"] = (73, 60, 15, 60)      # long sword "whirl": steps back, then cuts across spinning like a windmill
SEQS32["c3_attack_sword"] = Seq((Frame(80, "c3_attack_sword:0"), Frame(60, "c3_attack_sword:1"), Frame(70, "c3_attack_sword:2"), Frame(70, "c3_attack_sword:3"), Frame(110, "c3_attack_sword:4"),), hits=(2,), mirror=True)
SHEETS32["c3_walk_sword2h"] = (44, 69, 15, 69)      # two-handed sword: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_sword2h"] = Seq((Frame(150, "c3_walk_sword2h:0"), Frame(150, "c3_walk_sword2h:1"), Frame(150, "c3_walk_sword2h:2"), Frame(150, "c3_walk_sword2h:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_sword2h"] = (76, 71, 15, 71)      # two-handed sword "guillotine": drifts slowly above the target's head, turns point down, hangs a moment, then drops straight down into the floor
SEQS32["c3_attack_sword2h"] = Seq((Frame(100, "c3_attack_sword2h:0"), Frame(80, "c3_attack_sword2h:1"), Frame(150, "c3_attack_sword2h:2"), Frame(70, "c3_attack_sword2h:3"), Frame(100, "c3_attack_sword2h:4"), Frame(100, "c3_attack_sword2h:5"),), hits=(3,), mirror=True)
SHEETS32["c3_walk_dagger"] = (43, 57, 15, 57)      # dagger: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_dagger"] = Seq((Frame(150, "c3_walk_dagger:0"), Frame(150, "c3_walk_dagger:1"), Frame(150, "c3_walk_dagger:2"), Frame(150, "c3_walk_dagger:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_dagger"] = (63, 49, 15, 49)      # dagger "double stab": straight in and out, twice
SEQS32["c3_attack_dagger"] = Seq((Frame(70, "c3_attack_dagger:0"), Frame(50, "c3_attack_dagger:1"), Frame(50, "c3_attack_dagger:2"), Frame(50, "c3_attack_dagger:3"), Frame(90, "c3_attack_dagger:4"),), hits=(1, 3), mirror=True)
SHEETS32["c3_walk_spear"] = (58, 55, 15, 55)      # spear: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_spear"] = Seq((Frame(150, "c3_walk_spear:0"), Frame(150, "c3_walk_spear:1"), Frame(150, "c3_walk_spear:2"), Frame(150, "c3_walk_spear:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_spear"] = (64, 64, 21, 64)      # spear "javelin": rises, point down, draws back, stabs down at an angle
SEQS32["c3_attack_spear"] = Seq((Frame(100, "c3_attack_spear:0"), Frame(90, "c3_attack_spear:1"), Frame(50, "c3_attack_spear:2"), Frame(110, "c3_attack_spear:3"), Frame(110, "c3_attack_spear:4"),), hits=(3,), mirror=True)
SHEETS32["c3_walk_bow"] = (42, 51, 15, 51)      # short bow: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_bow"] = Seq((Frame(150, "c3_walk_bow:0"), Frame(150, "c3_walk_bow:1"), Frame(150, "c3_walk_bow:2"), Frame(150, "c3_walk_bow:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_bow"] = (50, 43, 15, 43)      # short bow: bow and arrow float by themselves, the string draws itself and releases
SEQS32["c3_attack_bow"] = Seq((Frame(110, "c3_attack_bow:0"), Frame(130, "c3_attack_bow:1"), Frame(160, "c3_attack_bow:2"), Frame(70, "c3_attack_bow:3"), Frame(120, "c3_attack_bow:4"),), hits=(4,), launch=3, mirror=True)
SHEETS32["c3_walk_dart"] = (45, 55, 15, 55)      # dart: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_dart"] = Seq((Frame(150, "c3_walk_dart:0"), Frame(150, "c3_walk_dart:1"), Frame(150, "c3_walk_dart:2"), Frame(150, "c3_walk_dart:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_dart"] = (63, 48, 15, 48)      # dart floating alongside as a weapon: in and out twice
SEQS32["c3_attack_dart"] = Seq((Frame(70, "c3_attack_dart:0"), Frame(50, "c3_attack_dart:1"), Frame(50, "c3_attack_dart:2"), Frame(50, "c3_attack_dart:3"), Frame(90, "c3_attack_dart:4"),), hits=(1, 3), mirror=True)
SHEETS32["c3_walk_shuriken"] = (41, 49, 15, 49)      # shuriken: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_shuriken"] = Seq((Frame(150, "c3_walk_shuriken:0"), Frame(150, "c3_walk_shuriken:1"), Frame(150, "c3_walk_shuriken:2"), Frame(150, "c3_walk_shuriken:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_shuriken"] = (63, 41, 15, 41)      # shuriken floating alongside as a weapon: in and out twice
SEQS32["c3_attack_shuriken"] = Seq((Frame(70, "c3_attack_shuriken:0"), Frame(50, "c3_attack_shuriken:1"), Frame(50, "c3_attack_shuriken:2"), Frame(50, "c3_attack_shuriken:3"), Frame(90, "c3_attack_shuriken:4"),), hits=(1, 3), mirror=True)
SHEETS32["c3_walk_arrow"] = (47, 60, 15, 60)      # arrow: walk (stand, step, stand, other foot; frame 0 doubles as standing)
SEQS32["c3_walk_arrow"] = Seq((Frame(150, "c3_walk_arrow:0"), Frame(150, "c3_walk_arrow:1"), Frame(150, "c3_walk_arrow:2"), Frame(150, "c3_walk_arrow:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_arrow"] = (65, 52, 15, 52)      # arrow floating alongside as a weapon: in and out twice
SEQS32["c3_attack_arrow"] = Seq((Frame(70, "c3_attack_arrow:0"), Frame(50, "c3_attack_arrow:1"), Frame(50, "c3_attack_arrow:2"), Frame(50, "c3_attack_arrow:3"), Frame(90, "c3_attack_arrow:4"),), hits=(1, 3), mirror=True)
SHEETS32["c3_throw"] = (50, 46, 15, 46)      # throwing anything else: lifted by magic light, pulled back, flicked away
SEQS32["c3_throw"] = Seq((Frame(100, "c3_throw:0"), Frame(80, "c3_throw:1"), Frame(70, "c3_throw:2"), Frame(100, "c3_throw:3"),), launch=2, mirror=True)
SHEETS32["c3_throw_dart"] = (50, 46, 15, 46)      # throwing a dart: floats up, turns half a circle, shoots off by itself
SEQS32["c3_throw_dart"] = Seq((Frame(100, "c3_throw_dart:0"), Frame(80, "c3_throw_dart:1"), Frame(70, "c3_throw_dart:2"), Frame(100, "c3_throw_dart:3"),), launch=2, mirror=True)
SHEETS32["c3_throw_dagger"] = (50, 46, 15, 46)      # throwing a dagger: floats up, turns half a circle, shoots off by itself
SEQS32["c3_throw_dagger"] = Seq((Frame(100, "c3_throw_dagger:0"), Frame(80, "c3_throw_dagger:1"), Frame(70, "c3_throw_dagger:2"), Frame(100, "c3_throw_dagger:3"),), launch=2, mirror=True)
SHEETS32["c3_throw_shuriken"] = (50, 47, 15, 47)      # throwing a shuriken: floats up, turns half a circle, shoots off by itself
SEQS32["c3_throw_shuriken"] = Seq((Frame(100, "c3_throw_shuriken:0"), Frame(80, "c3_throw_shuriken:1"), Frame(70, "c3_throw_shuriken:2"), Frame(100, "c3_throw_shuriken:3"),), launch=2, mirror=True)
SHEETS32["c3_throw_spear"] = (56, 50, 15, 50)      # throwing a spear: rises, point forward, draws back, shoots off
SEQS32["c3_throw_spear"] = Seq((Frame(100, "c3_throw_spear:0"), Frame(90, "c3_throw_spear:1"), Frame(70, "c3_throw_spear:2"), Frame(100, "c3_throw_spear:3"),), launch=2, mirror=True)
SHEETS32["c3_throw_arrow"] = (50, 50, 15, 50)      # throwing an arrow: floats up, turns half a circle, shoots off by itself
SEQS32["c3_throw_arrow"] = Seq((Frame(100, "c3_throw_arrow:0"), Frame(80, "c3_throw_arrow:1"), Frame(70, "c3_throw_arrow:2"), Frame(100, "c3_throw_arrow:3"),), launch=2, mirror=True)
SHEETS32["c3_zap"] = (55, 59, 15, 59)      # wand: frame 0 standing with the wand, frame 1 raising it, frame 2 pointing it (only the last two are played)
SEQS32["c3_zap"] = Seq((Frame(90, "c3_zap:1"), Frame(150, "c3_zap:2"),), launch=1, mirror=True)

# The effect of the armor rusting (effect only, without the hero; drawn over the hero)
SHEETS32["hero_rusted"] = (44, 63, 23, 63)      # a1: rust flakes, rusty water spots, a small iron helmet icon above the head
SEQS32["hero_rusted"] = Seq((Frame(130, "hero_rusted:0"), Frame(110, "hero_rusted:1"), Frame(90, "hero_rusted:2"),), mirror=True)
SHEETS32["c3_rusted"] = (58, 54, 30, 54)      # c3: rust flakes, rusty water spots, a small iron helmet icon above the head
SEQS32["c3_rusted"] = Seq((Frame(130, "c3_rusted:0"), Frame(110, "c3_rusted:1"), Frame(90, "c3_rusted:2"),), mirror=True)

# Dragon: wings spread and off the ground when breathing fire, wings spread to threaten in melee (replaces D_melee, D_fire)
SHEETS32["D_melee"] = (133, 88, 66, 88)
SEQS32["D_melee"] = Seq((Frame(90, "D_melee:0"), Frame(80, "D_melee:1"), Frame(90, "D_melee:2"), Frame(80, "D_melee:3"), Frame(110, "D_melee:4"), Frame(110, "D_melee:5"),), hits=(1, 3, 5), mirror=True)
SHEETS32["D_fire"] = (177, 95, 66, 95)
SEQS32["D_fire"] = Seq((Frame(170, "D_fire:0"), Frame(220, "D_fire:1"), Frame(90, "D_fire:2"), Frame(90, "D_fire:3"), Frame(90, "D_fire:4"), Frame(160, "D_fire:5"),), hits=(3, 4), launch=2, long=True, mirror=True)

UNITS32["I"] = {"shadow": "m", "big": False}      # ice monster
UNITS32["A"] = {"shadow": "m", "big": False}      # aquator
UNITS32["P"] = {"shadow": "m", "big": False}      # phantom
UNITS32["G"] = {"shadow": "flyl", "big": True}      # griffin
UNITS32["J"] = {"shadow": "xl", "big": True}      # jabberwock

SHEETS32["I_idle"] = (37, 43, 19, 43)      # idle
SEQS32["I_idle"] = Seq((Frame(520, "I_idle:0"), Frame(520, "I_idle:1"), Frame(520, "I_idle:2"), Frame(520, "I_idle:3"),), loop=True, mirror=True)
KEYS32[("I", "idle", None)] = "I_idle"
SHEETS32["I_walk"] = (42, 43, 21, 43)      # walk
SEQS32["I_walk"] = Seq((Frame(170, "I_walk:0"), Frame(170, "I_walk:1"), Frame(170, "I_walk:2"), Frame(170, "I_walk:3"),), loop=True, mirror=True)
KEYS32[("I", "walk", None)] = "I_walk"
SHEETS32["I_attack_miss"] = (56, 45, 27, 45)      # attack, miss: an ice spike shoots out, sticks in the floor and shatters
SEQS32["I_attack_miss"] = Seq((Frame(140, "I_attack_miss:0"), Frame(60, "I_attack_miss:1"), Frame(120, "I_attack_miss:2"), Frame(110, "I_attack_miss:3"),), mirror=True)
KEYS32[("I", "attack", "miss")] = "I_attack_miss"
SHEETS32["I_attack_contact"] = (82, 52, 27, 52)      # attack, contact (no damage, no flash): gathers cold -> ice spike shoots out -> hits (hero turns icy blue, a ring of ice crystals bursts around) -> withdraws (half blue, ice shards, white mist)
SEQS32["I_attack_contact"] = Seq((Frame(140, "I_attack_contact:0"), Frame(60, "I_attack_contact:1"), Frame(130, "I_attack_contact:2"), Frame(100, "I_attack_contact:3"),), mirror=True)
KEYS32[("I", "attack", "contact")] = "I_attack_contact"
STATES32["I_attack_contact"] = ('', '', 'ice', 'ice2')
SHEETS32["A_idle"] = (35, 40, 22, 40)      # idle
SEQS32["A_idle"] = Seq((Frame(520, "A_idle:0"), Frame(520, "A_idle:1"),), loop=True, mirror=True)
KEYS32[("A", "idle", None)] = "A_idle"
SHEETS32["A_walk"] = (42, 40, 23, 40)      # walk
SEQS32["A_walk"] = Seq((Frame(170, "A_walk:0"), Frame(170, "A_walk:1"), Frame(170, "A_walk:2"), Frame(170, "A_walk:3"),), loop=True, mirror=True)
KEYS32[("A", "walk", None)] = "A_walk"
SHEETS32["A_attack_miss"] = (55, 45, 24, 45)      # attack, miss: the wave crashes down just short onto the floor, splashing
SEQS32["A_attack_miss"] = Seq((Frame(130, "A_attack_miss:0"), Frame(70, "A_attack_miss:1"), Frame(120, "A_attack_miss:2"), Frame(110, "A_attack_miss:3"),), mirror=True)
KEYS32[("A", "attack", "miss")] = "A_attack_miss"
SHEETS32["A_attack_contact"] = (68, 45, 24, 45)      # attack, contact (no damage, no flash): wave leans back -> crashes forward -> drenches the target (rust flakes fly, the small helmet above the head rusts through; no flash) -> water runs down -> withdraws
SEQS32["A_attack_contact"] = Seq((Frame(130, "A_attack_contact:0"), Frame(70, "A_attack_contact:1"), Frame(130, "A_attack_contact:2"), Frame(110, "A_attack_contact:3"), Frame(90, "A_attack_contact:4"),), mirror=True)
KEYS32[("A", "attack", "contact")] = "A_attack_contact"
STATES32["A_attack_contact"] = ('', '', 'rust', 'rust2', 'rust3')
SHEETS32["A_attack_touch"] = (68, 45, 24, 45)      # attack, touched but nothing happened: drenched, but the armor is fine (no armor / leather / protected): the water just runs off
SEQS32["A_attack_touch"] = Seq((Frame(130, "A_attack_touch:0"), Frame(70, "A_attack_touch:1"), Frame(130, "A_attack_touch:2"), Frame(110, "A_attack_touch:3"), Frame(90, "A_attack_touch:4"),), mirror=True)
KEYS32[("A", "attack", "touch")] = "A_attack_touch"
STATES32["A_attack_touch"] = ('', '', 'touch', '', '')
SHEETS32["P_idle"] = (26, 54, 13, 54)      # idle
SEQS32["P_idle"] = Seq((Frame(260, "P_idle:0"), Frame(260, "P_idle:1"), Frame(260, "P_idle:2"), Frame(260, "P_idle:3"),), loop=True, mirror=True)
KEYS32[("P", "idle", None)] = "P_idle"
ALPHA32["P_idle"] = 0.76
SHEETS32["P_walk"] = (27, 54, 13, 54)      # walk
SEQS32["P_walk"] = Seq((Frame(170, "P_walk:0"), Frame(170, "P_walk:1"), Frame(170, "P_walk:2"), Frame(170, "P_walk:3"),), loop=True, mirror=True)
KEYS32[("P", "walk", None)] = "P_walk"
ALPHA32["P_walk"] = 0.76
SHEETS32["P_attack_miss"] = (47, 54, 18, 54)      # attack, miss: fades -> one hand turns solid and grabs at nothing -> the hand scatters into specks of light
SEQS32["P_attack_miss"] = Seq((Frame(120, "P_attack_miss:0"), Frame(80, "P_attack_miss:1"), Frame(110, "P_attack_miss:2"), Frame(110, "P_attack_miss:3"),), mirror=True)
KEYS32[("P", "attack", "miss")] = "P_attack_miss"
ALPHA32["P_attack_miss"] = 0.76
SHEETS32["P_attack_light"] = (60, 53, 18, 53)      # attack, light (normal): fades -> one hand turns solid and reaches -> fully solid, hits -> fades again
SEQS32["P_attack_light"] = Seq((Frame(120, "P_attack_light:0"), Frame(70, "P_attack_light:1"), Frame(110, "P_attack_light:2"), Frame(110, "P_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("P", "attack", "light")] = "P_attack_light"
ALPHA32["P_attack_light"] = 0.76
SHEETS32["G_idle"] = (73, 77, 49, 77)      # idle
SEQS32["G_idle"] = Seq((Frame(110, "G_idle:0"), Frame(110, "G_idle:1"), Frame(110, "G_idle:2"), Frame(110, "G_idle:3"),), loop=True, mirror=True)
KEYS32[("G", "idle", None)] = "G_idle"
SHEETS32["G_walk"] = (73, 77, 49, 77)      # walk
SEQS32["G_walk"] = Seq((Frame(110, "G_walk:0"), Frame(110, "G_walk:1"), Frame(110, "G_walk:2"), Frame(110, "G_walk:3"),), loop=True, mirror=True)
KEYS32[("G", "walk", None)] = "G_walk"
SHEETS32["G_attack_miss"] = (84, 82, 53, 82)      # attack, miss: dives just short, talons close on nothing in front of the hero, flaps back
SEQS32["G_attack_miss"] = Seq((Frame(130, "G_attack_miss:0"), Frame(70, "G_attack_miss:1"), Frame(110, "G_attack_miss:2"), Frame(110, "G_attack_miss:3"), Frame(90, "G_attack_miss:4"),), mirror=True)
KEYS32[("G", "attack", "miss")] = "G_attack_miss"
SHEETS32["G_attack_light"] = (92, 82, 53, 82)      # attack, light (normal): wings up, body gathers -> dives, talons strike -> pulls up -> steadies
SEQS32["G_attack_light"] = Seq((Frame(130, "G_attack_light:0"), Frame(110, "G_attack_light:1"), Frame(90, "G_attack_light:2"), Frame(90, "G_attack_light:3"),), hits=(1,), mirror=True)
KEYS32[("G", "attack", "light")] = "G_attack_light"
SHEETS32["G_attack_heavy"] = (101, 82, 53, 82)      # attack, heavy: talons strike, then the beak pecks right after (both count as hits)
SEQS32["G_attack_heavy"] = Seq((Frame(120, "G_attack_heavy:0"), Frame(90, "G_attack_heavy:1"), Frame(80, "G_attack_heavy:2"), Frame(110, "G_attack_heavy:3"), Frame(90, "G_attack_heavy:4"), Frame(90, "G_attack_heavy:5"),), hits=(1, 3), mirror=True)
KEYS32[("G", "attack", "heavy")] = "G_attack_heavy"
SHEETS32["J_idle"] = (98, 87, 61, 87)      # idle
SEQS32["J_idle"] = Seq((Frame(640, "J_idle:0"), Frame(640, "J_idle:1"),), loop=True, mirror=True)
KEYS32[("J", "idle", None)] = "J_idle"
SHEETS32["J_walk"] = (102, 86, 61, 86)      # walk
SEQS32["J_walk"] = Seq((Frame(180, "J_walk:0"), Frame(180, "J_walk:1"), Frame(180, "J_walk:2"), Frame(180, "J_walk:3"),), loop=True, mirror=True)
KEYS32[("J", "walk", None)] = "J_walk"
SHEETS32["J_attack_miss"] = (101, 87, 61, 87)      # attack, miss: front claws raised and brought down, out of reach, grabbing nothing
SEQS32["J_attack_miss"] = Seq((Frame(130, "J_attack_miss:0"), Frame(70, "J_attack_miss:1"), Frame(110, "J_attack_miss:2"), Frame(110, "J_attack_miss:3"),), mirror=True)
KEYS32[("J", "attack", "miss")] = "J_attack_miss"
SHEETS32["J_attack_light"] = (102, 87, 61, 87)      # attack, light (normal): front claws raised -> claw down -> drag across -> pulled back
SEQS32["J_attack_light"] = Seq((Frame(130, "J_attack_light:0"), Frame(110, "J_attack_light:1"), Frame(80, "J_attack_light:2"), Frame(100, "J_attack_light:3"),), hits=(1,), mirror=True)
KEYS32[("J", "attack", "light")] = "J_attack_light"
SHEETS32["J_attack_heavy"] = (109, 89, 63, 89)      # attack, heavy: neck back, jaws open -> neck swings over -> lunges and bites (holds longer) -> shakes while biting -> pulls back
SEQS32["J_attack_heavy"] = Seq((Frame(140, "J_attack_heavy:0"), Frame(60, "J_attack_heavy:1"), Frame(140, "J_attack_heavy:2"), Frame(70, "J_attack_heavy:3"), Frame(100, "J_attack_heavy:4"),), hits=(2,), mirror=True)
KEYS32[("J", "attack", "heavy")] = "J_attack_heavy"

# Fallback: (letter, "attack", None)
KEYS32[("I", "attack", None)] = "I_attack_contact"
KEYS32[("A", "attack", None)] = "A_attack_touch"
KEYS32[("P", "attack", None)] = "P_attack_light"
KEYS32[("G", "attack", None)] = "G_attack_light"
KEYS32[("J", "attack", None)] = "J_attack_light"
