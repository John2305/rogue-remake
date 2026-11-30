"""Frontend animations: the animation framework, plus monsters fading out with particles when defeated. Does not
depend on pygame (drawing is in render.py).

Frontend only: sends no keys, never reads truth(), uses none of the game's random numbers; the recording and the
turns are not affected.

Structure:
- What to play: derive() in frontend/animevents.py works out a list of events from the view() before and after a
  step, the step's messages and the keys sent.
- How each action plays: the frame sequences in frontend/animdata.py (Seq: each frame's image, milliseconds held,
  pixels of lunge, hit frames, release frame).
- build(): events -> clips on one timeline (Clip: start time, duration, which unit, which frame sequence, ...) plus
  the dissolving of defeated monsters (DeathFx, starting right after the white flash of the hit that killed them).
  Speed: normal 1, fast 0.5, divided again by the playback speed when watching; one action lasts at most 0.6 s
  (more for rare big scenes), anything longer is compressed as a whole; while holding to walk it is squeezed into
  one step's interval.
- Animator: play() installs a new timeline (fast-forwarding the previous one to its end first); tick(now) sets the
  time; skip() fast-forwards to the end (when the player presses a key or clicks); poses() / missiles() / bolts() /
  shake() / cam_drift() serve the renderer and the camera.

Defeated monsters dissolving:
- Positions come from the screen only: when the step's messages contain "you defeated X" (message id defeated), look
  for the monster letter that disappeared between the screens before and after the step (preferring a letter
  matching the name in the message; while hallucinating the names are scrambled, so the one nearest to @ is taken).
- With automatic --More-- confirmation (the default) it starts right away (after the white flash of the hit): the
  monster tile fades out in about 0.3 s while pixel particles in the tile's colours burst out, about half a second
  in all. With automatic confirmation off and the message stopped at a --More--, the tile stays in place (hold) and
  dissolves after everything has been confirmed; no other animation plays meanwhile (the map already shows the
  state after the step).
- The particles' directions and speeds come from this module's own random.Random (seeded by the cell position),
  unrelated to the game's random numbers.
"""

from __future__ import annotations

import math
import random

from . import animdata as AD
from . import lights as LT

CELL = 32                # Pose offsets are in 32-pixel cells
VANISH_MS = 320           # a monster fading out on the spot (a leprechaun that got nothing)
DEATH_HOLD_MS = 300       # after the hero's fall strip ends, hold this long before the timeline counts as over (then the last frame stays until the tombstone)
# Small marks popping up above heads: kind -> how long it stays (ms at normal speed). q = the small question mark of
# searching; found = the big yellow exclamation mark for a found secret door / hidden passage / trap; alert = the red
# exclamation mark above a monster that comes into view while the hero stands still
MARK_MS = {"q": 500, "found": 900, "alert": 900}
MARK_RISE_PX = {"q": 12, "found": 8, "alert": 8}     # how many pixels it floats up while fading (32 per cell)
Q_GAP_S = 0.17            # at least this long between two question marks (so repeated searches do not pile up)
Q_MAX = 3                 # at most this many question marks at once

# The 32-pixel strip registrations are merged into the tables here (once): timeline lengths depend on the registered
# frame sequences, so registering cannot wait until the first draw
from . import anim32 as _anim32  # noqa: E402

_anim32.load_all()

DURATION = 0.5            # total duration (seconds)
FADE = 0.3                # time for the monster tile to fade out
N_PARTICLES = 18
GRAVITY = 260.0           # pixels / s^2 (canvas pixels)

SCALES = {"normal": 1.0, "fast": 0.5}       # the "Animation speed" setting: normal / fast (off = not played)


def anim_mode(v) -> str:
    """Settings value -> 'normal' / 'fast' / 'off'. Older settings files store True / False (on -> normal, off -> off)."""
    if v is True or v is None:
        return "normal"
    if v is False:
        return "off"
    return v if v in ("normal", "fast", "off") else "normal"


class Particle:
    __slots__ = ("vx", "vy", "size", "life", "pick")

    def __init__(self, vx, vy, size, life, pick):
        self.vx, self.vy, self.size, self.life, self.pick = vx, vy, size, life, pick


class DeathFx:
    """One monster dissolving. cell = (y, x) screen cell; letter = the letter shown on screen at the time (which tile to draw).
    delay: how long after the first tick it starts (after the white flash of the hit); rate: playback speed (fast = 2)."""

    def __init__(self, cell, letter: str, hold: bool = False, delay: float = 0.0, rate: float = 1.0) -> None:
        self.cell = cell
        self.letter = letter
        self.hold = hold                  # manual --More-- confirmation: the tile stays until confirmed, then starts
        self.delay = max(0.0, delay)
        self.rate = rate if rate > 0 else 1.0
        self.t0 = None                    # start time (set at the first tick = that moment + delay)
        rng = random.Random(cell[0] * 131 + cell[1] * 7 + ord(letter))
        self.particles = []
        for _ in range(N_PARTICLES):
            ang = rng.uniform(0, 6.2832)
            sp = rng.uniform(30.0, 95.0)
            self.particles.append(Particle(math.cos(ang) * sp, math.sin(ang) * sp - 40.0,
                                           rng.choice((1, 1, 2)), rng.uniform(0.3, DURATION),
                                           rng.random()))

    def _t(self, now: float):
        if self.hold or self.t0 is None:
            return None
        return (now - self.t0) * self.rate

    def elapsed(self, now: float) -> float:
        t = self._t(now)
        return 0.0 if t is None else max(0.0, t)

    def done(self, now: float) -> bool:
        t = self._t(now)
        return t is not None and t >= DURATION

    def tile_alpha(self, now: float) -> int:
        """Opacity of the monster tile (0..255): 255 while held / not started, then linearly to 0 within FADE seconds."""
        t = self._t(now)
        if t is None or t <= 0:
            return 255
        return max(0, int(255 * (1.0 - t / FADE)))

    def particle_states(self, now: float):
        """[(dx, dy, size, alpha, pick)]: offset from the cell centre (canvas pixels), square size, opacity, 0..1 for picking a colour."""
        t = self._t(now)
        if t is None or t < 0:
            return []
        out = []
        for p in self.particles:
            if t >= p.life:
                continue
            dx = p.vx * t
            dy = p.vy * t + 0.5 * GRAVITY * t * t
            a = int(255 * (1.0 - t / p.life))
            out.append((dx, dy, p.size, a, p.pick))
        return out


