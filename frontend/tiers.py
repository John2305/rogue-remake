"""Tiers of monster attacks on the hero: miss / light / heavy / contact / touched without effect / special. Does not
depend on pygame.

Only what the player can see is used: how many hit points the status line lost this step, who hit in the messages,
and which message came right after. DMAX / HEAVY_AT are fixed rules, the same in every game (computed from the damage
dice in the original extern.c monsters[], like the monster table in the codex).

Tiers only choose the animation (animdata.seq(letter, "attack", tier)):
- 10 monsters have light and heavy hits (HEAVY_AT): the threshold depends only on the monster's own damage dice. For
  those hitting several times a turn, losing more hit points than the heaviest single hit = definitely more than one
  hit; for those hitting once whose light and heavy hits look different (weapon users, zombies), the top two faces of
  the die. The others have no light / heavy split.
- Hits by the aquator, ice monster, leprechaun and nymph are contact attacks (CONTACT): no damage, no white flash,
  each with its own animation.
- Rattlesnake poison, wraith level drain, vampire drain (SPECIAL_MSG): when that message follows the hit, the
  "special" set is used.
- The hit that kills the hero uses the heavy attack (if the monster has one).
"""

from __future__ import annotations

# The most a monster can deal in one turn (sum of the maxima of each group of its damage dice in extern.c monsters[]);
# 0 = handled differently / not part of the split
DMAX = {"A": 0, "B": 2, "C": 12, "D": 46, "E": 2, "F": 0, "G": 27, "H": 8, "I": 0, "J": 32, "K": 4, "L": 0, "M": 34,
        "N": 0, "O": 8, "P": 16, "Q": 10, "R": 6, "S": 3, "T": 28, "U": 36, "V": 10, "W": 6, "X": 16, "Y": 12, "Z": 8}
# Damage assigned to this hit >= this number = a heavy hit; letters not in the table have no light / heavy split
# (only miss / light)
HEAVY_AT = {"C": 6, "G": 16, "H": 7, "J": 9, "O": 7, "Q": 6, "T": 13, "U": 19, "Y": 7, "Z": 7}
CONTACT = frozenset("AILN")      # aquator, ice monster, leprechaun, nymph: a hit plays its own animation, no flash, no tier
NO_SPLIT = frozenset("F")        # venus flytrap: damage grows with the turns held, without limit; in a step it hits, other monsters always count as light
# Another set of actions triggered by a message (regardless of damage): when this message follows the hit, the
# "special" strip is used
SPECIAL_MSG = {"R": ("bite.weaker",), "W": ("fight.drain",), "V": ("fight.drain",)}
# A contact hit has two outcomes: this message appeared = "contact" (really stolen / rusted / grabbed); it did not =
# touched but nothing happened. An ice monster's hit is always "contact".
# Leprechaun: only fight.purse (your purse feels lighter: the gold really went down) plays "coins jumping over"; the
# original fight.c makes it vanish without a message when there is no gold or nothing was lost, and then only the
# vanishing is shown.
CONTACT_MSG = {"A": ("rust.weaker",), "N": ("fight.stole",), "L": ("fight.purse",)}
# Variant when that message did not appear: "touch" by default (the aquator and nymph each have a "nothing happened"
# strip); the leprechaun has none and uses "vanish" = fading out on the spot (not a strip: the fade clip in
# frontend/anim.py)
NO_EFFECT = {"L": "vanish"}


def tiers(loss, attacks, died=False, other_damage=False):
    """Which tier each monster hit on the hero in one send() uses.
    loss = hit points lost on the status line this step (old - new, at least 0);
    attacks = [(letter, hit or not), ...] in message order; died = the hero died this step;
    other_damage = something else also cost hit points this step (fire, a trap, hunger, ...; cannot be separated, so
    everything counts as light).
    Returns a list as long as attacks: "miss" / "light" / "heavy" / "contact".
    "contact" is further split by variant() from the messages into contact (stolen / frozen / rusted) and touch
    (touched but nothing happened)."""
    out = ["miss"] * len(attacks)
    pool = [i for i, (c, hit) in enumerate(attacks) if hit and c not in CONTACT and DMAX.get(c, 0) > 0]
    for i, (c, hit) in enumerate(attacks):
        if hit and c in NO_SPLIT:
            out[i], other_damage = "light", True
        elif hit and i not in pool:
            out[i] = "contact"
    total = sum(DMAX[attacks[i][0]] for i in pool)
    for i in pool:
        c = attacks[i][0]
        share = max(0, loss) * DMAX[c] / total            # split in proportion to "the most each can deal"; with one hit it is loss itself
        heavy = c in HEAVY_AT and not other_damage and share >= HEAVY_AT[c]
        out[i] = "heavy" if heavy else "light"
    if died and pool and attacks[pool[-1]][0] in HEAVY_AT:
        out[pool[-1]] = "heavy"                          # the hit that kills the hero is always heavy
    return out


def variant(letter, tier, after_ids=()):
    """Which strip variant this hit finally uses. tier = the tier from tiers(); after_ids = the message ids after this
    hit and before the next.
    - contact attacks: a message from CONTACT_MSG appeared (or the monster has no such table: ice monster) ->
      "contact", otherwise "touch" (for the leprechaun "vanish": only its vanishing, no coins);
    - a hit followed right away by a message from SPECIAL_MSG -> "special";
    - everything else as is ("miss" / "light" / "heavy")."""
    if tier == "contact":
        need = CONTACT_MSG.get(letter)
        if need is None or any(m in after_ids for m in need):
            return "contact"
        return NO_EFFECT.get(letter, "touch")
    if tier in ("light", "heavy"):
        sp = SPECIAL_MSG.get(letter)
        if sp is not None and any(m in after_ids for m in sp):
            return "special"
    return tier
