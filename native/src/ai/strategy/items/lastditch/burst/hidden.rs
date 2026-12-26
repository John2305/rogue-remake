//! Only a recent collision fixes the direction. A phantom is a public
//! risk model here, never an observation about the monster's identity.
use super::*;
use crate::ai::strategy::items::trial;

// Condition an HP distribution on several successful melee attacks with
// no defeat message. Only hit count, not damage actually dealt, is known.
fn remaining(mut mass: Vec<f64>, dmg: &[f64], count: i32) -> Option<Vec<f64>> {
    for _ in 0..count {
        let mut next = vec![0.; mass.len()];
        for (x, p) in mass.into_iter().enumerate().skip(1) {
            for (d, &q) in dmg.iter().take(x).enumerate() {
                next[x - d] += p * q;
            }
        }
        let total = next.iter().sum::<f64>();
        if total <= 1e-8 {
            return None;
        }
        for p in &mut next {
            *p /= total;
        }
        mass = next;
    }
    Some(mass)
}

impl Strategy {
    pub(in crate::ai::strategy) fn hidden_ray(
        &mut self,
        w: &World,
        cell: Pos,
        hits: i32,
    ) -> Option<Decision> {
        let me = &w.me;
        let dir = nav::dir_key(me.pos, cell)?;
        let extended = hits > 1 || me.hp > 25 || me.hp * 2 > me.max_hp;
        // More hits do not imply a kill is imminent. When already hurt,
        // re-evaluate known control using the observed hit count alone.
        let late = hits > 1 && me.hp <= 25 && me.hp * 2 <= me.max_hp;
        let control_only = late || w.stairs.is_some();
        if !(0..=4).contains(&hits)
            || (extended && !late)
            || !nav::can_step(w.map.nav(), me.pos, cell)
            || !w
                .pack
                .iter()
                .any(|i| i.cls == '/' && i.count > 0 && i.arm.is_none_or(|n| n > 0))
            || Self::bow_in_hand(w)
            || !(1..=48).contains(&me.hp)
            || me.lvl < 1
        {
            return None;
        }
        let f = self.fighter(w);
        let foe = k::typical_foe('P', w.depth);
        let (hit_rate, mine) = k::my_round(&f, &foe);
        if hit_rate <= 0. || (mine.iter().sum::<f64>() - 1.).abs() > 1e-7 {
            return None;
        }
        let mut dealt = mine.clone();
        dealt[0] = (dealt[0] - (1. - hit_rate)).max(0.);
        let mass = remaining(k::dice_dist(foe.lvl, 8), &dealt, hits)?;
        let reply = k::foe_round(&f, &foe);
        let hp = me.hp as usize;
        let mut fight = Table::new(hp, mass.len() - 1);
        solve(&mut fight, None, &mine, &reply);
        let mut slow = Table::new(hp, mass.len() - 1);
        // The first reply to slow still happens. Only later rounds grant
        // a second action. Do not count another spell as a free swing.
        solve(&mut slow, None, &k::conv(&mine, &mine), &reply);
        let average = |values: &[f64]| -> f64 {
            mass.iter()
                .enumerate()
                .map(|(x, p)| p * values[x * fight.cols + hp])
                .sum()
        };
        let p0 = average(&fight.best);
        let cutoff = 0.50;
        if p0 > cutoff {
            return None;
        }
        let stand = average(&fight.reply);
        let slower = average(&slow.reply);
        // Treat a saved spell as if the wall behind the collision could
        // always reflect. This does not consult terrain behind the target.
        let model = Mon {
            lvl: foe.lvl,
            ..Default::default()
        };
        let shot = spell(w, &model, true, true);
        let bolt: f64 = mass
            .iter()
            .enumerate()
            .skip(1)
            .map(|(x, p)| p * shot.value(&fight, x, hp, false))
            .sum();
        let mut best = None;
        let mut threshold = p0 + 0.008 + 0.10 * p0;
        for i in &w.pack {
            if i.cls != '/' || i.count <= 0 || i.arm.is_some_and(|n| n <= 0) {
                continue;
            }
            if control_only
                && (i.known != Some(true)
                    || !matches!(
                        i.which,
                        Some(k::WS_POLYMORPH | k::WS_TELAWAY | k::WS_SLOW_M)
                    ))
            {
                continue;
            }
            let guess = i.which.is_none();
            if guess {
                continue;
            }
            if !guess
                && !matches!(
                    i.which,
                    Some(
                        k::WS_POLYMORPH
                            | k::WS_TELAWAY
                            | k::WS_SLOW_M
                            | k::WS_FIRE
                            | k::WS_COLD
                            | k::WS_ELECT
                    )
                )
            {
                continue;
            }
            // Away and polymorph change the whole encounter. Use fixed
            // conservative scores, not claims of a guaranteed escape.
            let chance = w
                .kind_odds(i)
                .into_iter()
                .map(|(kind, p)| {
                    p * match kind {
                        k::WS_TELAWAY => 0.68,
                        k::WS_POLYMORPH => 0.46,
                        k::WS_SLOW_M => slower,
                        k::WS_FIRE | k::WS_COLD | k::WS_ELECT => bolt,
                        k::WS_DRAIN | k::WS_HASTE_M => 0.,
                        _ => stand,
                    }
                })
                .sum::<f64>();
            let active = if i.arm.is_some() { 1. } else { 0.70 };
            let v = active * chance + (1. - active) * stand;
            if v > threshold {
                threshold = v;
                best = Some(i);
            }
        }
        let i = best?;
        let info = if let Some(kind) = i.which {
            use_info("zap", k::STICKS[kind as usize])
        } else {
            trial::use_info("zap", "unknown wand", "gamble.zap", p0, threshold, false)
        };
        Some(dec(
            Intent::Zap {
                dir,
                letter: i.letter,
                target: None,
            },
            Thought::new("zap.contact"),
            Goal::at("unseen", cell),
            false,
            "unseen",
            Some(info),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_hit_conditions_on_survival_but_does_not_reveal_damage() {
        let mass = vec![0., 0., 0.25, 0.75];
        let got = remaining(mass.clone(), &[0., 0.25, 0.25], 1).unwrap();
        assert_eq!(got.len(), 4);
        assert!((got[1] - 4. / 7.).abs() < 1e-10);
        assert!((got[2] - 3. / 7.).abs() < 1e-10);
        assert!(remaining(mass, &[0., 0., 0., 1.], 1).is_none());
    }
}