# ================================================================ timeline
class Mark:
    """A small mark popping up above a head: kind (a key of MARK_MS), cell (whose head: that cell), hero (above the hero).
    Timed from the first tick after it is added and gone after dur seconds; not part of the timeline (not cleared
    when a key fast-forwards)."""

    __slots__ = ("kind", "cell", "hero", "t0", "dur")

    def __init__(self, kind, cell, hero, dur) -> None:
        self.kind, self.cell, self.hero, self.dur = kind, tuple(cell), hero, dur
        self.t0 = None

    def p(self, now: float) -> float:
        if self.t0 is None or self.dur <= 0:
            return 0.0
        return max(0.0, min(1.0, (now - self.t0) / self.dur))


class Clip:
    """One clip on the timeline. Times (start, dur) are seconds from the start of this timeline, already scaled and
    compressed. kind: move (slide from src to cell), act (play a frame sequence, facing target), hurt (white flash +
    shake; attacker is the attacking cell), missile (a projectile along path), bolt (the bolt interface), pan (camera
    pans from src to cell), shake (screen shake), fx (an effect drawn over the hero: data["name"] = action name,
    frames change by the seq's milliseconds; the hero's own image does not change).
    data["hold"] of an act clip: stop on the last frame when finished (the hero falling); data["seq_s"] = the part
    taken by the frame sequence itself (seconds), the rest of the clip stays on the last frame."""

    __slots__ = ("kind", "unit", "letter", "cell", "start", "dur", "seq", "src", "target", "path", "data")

    def __init__(self, kind, unit, letter, cell, start, dur, seq=None, src=None, target=None, path=None,
                 data=None) -> None:
        self.kind, self.unit, self.letter, self.cell = kind, unit, letter, cell
        self.start, self.dur, self.seq = start, dur, seq
        self.src, self.target, self.path = src, target, path
        self.data = data or {}

    @property
    def end(self) -> float:
        return self.start + self.dur

    def p(self, t: float) -> float:
        if self.dur <= 0:
            return 1.0 if t >= self.start else 0.0
        return max(0.0, min(1.0, (t - self.start) / self.dur))

    def __repr__(self) -> str:
        return "Clip(%s %s %s %.3f+%.3f)" % (self.kind, self.unit, self.cell, self.start, self.dur)


def _unit_key(who, cell):
    return "@" if who == "@" or who == "hero" else ("m", tuple(cell))


