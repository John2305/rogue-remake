//! Value one more potion at a known exit. Re-evaluate after every observation.
//! All probabilities come from the player's public colour table. Comparing
//! the expected number of backup colours to a threshold does not assume
//! statistically independent appearances.
use super::*;

fn combat(s: i32) -> f64 {
    f64::from(k::str_plus(s) + 2 * k::add_dam(s))
}

fn chance(w: &World, i: &PackItem, kinds: &[i32]) -> f64 {
    w.kind_odds(i)
        .iter()
        .filter(|(k, _)| kinds.contains(k))
        .map(|x| x.1)
        .sum()
}

fn insured(w: &World) -> bool {
    w.me.rings.iter().any(|i| i.which == Some(k::R_SUSTSTR))
}

// Strictly the strength term. Hallucination and blindness are separate risks.
fn trade(w: &World, i: &PackItem) -> (f64, f64) {
    let me = &w.me;
    let s = me.strength;
    let restore = find(w, '!', &[k::P_RESTORE]).is_some();
    let poison = if insured(w) || restore {
        0.
    } else {
        let mean = (1..=3).map(|q| combat(s) - combat(s - q)).sum::<f64>() / 3.;
        mean * chance(w, i, &[k::P_POISON])
    };
    let recover = (combat(me.max_str) - combat(s)).max(0.) * chance(w, i, &[k::P_RESTORE]);
    let gain = (combat((s + i.count).min(31)) - combat(s)) * chance(w, i, &[k::P_STRENGTH]);
    (gain + recover, poison)
}

impl Strategy {
    /// Try one bottle before the next difficult floors. Same-colour bottles
    /// share an identity. A spare can be useful after identification but
    /// cannot cure the adverse effect of the first bottle.
    pub(super) fn stack_trial(&mut self, w: &World) -> Option<Decision> {
        let m = &w.me;
        if w.amulet
            || !(11..=16).contains(&w.depth)
            || self.stage != 0
            || m.strength >= 17
            || !m.hunger.is_empty()
            || (m.food.lo < 1000. && w.food_items().next().is_none())
            || m.hasted == Some(true)
            || m.stuck_trap.unwrap_or(0) > 0
            || m.frozen.unwrap_or(0) > 0
            || !self.trial_ok(w, 0.90)
            || self.items.trial.tonic == Some(w.depth)
            || w.monsters
                .iter()
                .any(|f| f.visible || nav::chebyshev(m.pos, f.pos) <= 6)
        {
            return None;
        }
        let min_count = 2;
        let sheltered = insured(w) || find(w, '!', &[k::P_RESTORE]).is_some();
        let item = fresh(w, '!', unknown(w, '!')).into_iter().find(|i| {
            if i.count < min_count || self.blacklist.contains(&goal!("trial", i.letter)) {
                return false;
            }
            let mut growth = chance(w, i, &[k::P_STRENGTH, k::P_RAISE]);
            if m.strength < m.max_str {
                growth += chance(w, i, &[k::P_RESTORE]);
            }
            growth >= 0.05
                && chance(w, i, &[k::P_BLIND]) <= 0.08
                && chance(w, i, &[k::P_LSD]) <= 0.12
                && (sheltered || m.strength < 16 || chance(w, i, &[k::P_POISON]) <= 0.08)
        })?;
        self.items.trial.tonic = Some(w.depth);
        Some(test_item(item, w.stairs == Some(m.pos)))
    }

    /// A strength deficit that already impairs normal attacks can make
    /// waiting for a guaranteed cure expensive. The milder arm is separate.
    /// The existing stair menu, including all known-cure trials, goes first.
    pub(super) fn recovery_bid(&mut self, w: &World) -> Option<Decision> {
        let me = &w.me;
        let s = me.strength;
        if w.amulet
            || !(4..=16).contains(&w.depth)
            || !(3..7).contains(&s)
            || me.max_str < 16
            || w.stairs != Some(me.pos)
            || self.stage != 0
            || me.frozen.unwrap_or(0) > 0
            || me.stuck_trap.unwrap_or(0) > 0
            || me.hasted == Some(true)
            || !me.hunger.is_empty()
            || !self.trial_ok(w, 0.80)
            || self.items.trial.tonic == Some(w.depth)
            || w.monsters
                .iter()
                .any(|m| m.visible || nav::chebyshev(me.pos, m.pos) <= 6)
            || find(w, '!', &CURES).is_some()
            || find(w, '!', &[k::P_RESTORE]).is_some()
        {
            return None;
        }
        let ration = w.food_items().next().is_some();
        if !ration && me.food.lo < 650. {
            return None;
        }
        let options: Vec<_> = fresh(w, '!', unknown(w, '!'))
            .into_iter()
            .filter(|i| !self.blacklist.contains(&goal!("trial", i.letter)))
            .collect();
        let remedies: f64 = options.iter().map(|i| chance(w, i, &CURES)).sum();
        let best = options
            .into_iter()
            .filter_map(|i| {
                // Backup mass counts other colours once. It is a ranking signal,
                // not the probability of finding a cure. A duplicate cannot undo
                // its own blindness. A poisoned character cannot drop below 3.
                let backup = (remedies - chance(w, i, &CURES)).clamp(0., 1.);
                let restore = chance(w, i, &[k::P_RESTORE]);
                let blind = chance(w, i, &[k::P_BLIND]);
                let trip = chance(w, i, &[k::P_LSD]);
                if restore < 0.05 || blind <= 0. || blind > 0.085 || trip > 0.11 {
                    return None;
                }
                let poison = if insured(w) {
                    0.
                } else {
                    let loss: f64 = (1..=3).map(|n| combat(s) - combat((s - n).max(3))).sum();
                    loss * chance(w, i, &[k::P_POISON]) / 3.
                };
                let gain = (combat(me.max_str) - combat(s)) * restore
                    + (combat((s + i.count).min(me.max_str)) - combat(s))
                        * chance(w, i, &[k::P_STRENGTH])
                    + 2. * chance(w, i, &[k::P_RAISE]);
                let cost =
                    poison + (3. - 2. * backup) * blind + (if ration { 1. } else { 2. }) * trip;
                (gain > cost).then_some((i, gain - cost))
            })
            .max_by(|(i, x), (j, y)| x.total_cmp(y).then(j.letter.cmp(&i.letter)))?
            .0;
        self.items.trial.tonic = Some(w.depth);
        Some(test_item(best, true))
    }

    // Apply only to the ordinary, already-permitted test. Don't skip a
    // duplicate stack or an opportunity to regain lost strength.
    pub(super) fn keep_dose(&mut self, w: &World, i: &PackItem) -> bool {
        if w.amulet
            || !(9..=19).contains(&w.depth)
            || i.count != 1
            || w.me.strength < 16
            || w.me.strength < w.me.max_str
            || w.stairs != Some(w.me.pos)
            || w.kind_odds(i).is_empty()
        {
            return false;
        }
        let (gain, poison) = trade(w, i);
        let trip = if find(w, '!', &[k::P_XHEAL]).is_some() {
            0.
        } else {
            chance(w, i, &[k::P_LSD])
        };
        let growth = gain
            + 2. * chance(w, i, &[k::P_RAISE])
            + 0.45 * chance(w, i, &[k::P_HEALING, k::P_XHEAL]);
        // A long wait has a higher cost without a spare ration.
        let hungry = w.food_items().next().is_none() && w.me.food.lo < 1100.;
        if poison + (if hungry { 4. } else { 2. }) * trip > growth {
            return true;
        }
        false
    }
}
