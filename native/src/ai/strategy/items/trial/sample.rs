//! Test an unidentified appearance while a quiet interval still has value.
//! Public odds are marginal. They are not independent between appearances.
use super::*;

fn weights(w: &World, i: &PackItem) -> (f64, f64, f64, f64) {
    let (mut relief, mut blind, mut trip, mut gain) = (0., 0., 0., 0.);
    for (kind, p) in w.kind_odds(i) {
        match kind {
            k::P_HEALING | k::P_XHEAL | k::P_SEEINVIS => relief += p,
            k::P_BLIND => blind += p,
            k::P_LSD => trip += p,
            k::P_RESTORE | k::P_RAISE => gain += p,
            k::P_STRENGTH if w.me.strength + i.count >= 16 => gain += p,
            _ => {}
        }
    }
    (relief, blind, trip, gain)
}

impl Strategy {
    pub(super) fn sample_trial(&mut self, w: &World) -> Option<Decision> {
        let me = &w.me;
        if w.amulet
            || !(9..=12).contains(&w.depth)
            || self.stage != 0
            || (self.items.trial.tonic == Some(w.depth))
            || (w.stairs != Some(me.pos))
            || me.strength >= 16
            || me.max_str < 16
            || !me.hunger.is_empty()
            || (me.food.lo < 900. && w.food_items().next().is_none())
            || me.hasted == Some(true)
            || me.stuck_trap.unwrap_or(0) > 0
            || find(w, '!', &CURES).is_some()
            || !self.trial_ok(w, 0.85)
            || w.monsters
                .iter()
                .any(|m| m.visible || nav::chebyshev(me.pos, m.pos) <= 5)
        {
            return None;
        }
        let pool: Vec<_> = fresh(w, '!', unknown(w, '!'))
            .into_iter()
            .filter(|i| !self.blacklist.contains(&goal!("trial", i.letter)))
            .map(|i| (i, weights(w, i)))
            .collect();
        if pool.len() < 3 {
            return None;
        }
        let total: f64 = pool.iter().map(|(_, (p, ..))| p).sum();
        // Only OTHER appearances can rescue a failed test. Duplicate bottles
        // are correlated. Prefer testing a stack that could supply a spare.
        let (best, _) = pool
            .into_iter()
            .filter_map(|(i, (relief, blind, trip, gain))| {
                let backup = total - relief;
                if (i.count < 2)
                    || backup < 0.42
                    || blind <= 0.
                    || blind > (0.018 + 0.05 * backup.min(1.))
                    || trip > 0.09
                    || gain < 0.09
                {
                    return None;
                }
                let spare = if i.count > 1 { relief } else { 0. };
                let value = gain + 0.6 * spare - blind - trip;
                (value > 0.04).then_some((i, value))
            })
            .max_by(|(i, a), (j, b)| a.total_cmp(b).then(j.letter.cmp(&i.letter)))?;
        self.items.trial.tonic = Some(w.depth);
        Some(test_item(best, true))
    }
}