def build(events, scale: float = 1.0, cap_s: float | None = None, hero_steps: int = 0,
          fit_s: float | None = None, hero_unit: str = "hero", hero_weapon=None):
    """Events (the result of animevents.derive) -> (clips, dissolves [(cell, letter, start time)]). Times are seconds.

    scale: speed (normal 1, fast 0.5; divided again by the playback speed when watching). cap_s: an extra limit
    (one step's interval while holding to walk).
    fit_s: one step's interval while holding to walk: when the step is only walking, each slide lasts exactly this
    long (steady, without pauses).
    hero_steps: number of steps the hero has walked (the walk frame sequence alternates left and right foot).
    hero_unit / hero_weapon: which unit the hero's frame sequences are looked up under (animdata.hero_unit: the look's
    name, or the placeholder unit "hero") and the weapon in hand.
    One action lasts at most CAP_MS (extended to the longest + LONG_EXTRA_MS when there is a long action); anything
    longer is compressed as a whole."""
    clips: list = []
    deaths: list = []
    t = 0.0
    last_hit_end = {}                       # cell -> when the white flash of the hit on it ends (the dissolve follows)
    longest = 0.0
    hero_move_end = 0.0
    hero_cell_now = None
    fx_end = 0.0                            # effects on the hero play one after another, never two at once
    death_ev = None
    # The hero being hit: this look's hurt strip for the weapon in hand (frame 0 = the flash, frame 1 = recovering);
    # without one, just the white flash
    hero_hurt = AD.seq(hero_unit, "hurt", hero_weapon)
    if hero_hurt is None or not all(AD.sheet_ref(f.img) for f in hero_hurt.frames):
        hero_hurt = None

    def ms(v):
        return v / 1000.0

    def _hurt(clips_, victim, cell, at_t, attacker, shake):
        _hurt_clip(clips_, victim, cell, at_t, attacker, shake, hero_hurt if victim == "@" else None)

    moves_end = 0.0
    for e in events:
        k = e.kind
        if k != "mon_move":
            t = max(t, moves_end)               # what follows waits until all monster moves (played together) are over
        if k == "hero_move":
            dur = ms(AD.MOVE_MS)
            clips.append(Clip("move", "@", "@", e["dst"], 0.0, dur, AD.seq(hero_unit, "walk", hero_weapon), src=e["src"],
                              data={"phase": hero_steps % 2}))
            hero_move_end = max(hero_move_end, dur)
            t = max(t, dur)
            hero_cell_now = e["dst"]
        elif k == "pan":
            clips.append(Clip("pan", None, None, e["dst"], 0.0, ms(AD.PAN_MS), src=e["src"]))
        elif k == "mon_move":
            d = max(abs(e["dst"][0] - e["src"][0]), abs(e["dst"][1] - e["src"][1]))
            dur = ms(AD.MOVE2_MS if d >= 2 else AD.MOVE_MS)
            st = 0.0 if e.get("with_hero") else t
            clips.append(Clip("move", ("m", e["dst"]), e["letter"], e["dst"], st, dur,
                              AD.seq(e["letter"], "walk"), src=e["src"],
                              data={"trail": d >= 2 and e.get("fly", False),
                                    "phase": (e["dst"][0] + e["dst"][1]) % 2}))
            moves_end = max(moves_end, st + dur)
        elif k == "attack":
            who = hero_unit if e["by"] == "hero" else e["by"]
            is_hero = e["by"] == "hero"
            at = e["at"]
            if at is None or who is None:
                # The attacker cannot be seen (an invisible phantom, etc.): only the one being hit flashes
                if e["hit"] and e["target"] is not None:
                    _hurt(clips, e["victim"], e["target"], t, None, e.get("shake"))
                    last_hit_end[tuple(e["target"])] = t + _hurt_len()
                    t += _hurt_len()
                continue
            # The hero by the weapon in hand; monsters by tier / variant (miss, light, heavy, contact, touch,
            # special; frontend/tiers.py; monsters without that strip fall back to the one without a variant)
            var = e.get("variant") or e.get("tier")
            if not is_hero and var == "vanish":
                # A leprechaun that hit but got no gold (no message in the original): only show it fading out on
                # the spot, without the coins jumping over
                clips.append(Clip("fade", _unit_key(who, at), who, at, t, ms(VANISH_MS), data={"gone": True}))
                t += ms(VANISH_MS)
                continue
            sq = AD.seq(who, "attack", e.get("weapon") if is_hero else var)
            if sq is None:
                continue
            dur = ms(sq.total_ms)
            unit = _unit_key("hero" if is_hero else who, at)
            clips.append(Clip("act", unit, "@" if is_hero else who, at, t, dur, sq, target=e["target"],
                              data={"action": "attack", "gone": bool(e.get("gone")), "carry": e.get("carry")}))
            if sq.long:
                longest = max(longest, dur)
            # Contact attacks (aquator, ice monster, leprechaun, nymph) do no damage and no flash: the target's
            # reaction follows the state of each frame of the strip (animdata.STATES)
            if e["hit"] and e["target"] is not None and (is_hero or var not in ("contact", "touch")):
                for hm in sq.hit_ms():
                    _hurt(clips, e["victim"], e["target"], t + ms(hm), at, e.get("shake"))
                    last_hit_end[tuple(e["target"])] = t + ms(hm) + _hurt_len()
            t += dur
        elif k == "missile":
            sq = AD.seq(hero_unit, e.get("action", "throw"), e.get("weapon"))
            st = t
            launch = st
            if sq is not None:
                clips.append(Clip("act", "@", "@", e["src"], st, ms(sq.total_ms), sq, target=e["path"][-1],
                                  data={"action": e.get("action", "throw")}))
                launch = st + ms(sq.launch_ms())
            fly = ms(AD.FLY_CELL_MS) * len(e["path"])
            msq = AD.seq("missile", e.get("kind"))
            clips.append(Clip("missile", None, None, e["path"][-1], launch, fly, msq, src=e["src"], path=e["path"],
                              data={"item": e.get("item"), "type": e.get("type"), "shown": set(e.get("shown", ()))}))
            end = launch + fly
            if e.get("target") is not None and e.get("hit"):
                _hurt(clips, e.get("victim"), e["target"], end, e["src"], None)
                last_hit_end[tuple(e["target"])] = end + _hurt_len()
            t = max(end, st + (ms(sq.total_ms) if sq is not None else 0.0))
        elif k == "bolt":
            is_hero = e["by"] == "hero"
            who = hero_unit if is_hero else e["by"]
            sq = AD.seq(who, "zap" if is_hero else "fire")
            st = t
            launch = st
            if sq is not None and e["src"] is not None:
                clips.append(Clip("act", _unit_key("hero" if is_hero else who, e["src"]), "@" if is_hero else who, e["src"], st,
                                  ms(sq.total_ms), sq, target=e["path"][-1] if e["path"] else None,
                                  data={"action": "fire"}))
                launch = st + ms(sq.launch_ms())
                if sq.long:
                    longest = max(longest, ms(sq.total_ms))
            fly = ms(AD.BOLT_CELL_MS) * len(e["path"])
            clips.append(Clip("bolt", None, None, e["path"][-1] if e["path"] else e["src"], launch, fly,
                              AD.seq("bolt", e.get("name")), src=e["src"], path=e["path"],
                              data={"name": e.get("name")}))
            end = launch + fly
            if e.get("hit") and e["path"]:
                _hurt(clips, "@", e["path"][-1], end, e["src"], e.get("shake"))
                last_hit_end[tuple(e["path"][-1])] = end + _hurt_len()
            t = max(end, st + (ms(sq.total_ms) if sq is not None else 0.0))
        elif k == "light":
            # Wand of light (the schedule in frontend/lights.py): raise the wand -> point it -> the orb flies ->
            # flash on arrival -> the ring of light spreads
            plan = e["plan"]
            raise_s, point_s = ms(LT.LIGHT_RAISE_MS), ms(LT.LIGHT_POINT_MS)
            fly, bloom, spread = ms(plan["fly_ms"]), ms(LT.LIGHT_BLOOM_MS), ms(plan["spread_ms"])
            st = t
            s0 = st + raise_s + point_s + fly + bloom           # when the ring of light starts
            zq = AD.seq(hero_unit, "zap")
            if zq is not None and len(zq.frames) >= 2 and all(AD.sheet_ref(f.img) for f in zq.frames[:2]):
                zq = AD.Seq((AD.Frame(LT.LIGHT_RAISE_MS, zq.frames[0].img),
                             AD.Frame(LT.LIGHT_POINT_MS + plan["fly_ms"] + LT.LIGHT_BLOOM_MS + LT.LIGHT_HERO_RELAX_MS,
                                      zq.frames[1].img)), mirror=zq.mirror)
            if zq is not None and e["src"] is not None:
                face = e.get("facing", 1)
                clips.append(Clip("act", "@", "@", e["src"], st, ms(zq.total_ms), zq,
                                  target=(e["src"][0], e["src"][1] + (1 if face >= 0 else -1)),
                                  data={"action": "zap"}))
            data = {"plan": plan, "rect": tuple(e["rect"]), "pre": e.get("pre"), "was_lit": bool(e.get("was_lit")),
                    "s0": s0, "bloom": bloom}
            clips.append(Clip("orb", None, None, e["src"], st + raise_s + point_s, fly, data=data))
            clips.append(Clip("spread", None, None, e["src"], s0, spread, data=data))
            longest = max(longest, s0 + spread - st)
            t = s0 + spread
        elif k == "hero_act":
            # The hero's body actions (quaff, read, eat, ring on / off, armor on / off): the strips show the
            # empty-handed body, so the weapon is put away for this part and the pose with the weapon comes back
            # afterwards. Placeholder units (looks without 32-pixel strips) have none of these: nothing is played
            sq = AD.seq(hero_unit, e["action"])
            if sq is None or not all(AD.sheet_ref(f.img) for f in sq.frames):
                continue
            dur = ms(sq.total_ms)
            clips.append(Clip("act", "@", "@", tuple(e["cell"]), t, dur, sq, data={"action": e["action"]}))
            t += dur
            fx_end = max(fx_end, t)
        elif k == "hero_fx":
            # Effects drawn over the hero (the three dots of resting, the level-up halo, the dazed stars): they take
            # no time on the timeline, everything else is scheduled as usual
            sq = AD.seq(hero_unit, e["name"])
            if sq is None or not all(AD.sheet_ref(f.img) for f in sq.frames):
                continue
            st = max(t, fx_end)
            clips.append(Clip("fx", "@", "@", tuple(e["cell"]), st, ms(sq.total_ms), sq, data={"name": e["name"]}))
            fx_end = st + ms(sq.total_ms)
        elif k == "gaze":
            # The medusa's gaze: she plays the gaze action, and each frame of the strip gives the "dazed" effect on
            # the hero (animdata.STATES / TARGET_FX); no damage, no flash. If she cannot be found on screen, only
            # the hero's effect plays
            sq = AD.seq(e.get("by") or "M", "gaze") if e.get("at") is not None else None
            if sq is not None and all(AD.sheet_ref(f.img) for f in sq.frames) and e.get("target") is not None:
                st = max(t, fx_end)
                dur = ms(sq.total_ms)
                clips.append(Clip("act", ("m", tuple(e["at"])), e.get("by") or "M", tuple(e["at"]), st, dur, sq,
                                  target=tuple(e["target"]), data={"action": "gaze"}))
                t = st + dur
                fx_end = t
            elif e.get("target") is not None:
                dz = AD.seq(hero_unit, "dazed")
                if dz is not None and all(AD.sheet_ref(f.img) for f in dz.frames):
                    st = max(t, fx_end)
                    clips.append(Clip("fx", "@", "@", tuple(e["target"]), st, ms(dz.total_ms), dz,
                                      data={"name": "dazed"}))
                    fx_end = st + ms(dz.total_ms)
        elif k == "hero_death":
            death_ev = e
        elif k == "reveal":
            sq = AD.seq("X", "reveal", e.get("was"))
            if sq is None:
                continue
            dur = ms(sq.total_ms)
            clips.append(Clip("act", ("m", e["cell"]), e["letter"], e["cell"], t, dur, sq,
                              target=hero_cell_now, data={"action": "reveal", "was": e.get("was")}))
            if sq.long:
                longest = max(longest, dur)
            t += dur
        elif k == "death":
            c = tuple(e["cell"])
            deaths.append((c, e["letter"], last_hit_end.get(c, t)))
    # ---- the same monster first hit (in its old cell), then moving: the hurt clip joins the moving unit (not drawn twice)
    for mv in [c for c in clips if c.kind == "move" and c.unit != "@"]:
        old_key = ("m", tuple(mv.src))
        for c in clips:
            if c is not mv and c.unit == old_key and c.start <= mv.start + 1e-9:
                c.unit, c.cell = mv.unit, mv.cell
                if c.letter is None:
                    c.letter = mv.letter
    # ---- holding to walk and the step is only walking (the hero and monsters moving at the same time, nothing else):
    #      each slide fills exactly one step's interval and the next follows without a pause (fit_s = one step's
    #      interval; independent of normal / fast, the speed comes from the walking rate)
    if fit_s is not None and fit_s > 0 and clips and not deaths and death_ev is None and \
            all(c.kind == "move" and c.start == 0.0 for c in clips):
        for c in clips:
            c.dur = fit_s
        return clips, deaths
    if death_ev is not None:
        # The hero died: the last hit keeps only the flash (the fall follows directly, without "recovering")
        for c in clips:
            if c.kind == "hurt" and c.unit == "@" and c.seq is not None and len(c.seq.frames) > 1:
                c.dur = ms(c.seq.frames[0].ms)
                c.seq = AD.Seq(c.seq.frames[:1], mirror=c.seq.mirror)
    # ---- compression: one action lasts at most CAP_MS (more with long actions); squeezed into one step's interval
    #      while holding to walk. Effects on the hero (fx) do not count: they block nothing and a key still
    #      fast-forwards at once
    total = max([c.end for c in clips if c.kind != "fx"] + [d[2] for d in deaths] + [0.0])
    allowed = ms(AD.CAP_MS)
    if longest > 0:
        allowed = max(allowed, longest + ms(AD.LONG_EXTRA_MS))
    f = 1.0
    if total > allowed:
        f = allowed / total
    f *= scale
    if cap_s is not None and total * f > cap_s:
        f = cap_s / total if total > 0 else f
    if f != 1.0:
        for c in clips:
            c.start *= f
            c.dur *= f
        deaths = [(c, l, s * f) for c, l, s in deaths]
    if death_ev is not None:
        # The hero falling: after the step's other animations, not compressed above (only normal / fast and the
        # playback speed apply); when it ends it holds DEATH_HOLD_MS, then the last frame stays (Animator.held)
        # until the screen switches to the tombstone
        sq = AD.seq(hero_unit, "death")
        if sq is not None and all(AD.sheet_ref(fr.img) for fr in sq.frames):
            st = max([c.end for c in clips if c.kind != "fx"] + [0.0])
            seq_s = ms(sq.total_ms) * scale
            clips.append(Clip("act", "@", "@", tuple(death_ev["cell"]), st, seq_s + ms(DEATH_HOLD_MS) * scale, sq,
                              data={"action": "death", "hold": True, "seq_s": seq_s}))
    return clips, deaths


