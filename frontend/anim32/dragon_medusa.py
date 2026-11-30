# -*- coding: utf-8 -*-
"""Strips of the dragon and the medusa, plus early hero strips that later modules replace.

Heroes a1 (mace / two-handed sword / short bow, walking + attacking, and hero_zap: standing, raising the wand,
pointing it) and c3 (two-handed sword); the dragon in full (coiled, walking, two claws and a bite, breathing fire);
the medusa.
The images already include the lunge and the lift (the anchor stays put in every frame), so Frame.fwd / up are 0."""

from frontend.animdata import Frame, Seq

SHEETS32 = {}      # strip name -> (frame width, height, anchor x, anchor y)
SEQS32 = {}        # strip name -> Seq
UNITS32 = {"hero": {"shadow": "m", "big": False, "team": "hero"}, "c3": {"shadow": "m", "big": False, "team": "hero"},
           "D": {"shadow": "xl", "big": True}, "M": {"shadow": "l", "big": True}}

SHEETS32["hero_walk_mace"] = (44, 51, 17, 51)      # walking, 4-frame loop
SEQS32["hero_walk_mace"] = Seq((Frame(150, "hero_walk_mace:0"), Frame(150, "hero_walk_mace:1"), Frame(150, "hero_walk_mace:2"), Frame(150, "hero_walk_mace:3"),), loop=True, mirror=True)
SHEETS32["hero_walk_sword2h"] = (40, 57, 17, 57)      # walking, 4-frame loop
SEQS32["hero_walk_sword2h"] = Seq((Frame(150, "hero_walk_sword2h:0"), Frame(150, "hero_walk_sword2h:1"), Frame(150, "hero_walk_sword2h:2"), Frame(150, "hero_walk_sword2h:3"),), loop=True, mirror=True)
SHEETS32["hero_walk_bow"] = (32, 51, 17, 51)      # walking, 4-frame loop
SEQS32["hero_walk_bow"] = Seq((Frame(150, "hero_walk_bow:0"), Frame(150, "hero_walk_bow:1"), Frame(150, "hero_walk_bow:2"), Frame(150, "hero_walk_bow:3"),), loop=True, mirror=True)
SHEETS32["hero_attack_mace"] = (64, 57, 18, 57)      # mace: raised overhead and brought down
SEQS32["hero_attack_mace"] = Seq((Frame(90, "hero_attack_mace:0"), Frame(120, "hero_attack_mace:1"), Frame(60, "hero_attack_mace:2"), Frame(110, "hero_attack_mace:3"), Frame(90, "hero_attack_mace:4"),), hits=(3,), mirror=True)
SHEETS32["hero_attack_sword2h"] = (84, 70, 19, 70)      # two-handed sword: raised overhead with both hands, a longer wind-up, one vertical cut down into the floor
SEQS32["hero_attack_sword2h"] = Seq((Frame(110, "hero_attack_sword2h:0"), Frame(150, "hero_attack_sword2h:1"), Frame(60, "hero_attack_sword2h:2"), Frame(80, "hero_attack_sword2h:3"), Frame(110, "hero_attack_sword2h:4"), Frame(90, "hero_attack_sword2h:5"),), hits=(3,), mirror=True)
SHEETS32["hero_attack_bow"] = (95, 49, 16, 49)      # short bow: nock, draw, full draw, release (registered as shoot)
SEQS32["hero_attack_bow"] = Seq((Frame(110, "hero_attack_bow:0"), Frame(130, "hero_attack_bow:1"), Frame(160, "hero_attack_bow:2"), Frame(70, "hero_attack_bow:3"), Frame(120, "hero_attack_bow:4"),), hits=(4,), launch=3, mirror=True)
SHEETS32["hero_zap"] = (47, 49, 16, 49)      # wand: frame 0 standing with the wand, frame 1 raising it, frame 2 pointing it
SEQS32["hero_zap"] = Seq((Frame(90, "hero_zap:1"), Frame(150, "hero_zap:2"),), launch=1, mirror=True)
SHEETS32["c3_walk_sword2h"] = (44, 69, 15, 69)
SEQS32["c3_walk_sword2h"] = Seq((Frame(150, "c3_walk_sword2h:0"), Frame(150, "c3_walk_sword2h:1"), Frame(150, "c3_walk_sword2h:2"), Frame(150, "c3_walk_sword2h:3"),), loop=True, mirror=True)
SHEETS32["c3_attack_sword2h"] = (76, 71, 15, 71)
SEQS32["c3_attack_sword2h"] = Seq((Frame(100, "c3_attack_sword2h:0"), Frame(80, "c3_attack_sword2h:1"), Frame(150, "c3_attack_sword2h:2"), Frame(70, "c3_attack_sword2h:3"), Frame(100, "c3_attack_sword2h:4"), Frame(100, "c3_attack_sword2h:5"),), hits=(3,), mirror=True)
SHEETS32["D_coiled"] = (75, 72, 44, 72)      # breathing while coiled, loop
SEQS32["D_coiled"] = Seq((Frame(640, "D_coiled:0"), Frame(640, "D_coiled:1"),), loop=True, mirror=True)
SHEETS32["D_walk"] = (103, 70, 54, 70)      # walking, loop
SEQS32["D_walk"] = Seq((Frame(180, "D_walk:0"), Frame(180, "D_walk:1"), Frame(180, "D_walk:2"), Frame(180, "D_walk:3"),), loop=True, mirror=True)
SHEETS32["D_melee"] = (119, 72, 52, 72)      # two claws and a bite
SEQS32["D_melee"] = Seq((Frame(90, "D_melee:0"), Frame(80, "D_melee:1"), Frame(90, "D_melee:2"), Frame(80, "D_melee:3"), Frame(110, "D_melee:4"), Frame(110, "D_melee:5"),), hits=(1, 3, 5), mirror=True)
SHEETS32["D_fire"] = (163, 74, 52, 74)      # breathing fire (long)
SEQS32["D_fire"] = Seq((Frame(170, "D_fire:0"), Frame(220, "D_fire:1"), Frame(90, "D_fire:2"), Frame(90, "D_fire:3"), Frame(90, "D_fire:4"), Frame(160, "D_fire:5"),), hits=(3, 4), launch=2, long=True, mirror=True)
SHEETS32["M_attack"] = (83, 69, 19, 69)
SEQS32["M_attack"] = Seq((Frame(130, "M_attack:0"), Frame(110, "M_attack:1"), Frame(90, "M_attack:2"), Frame(130, "M_attack:3"),), hits=(1, 3), mirror=True)
SHEETS32["M_walk"] = (48, 67, 19, 67)
SEQS32["M_walk"] = Seq((Frame(170, "M_walk:0"), Frame(170, "M_walk:1"), Frame(170, "M_walk:2"), Frame(170, "M_walk:3"),), loop=True, mirror=True)
