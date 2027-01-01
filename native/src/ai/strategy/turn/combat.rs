//! Combat estimates and equipment projections shared by the policy rules.
use super::*;
use std::cmp::Reverse;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Strike {
    Hit,
    Shoot(char),
    Swap(char),
}

impl Strategy {
    /// Reconsider an otherwise desperate stand after safer options have
    /// failed. Estimate only the alternative to paying a turn for an item.
    pub(super) fn stand_odds(&mut self, p: f64) -> f64 {
        p
    }

    pub fn foe(&self, m: &Mon) -> Foe {
        let mut f = m.foe();
        if kind(m) == 'F' {
            f.kind = 'f';
            f.dmg = format!("{}x1", self.stair.vf_est.max(k::dice_max(&m.dmg)));
        }
        f
    }
    pub fn duel(&self, w: &World, mons: &[&Mon], first: bool) -> Duel {
        let foes: Vec<_> = mons.iter().map(|m| self.foe(m)).collect();
        let haste = if w.me.hasted == Some(true) { 3 } else { 0 };
        let f = self.fighter(w);
        let special = !mons.is_empty();
        let opts = DuelOptions {
            first,
            haste,
            slow0: special && mons[0].slowed == Some(true),
            ..Default::default()
        };
        let mut d = k::duel(&f, &foes, opts);
        if !special {
            return d;
        }
        let me = &w.me;
        let medusa = mons.iter().any(|m| {
            kind(m) == 'M'
                && m.awake != Some(false)
                && m.cancelled != Some(true)
                && !m
                    .gazed
                    .filter(|_| true)
                    .unwrap_or_else(|| self.gazed.contains(&m.ident))
        });
        if medusa && me.blind != Some(true) && me.halluc != Some(true) && me.confused != Some(true)
        {
            let n = nav::moves(w.map.nav(), idx(me.pos), None).len().max(1) as f64;
            let rounds = (20. * (1. - (0.2 + 0.8 / n))).round_ties_even() as usize;
            if rounds > 0 {
                let q = 1. - k::save_magic(me.lvl, me.ring_ac);
                let pre: Vec<_> = (0..rounds).flat_map(|_| foes.iter()).collect();
                let gaze = k::duel(
                    &f,
                    &foes,
                    DuelOptions {
                        first: true,
                        pre: &pre,
                        ..opts
                    },
                );
                d.p_win = (1. - q) * d.p_win + q * gaze.p_win;
                d.hp_left = (1. - q) * d.hp_left + q * gaze.hp_left;
            }
        }
        if me.hunger == "Faint" || me.food.hi <= 0. {
            d.p_win *= self.params.starve_p
        }
        d
    }
    pub fn need(&self, w: &World) -> f64 {
        let p = &self.params;
        if w.me.max_hp <= 0 {
            return p.flee_low;
        }
        let ratio = w.me.hp as f64 / w.me.max_hp as f64;
        let v = p.flee + (p.flee_low - p.flee) * ((1. - ratio) / (1. - p.hp_low)).clamp(0., 1.);
        if w.amulet && v < p.up_need && self.deep_up_escape(w) {
            p.up_need
        } else {
            v
        }
    }
    pub fn order<'m>(&mut self, w: &World, mons: &[&'m Mon]) -> Vec<&'m Mon> {
        let f = self.fighter(w);
        let mut order: Vec<_> = mons
            .iter()
            .map(|&m| (k::expected_hits_to_kill(&f, &m.foe()), m))
            .collect();
        order.sort_by(|a, b| a.0.total_cmp(&b.0).then_with(|| a.1.ident.cmp(&b.1.ident)));
        let order: Vec<_> = order.into_iter().map(|(_, m)| m).collect();
        order
    }
    pub fn bow_in_hand(w: &World) -> bool {
        w.me.weapon
            .as_ref()
            .is_some_and(|i| i.cls == ')' && i.which == Some(k::BOW))
    }
    pub fn bow_kit(w: &World) -> Option<(&PackItem, &PackItem)> {
        let bow = w
            .pack
            .iter()
            .find(|i| i.cls == ')' && i.which == Some(k::BOW))?;
        let arrows = w
            .pack
            .iter()
            .filter(|i| {
                i.cls == ')' && i.which == Some(k::ARROW) && i.in_use.is_empty() && i.count > 0
            })
            .max_by_key(|i| (i.count, Reverse(i.letter)))?;
        Some((bow, arrows))
    }
    pub fn throw_item<'w>(&self, w: &'w World) -> Option<&'w PackItem> {
        w.pack
            .iter()
            .filter(|i| {
                i.cls == ')'
                    && matches!(i.which, Some(7 | 4 | 8 | 6))
                    && i.in_use.is_empty()
                    && i.count > 0
            })
            .map(|i| {
                (
                    k::mean_dice(k::WEAPONS[i.which.unwrap() as usize].hrl)
                        + f64::from(i.dplus.unwrap_or(0)),
                    i,
                )
            })
            .max_by(|a, b| {
                a.0.total_cmp(&b.0)
                    .then(a.1.count.cmp(&b.1.count))
                    .then(b.1.letter.cmp(&a.1.letter))
            })
            .map(|(_, i)| i)
    }
    pub fn throw_fighter(w: &World, it: &PackItem) -> Fighter {
        Fighter {
            dmg: k::WEAPONS[it.which.expect("throwable weapon") as usize]
                .hrl
                .into(),
            hplus: it.hplus.unwrap_or(0),
            dplus: it.dplus.unwrap_or(0),
            ..w.me.fighter(None)
        }
    }
    pub fn shoot_fighter(w: &World, b: &PackItem, a: &PackItem) -> Fighter {
        Fighter {
            dmg: k::WEAPONS[k::ARROW as usize].hrl.into(),
            hplus: a.hplus.unwrap_or(0) + b.hplus.unwrap_or(0),
            dplus: a.dplus.unwrap_or(0) + b.dplus.unwrap_or(0),
            ..w.me.fighter(None)
        }
    }
    pub fn weapon_fighter(w: &World, it: &PackItem) -> Fighter {
        Fighter {
            dmg: it
                .dmg
                .as_deref()
                .filter(|s| !s.is_empty())
                .unwrap_or(k::PLAYER_FIST)
                .into(),
            hplus: it.hplus.unwrap_or(0),
            dplus: it.dplus.unwrap_or(0),
            ..w.me.fighter(None)
        }
    }
    pub fn fighter(&self, w: &World) -> Fighter {
        let f = if Self::bow_in_hand(w)
            && let Some((b, a)) = Self::bow_kit(w)
        {
            Self::shoot_fighter(w, b, a)
        } else {
            w.me.fighter(None)
        };
        self.items_fighter(w, f)
    }
    /// What is known to be cursed stays in the hand: asking for something else only costs the turn.
    pub(super) fn hand_stuck(w: &World) -> bool {
        w.handy && w.me.weapon.as_ref().is_some_and(|i| i.cursed == Some(true))
    }
    /// The weapon to take up for a fight hand to hand. None: fight with what is in the hand.
    pub fn melee_weapon<'w>(&self, w: &'w World) -> Option<&'w PackItem> {
        if Self::hand_stuck(w) {
            return None;
        }
        if let Some(b) = self.items_melee_weapon(w) {
            return Some(b);
        }
        w.pack
            .iter()
            .filter(|i| i.cls == ')' && !matches!(i.which, Some(k::BOW | k::ARROW)))
            .map(|i| {
                (
                    k::mean_dice(
                        i.dmg
                            .as_deref()
                            .filter(|s| !s.is_empty())
                            .unwrap_or(k::PLAYER_FIST),
                    ) + f64::from(i.dplus.unwrap_or(0)),
                    i,
                )
            })
            .max_by(|a, b| a.0.total_cmp(&b.0).then(b.1.letter.cmp(&a.1.letter)))
            .map(|(_, i)| i)
    }
    pub fn melee_p(&self, w: &World, m: &Mon) -> f64 {
        let f = self
            .melee_weapon(w)
            .map_or_else(|| w.me.fighter(None), |it| Self::weapon_fighter(w, it));
        k::duel(
            &self.items_fighter(w, f),
            &[self.foe(m)],
            DuelOptions::default(),
        )
        .p_win
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn arm(letter: char, which: i32, dmg: &str) -> PackItem {
        PackItem {
            letter,
            cls: ')',
            count: 1,
            which: Some(which),
            dmg: Some(dmg.into()),
            ..PackItem::default()
        }
    }
    /// A bow in the hand, a mace and arrows in the pack.
    fn archer(handy: bool, cursed: Option<bool>) -> World {
        let mut w = World {
            depth: 3,
            handy,
            ..Default::default()
        };
        let bow = PackItem {
            in_use: "weapon".into(),
            cursed,
            ..arm('t', k::BOW, "1x1")
        };
        w.me.weapon = Some(bow.clone());
        let arrows = PackItem {
            count: 30,
            ..arm('e', k::ARROW, "1x1")
        };
        w.pack = vec![arm('c', 0, "2x4"), bow, arrows];
        w
    }

    #[test]
    fn a_cursed_bow_is_not_put_away_again_and_again() {
        let s = Strategy::new();
        let to = |w: &World| s.melee_weapon(w).map(|i| i.letter);
        assert_eq!(to(&archer(true, Some(true))), None);
        // Not known to be cursed yet, or freed by a scroll: he changes as before.
        assert_eq!(to(&archer(true, None)), Some('c'));
        assert_eq!(to(&archer(true, Some(false))), Some('c'));
        // The two winners are left as they were.
        assert_eq!(to(&archer(false, Some(true))), Some('c'));
    }
}