def _hurt_len() -> float:
    sq = AD.seq("*", "hurt")
    return (sq.total_ms if sq is not None else 70) / 1000.0


def _hurt_clip(clips, victim, cell, at_t, attacker, shake, sq=None) -> None:
    """The hurt clip: white flash + knockback + shake (as long as frame 0 of the sequence). sq = the hero's hurt strip
    (two frames: the pose during the flash, the pose while recovering); None = the generic flash."""
    if sq is None:
        sq = AD.seq("*", "hurt")
        dur = _hurt_len()
    else:
        dur = sq.total_ms / 1000.0
    unit = _unit_key("@" if victim == "@" else "m", cell)
    clips.append(Clip("hurt", unit, victim, tuple(cell), at_t, dur, sq, src=attacker))
    if shake is not None and victim == "@":
        clips.append(Clip("shake", None, None, tuple(cell), at_t, AD.SHAKE_MS[shake] / 1000.0,
                          data={"px": AD.SHAKE_PX[shake]}))


class Pose:
    """How a unit in an animation is drawn right now: letter (whose image), cell (its cell by the rules; the letter on
    screen there is not drawn), ox / oy (offset from cell, 32 pixels per cell), frame (animdata.Frame or None),
    flash (white flash 0..1), top (acting: drawn on top), trail (after-images: [(ox, oy, opacity)]), hide (whether the
    image in that screen cell is hidden), mirror (flipped horizontally), was (the character a xeroc showed before
    giving itself away)."""

    __slots__ = ("letter", "cell", "ox", "oy", "frame", "flash", "top", "trail", "hide", "mirror", "was", "face",
                 "tint", "fx", "carry", "alpha")

    def __init__(self, letter, cell) -> None:
        self.letter, self.cell = letter, cell
        self.ox = self.oy = 0.0
        self.frame = None
        self.flash = 0.0
        self.top = False
        self.trail = []
        self.hide = True
        self.mirror = False
        self.was = None
        self.face = 0                   # facing now (1 right / -1 left / 0 = no action decides it; the drawing side does)
        self.tint = None                # tinted as a whole ("ice" icy blue / "ice2" half blue: an ice monster touched the hero)
        self.fx = None                  # an effect drawn over it (action name, frame) (the armor rusting)
        self.carry = None               # the item taken in this frame (dx, dy, its pack line, fading or not)
        self.alpha = None               # fading as a whole (0..255; None = not fading): vanishing on the spot


def _unit_dir(a, b):
    """Direction from a to b (unit length: 1 straight, about 0.7 diagonal); (0, 0) for the same cell."""
    if a is None or b is None:
        return (0.0, 0.0)
    dy, dx = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dy, dx)
    if n == 0:
        return (0.0, 0.0)
    return (dy / n, dx / n)


class Animator:
    def __init__(self) -> None:
        self.fx: list[DeathFx] = []           # defeated monsters dissolving (with a start delay)
        self.clips: list[Clip] = []           # the clips of this timeline
        self.marks: list[Mark] = []           # small marks above heads (question / exclamation marks): timed separately, not part of the timeline
        self.held = None                      # a pose still held after the timeline ended (the last frame of the hero falling): Pose or None
        self.t0 = None                        # when the timeline started (set at the first tick after play)
        self.end = 0.0                        # length of the timeline (seconds)
        self.now = 0.0

    # ------------------------------------------------------------ state
    def t(self) -> float:
        """The current moment on the timeline (seconds); 0 before the first tick (right after play)."""
        if self.t0 is None:
            return 0.0
        return max(0.0, self.now - self.t0)

    def running(self) -> bool:
        """The timeline is still playing."""
        return bool(self.clips) and (self.t0 is None or self.now - self.t0 < self.end)

    def active(self) -> bool:
        """An animation is playing (or about to start): app.py calls tick() on time and redraws. One held at a
        --More-- does not count."""
        return self.running() or any(not f.hold for f in self.fx)

    def due(self, more_active: bool, decor: bool = True) -> bool:
        """Needs timed ticks: playing; or a held dissolve whose --More-- has been confirmed (the next tick starts it);
        or there are marks. decor=False: the small question marks of searching do not count (they are decoration only;
        both exclamation marks still count)."""
        marks = bool(self.marks) if decor else any(m.kind != "q" for m in self.marks)
        return self.running() or marks or \
            (bool(self.fx) and (any(not f.hold for f in self.fx) or not more_active))

    def dying(self) -> bool:
        """The hero's fall is playing (timing started, not finished). The first key press only fast-forwards to the
        last frame then."""
        return self.t0 is not None and self.running() and any(c.data.get("hold") for c in self.clips)

    # ------------------------------------------------------------ control
    def add(self, cell, letter: str, hold: bool, delay: float = 0.0, rate: float = 1.0) -> None:
        self.fx = [f for f in self.fx if f.cell != cell]
        self.fx.append(DeathFx(cell, letter, hold, delay, rate))

    def play(self, clips, deaths=(), hold: bool = False, rate: float = 1.0, t0: float | None = None) -> None:
        """Install a new timeline: the previous one is fast-forwarded to its end first (only held dissolves stay).
        t0: when the timeline starts (holding to walk: when this step "should" happen by the schedule, see
        HoldRunner.poll); None = at the next tick."""
        self.skip()
        self.held = None
        self.clips = list(clips)
        self.end = max([c.end for c in self.clips] + [0.0])
        self.t0 = t0 if self.clips else None
        for cell, letter, start in deaths:
            self.add(tuple(cell), letter, hold, start, rate)

    def release(self) -> None:
        """Every --More-- has been confirmed: held tiles start dissolving (timed from the next tick)."""
        for f in self.fx:
            if f.hold:
                f.hold = False
                f.t0 = None
                f.delay = 0.0

    def tick(self, now: float) -> None:
        self.now = now
        if self.clips and self.t0 is None:
            self.t0 = now
        if self.clips and now - self.t0 >= self.end:
            self._keep_held()
            self.clips = []
            self.t0 = None
        for f in self.fx:
            if not f.hold and f.t0 is None:
                f.t0 = now + f.delay
        self.fx = [f for f in self.fx if not f.done(now)]
        for m in self.marks:
            if m.t0 is None:
                m.t0 = now
        self.marks = [m for m in self.marks if now - m.t0 < m.dur]

    def _keep_held(self) -> None:
        """The timeline is over (finished / fast-forwarded): if a clip stops on its last frame (the hero falling), keep
        that last frame."""
        for c in self.clips:
            if c.kind == "act" and c.data.get("hold") and c.seq is not None and c.seq.frames:
                p = Pose(c.letter, c.cell)
                p.frame = c.seq.frames[-1]
                p.top = True
                self.held = p

    def skip(self) -> None:
        """A key / mouse click: what is playing ends at once (dissolves held at a --More-- stay held; marks above heads
        disappear on their own as usual)."""
        self._keep_held()
        self.clips = []
        self.t0 = None
        self.end = 0.0
        self.fx = [f for f in self.fx if f.hold]

    def clear(self) -> None:
        self.fx = []
        self.clips = []
        self.marks = []
        self.held = None
        self.t0 = None
        self.end = 0.0

    def add_mark(self, kind: str, cell, hero: bool = True, rate: float = 1.0) -> bool:
        """Add a mark (kind: q / found / alert). Question marks are rate-limited: none is added while the previous one
        has not started timing, has been up for less than Q_GAP_S (scaled by playback speed), or Q_MAX are already
        shown, so repeated searches show one now and then instead of a pile.
        Only one exclamation mark of each kind per cell. Returns True when added."""
        rate = rate if rate > 0 else 1.0
        dur = MARK_MS.get(kind, 500) / 1000.0 / rate
        if kind == "q":
            qs = [m for m in self.marks if m.kind == "q"]
            if len(qs) >= Q_MAX or any(m.t0 is None or self.now - m.t0 < Q_GAP_S / rate for m in qs):
                return False
        else:
            self.marks = [m for m in self.marks if not (m.kind == kind and m.cell == tuple(cell))]
        self.marks.append(Mark(kind, cell, hero, dur))
        return True

    def mark_states(self) -> list:
        """How each mark is drawn right now: [(kind, cell, above the hero, pixels floated up, opacity 0..255)].
        Opaque for the first 40% of its time, then fading linearly while floating up at a steady speed."""
        out = []
        for m in self.marks:
            q = m.p(self.now)
            alpha = 255 if q <= 0.4 else int(255 * (1.0 - (q - 0.4) / 0.6))
            out.append((m.kind, m.cell, m.hero, int(round(MARK_RISE_PX.get(m.kind, 8) * q)), max(0, alpha)))
        return out

    # ------------------------------------------------------------ for the renderer / camera
    def poses(self) -> list:
        """How each unit in an animation is drawn right now (a list of Poses in drawing order: idle ones below, acting
        ones on top)."""
        if not self.clips:
            return [self.held] if self.held is not None else []
        t = self.t()
        units: dict = {}
        for c in self.clips:
            if c.unit is None or c.kind not in ("move", "act", "hurt", "fade"):
                continue
            units.setdefault(c.unit, []).append(c)
        out = []
        made = {}
        for key, cs in units.items():
            letter = next((c.letter for c in cs if c.letter), None)
            if letter is None:
                continue
            if any(c.kind in ("act", "fade") and c.data.get("gone") and t >= c.end for c in cs):
                continue                     # monsters that vanish after acting (leprechaun, nymph): not drawn once the action ends
            cell = cs[0].cell
            p = Pose(letter, cell)
            made[key] = p
            shown = False
            for c in cs:
                if c.kind == "move":
                    shown = True
                    q = c.p(t)
                    dy, dx = (c.src[0] - c.cell[0]) * (1 - q), (c.src[1] - c.cell[1]) * (1 - q)
                    p.oy += dy * CELL
                    p.ox += dx * CELL
                    if c.cell[1] != c.src[1]:
                        p.face = 1 if c.cell[1] > c.src[1] else -1
                    if c.data.get("trail") and 0 < q < 1:
                        for back, al in ((0.25, 110), (0.5, 60)):
                            q2 = max(0.0, q - back)
                            p.trail.append(((c.src[1] - c.cell[1]) * (1 - q2) * CELL,
                                            (c.src[0] - c.cell[0]) * (1 - q2) * CELL, al))
                    if c.seq is not None and c.start <= t < c.end:
                        # The walk sequence: one loop = two steps (left and right foot); this step continues in its own half
                        half = c.seq.total_ms / 2.0 if c.seq.loop else c.seq.total_ms
                        p.frame = c.seq.frame_at((c.data.get("phase", 0) + q) * half)
            for c in cs:
                if c.kind == "fade":
                    shown = True
                    if t >= c.start:
                        p.alpha = int(255 * (1.0 - c.p(t)))
            for c in cs:
                if c.kind == "act":
                    shown = True                 # drawn by the animation for the whole timeline (also in place before acting)
                    if c.data.get("was") is not None:
                        p.was = c.data["was"]
                    if c.start <= t < c.end:
                        span = c.data.get("seq_s") or c.dur
                        el = (t - c.start) / span * c.seq.total_ms if span > 0 else 0.0
                        if c.data.get("hold"):
                            el = min(el, c.seq.total_ms - 0.001)     # stop on the last frame when finished
                        f = c.seq.frame_at(el)
                        if f is not None:
                            p.frame = f
                            uy, ux = _unit_dir(c.cell, c.target)
                            p.ox += ux * f.fwd
                            p.oy += uy * f.fwd - f.up
                            p.top = True
                            if c.target is not None and c.target[1] != c.cell[1]:
                                p.face = 1 if c.target[1] > c.cell[1] else -1
                            if c.seq.mirror and c.target is not None and c.target[1] < c.cell[1]:
                                p.mirror = True
                    elif t < c.start and c.data.get("action") == "reveal":
                        p.frame = c.seq.frames[0] if c.seq.frames else None
            for c in cs:
                if c.kind == "hurt" and c.start <= t < c.end:
                    shown = True
                    el = (t - c.start) / c.dur * c.seq.total_ms if (c.seq and c.dur > 0) else 0.0
                    f = c.seq.frame_at(el) if c.seq else None
                    art = f is not None and AD.sheet_ref(f.img) is not None
                    if art:
                        p.frame = f                          # the hero's hurt strip: this frame's pose (weapon still in hand)
                    if not art or el < c.seq.frames[0].ms:
                        # The white flash (the generic version only has this; for the hero's strip = frame 0): flash +
                        # knockback + slight shake
                        p.flash = 1.0
                        push = f.fwd if (f is not None and not art) else -4
                        uy, ux = _unit_dir(c.src, c.cell) if c.src is not None else (0.0, 0.0)
                        p.ox += ux * -push
                        p.oy += uy * -push
                        slot = int((t - c.start) * 1000 // 33)
                        p.ox += (2, -2, 0, 2)[slot % 4]      # slight shake (a fixed, deterministic pattern)
            if shown:
                out.append(p)
        # Contact attacks: each frame of the strip gives the target's state (icy blue, rust effect) and where the
        # taken item is drawn
        for c in self.clips:
            if c.kind != "act" or c.unit == "@" or c.seq is None or not (c.start <= t < c.end) or c.dur <= 0:
                continue
            f = c.seq.frame_at((t - c.start) / c.dur * c.seq.total_ms)
            ref = AD.sheet_ref(f.img) if f is not None else None
            if ref is None:
                continue
            name, idx = ref
            st = AD.STATES.get(name)
            state = st[idx] if st is not None and idx < len(st) else ""
            me = made.get(c.unit)
            cr = AD.CARRY.get(name)
            if me is not None and cr is not None and idx < len(cr) and cr[idx] is not None \
                    and c.data.get("carry") is not None:
                last = idx + 1 >= len(cr) or cr[idx + 1] is None
                me.carry = (cr[idx][0], cr[idx][1], c.data["carry"], last)
            if state in ("", "touch", "hit") or c.target is None:
                continue
            hero = made.get("@")
            if hero is None:
                hero = made["@"] = Pose("@", tuple(c.target))
                out.append(hero)
            elif hero not in out:
                out.append(hero)
            if state in ("ice", "ice2"):
                hero.tint = state
            elif state in AD.TARGET_FX:
                hero.fx = AD.TARGET_FX[state]
        # Effects drawn over the hero (resting, level up, dazed): frames change by the sequence's milliseconds; the
        # hero's own image does not change
        for c in self.clips:
            if c.kind != "fx" or c.seq is None or not (c.start <= t < c.end) or c.dur <= 0:
                continue
            el = (t - c.start) / c.dur * c.seq.total_ms
            idx, acc = 0, 0
            for i, fr in enumerate(c.seq.frames):
                acc += fr.ms
                idx = i
                if el < acc:
                    break
            hero = made.get("@")
            if hero is None:
                hero = made["@"] = Pose("@", tuple(c.cell))
                out.append(hero)
            elif hero not in out:
                out.append(hero)
            hero.fx = (c.data.get("name"), idx)
        out.sort(key=lambda q: (q.top, q.letter == "@"))
        return out

    def missiles(self) -> list:
        """What is flying right now: [(fy, fx, clip)] (in cells, may be fractional). Drawn only on visible cells
        (the clip's data['shown'])."""
        out = []
        if not self.clips:
            return out
        t = self.t()
        for c in self.clips:
            if c.kind != "missile" or not (c.start <= t < c.end) or not c.path:
                continue
            q = c.p(t)
            pts = [c.src] + list(c.path)
            pos = q * (len(pts) - 1)
            i = min(len(pts) - 2, int(pos))
            fr = pos - i
            a, b = pts[i], pts[i + 1]
            cell = b if fr >= 0.5 else a
            if cell not in c.data.get("shown", ()):
                continue
            out.append((a[0] + (b[0] - a[0]) * fr, a[1] + (b[1] - a[1]) * fr, c))
        return out

    def bolts(self) -> list:
        """Bolts / fire flying right now: [(clip, progress 0..1)]."""
        if not self.clips:
            return []
        t = self.t()
        return [(c, c.p(t)) for c in self.clips if c.kind == "bolt" and c.start <= t < c.end]

    def light(self):
        """The wand of light at this moment; None when it is not playing.
        {"rect" the room being lit, "plan" the result of lights.wand_plan, "pre" the view before the zap, "was_lit"
         already lit before, "phase": "wait" (raising, pointing) / "fly" (the orb flying) / "bloom" (flash on arrival)
         / "spread" (the ring of light spreading), "orb": the orb's current position (map pixels) or None, "trail":
         the trail points [(x, y, index)], "r": radius of the ring (pixels), "k": strength of the bright wave front
         0..1, "small": the orb is still the small flying ball}."""
        if not self.clips:
            return None
        orb = sp = None
        for c in self.clips:
            if c.kind == "orb":
                orb = c
            elif c.kind == "spread":
                sp = c
        if orb is None or sp is None:
            return None
        t = self.t()
        d = sp.data
        plan = d["plan"]
        out = {"rect": d["rect"], "plan": plan, "pre": d.get("pre"), "was_lit": d["was_lit"], "orb": None,
               "trail": [], "r": 0.0, "k": 0.0, "small": True}
        if t < orb.start:
            out["phase"] = "wait"
        elif t < orb.end:
            out["phase"] = "fly"
            q = orb.p(t)
            out["orb"] = LT.fly_pos(plan, LT.ease("outquad", q))
            f = orb.dur / max(1e-6, plan["fly_ms"] / 1000.0)          # how much this timeline was compressed / slowed
            for i, back in enumerate(LT.LIGHT_TRAIL_MS):
                tb = t - back / 1000.0 * f
                if tb >= orb.start:
                    out["trail"].append(LT.fly_pos(plan, LT.ease("outquad", orb.p(tb))) + (i,))
        elif t < sp.start:
            out["phase"] = "bloom"
            out["orb"] = plan["orb"]
            out["small"] = (t - orb.end) < (sp.start - orb.end) / 2.0
        else:
            out["phase"] = "spread"
            q = sp.p(t)
            out["orb"] = plan["orb"]
            out["small"] = False
            out["r"] = plan["rmax"] * LT.ease("outquad", q)
            out["k"] = 1.0 - 0.65 * q
        return out

    def shake(self) -> tuple:
        """Screen shake (canvas pixels): by how much hit points the hero lost. A fixed, deterministic pattern."""
        if not self.clips:
            return (0, 0)
        t = self.t()
        for c in self.clips:
            if c.kind == "shake" and c.start <= t < c.end:
                a = c.data.get("px", 1)
                slot = int((t - c.start) * 1000 // 33)
                return ((a, 0), (-a, 0), (0, a), (0, -a))[slot % 4]
        return (0, 0)

    def cam_drift(self) -> tuple:
        """The camera follows where the hero is drawn: while the hero slides or the camera pans, how many cells (dy, dx)
        are still left to the hero's cell by the rules.
        0 before the timeline starts (after play, before the first tick): when nothing ticks (tests, scripts pressing
        keys directly) the camera does not get stuck at the old position; app.py always ticks after play before
        redrawing, so nothing shows on screen."""
        if not self.clips or self.t0 is None:
            return (0.0, 0.0)
        t = self.t()
        for c in self.clips:
            if c.kind == "move" and c.unit == "@":
                q = c.p(t)
                return ((c.src[0] - c.cell[0]) * (1 - q), (c.src[1] - c.cell[1]) * (1 - q))
            if c.kind == "pan":
                q = c.p(t)
                q = 1 - (1 - q) * (1 - q)               # fast first, then slower, stopping on arrival (no bounce, no wobble)
                return ((c.src[0] - c.cell[0]) * (1 - q), (c.src[1] - c.cell[1]) * (1 - q))
        return (0.0, 0.0)


def death_cells(old_screen, new_screen, defeated_letters, hero) -> list:
    """Where the monsters defeated in this step were on screen: [(y, x, letter shown at the time)]. defeated_letters
    are the letters matching the names of each "you defeated" in the messages (None when unknown). Screen only: a
    capital letter before the step, and that cell no longer shows the same letter afterwards."""
    gone = []
    for y in range(1, min(23, len(old_screen), len(new_screen))):
        a, b = old_screen[y], new_screen[y]
        for x, ch in enumerate(a):
            if "A" <= ch <= "Z" and (x >= len(b) or b[x] != ch):
                gone.append((y, x, ch))
    out = []

    def dist(c):
        if hero is None:
            return 0
        return max(abs(c[0] - hero[0]), abs(c[1] - hero[1]))
    for want in defeated_letters:
        if not gone:
            break
        same = [c for c in gone if c[2] == want]
        pick = min(same or gone, key=dist)
        gone.remove(pick)
        out.append(pick)
    return out


def defeated_letters(records) -> list:
    """For each "you defeated X" (defeated) in this step's message records, the monster name -> letter (None when unknown)."""
    from .rules import MONSTERS
    out = []
    for mr in records or ():
        for p in getattr(mr, "parts", ()) or ():
            r = p.rec
            if r is None or r.id != "defeated":
                continue
            mon = r.args.get("mon") if isinstance(r.args, dict) else None
            name = mon.args.get("name") if hasattr(mon, "args") and isinstance(mon.args, dict) else None
            s = name.args.get("s") if hasattr(name, "args") and isinstance(name.args, dict) else None
            letter = None
            for ch, m in MONSTERS.items():
                if m[0] == s:
                    letter = ch
            out.append(letter)
    return out
