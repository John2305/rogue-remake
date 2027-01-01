//! Projectile choice and positions for shooting stationary targets.
use super::*;
impl Strategy {
    pub(super) fn pre_swap(
        &mut self,
        w: &World,
        inc: &[&Mon],
        bl: &HashSet<Goal>,
    ) -> (Option<Decision>, Option<f64>) {
        if inc.is_empty() || !Self::bow_in_hand(w) {
            return (None, None);
        }
        let Some(mw) = self.melee_weapon(w) else {
            return (None, None);
        };
        let goal = letter_goal("arm", mw.letter);
        if bl.contains(&goal) {
            return (None, None);
        }
        let order = self.order(w, inc);
        let foes: Vec<_> = order.iter().map(|m| m.foe()).collect();
        let tgt = order[0];
        let swap = k::duel(&Self::weapon_fighter(w, mw), &foes, Default::default()).p_win;
        let shoot = Self::bow_kit(w).map_or(0., |(b, a)| {
            let sf = Self::shoot_fighter(w, b, a);
            let shots = i32::from(
                self.line(w, tgt.pos, None).is_some()
                    && !bl.contains(&Goal::numbered("shoot", tgt.ident)),
            );
            k::duel_after_shots(&sf, &foes, shots, &sf, &[])
        });
        let d = (swap > shoot + 0.).then(|| {
            decision(
                Intent::Wield(mw.letter),
                Thought::new("arm.melee_early")
                    .with("m", tgt.kind)
                    .with("p", Self::pct(swap)),
                Some(goal),
                false,
                "arm",
            )
        });
        (d, Some(swap.max(shoot)))
    }
    pub fn bow_shot(
        &mut self,
        w: &World,
        candidates: &[&Mon],
        bl: &HashSet<Goal>,
        tree: Option<&Tree>,
    ) -> Option<Decision> {
        let inhand = Self::bow_in_hand(w);
        if !inhand {
            offer!(self.kit_throw_pick(w, candidates, bl));
        }
        let mut cands = if w.depth > self.params.bow_max_depth {
            candidates
                .iter()
                .copied()
                .filter(|m| kind(m) == 'I')
                .collect()
        } else {
            candidates.to_vec()
        };
        cands.sort_by_key(|m| (nav::chebyshev(m.pos, w.me.pos), m.ident));
        let (bow, arr) = Self::bow_kit(w)?;
        for m in cands {
            let dist = nav::chebyshev(m.pos, w.me.pos);
            let reach = if kind(m) == 'I' {
                self.params.ice_range
            } else {
                self.params.bow_range
            };
            if !(2..=reach).contains(&dist) || m.disguised || Self::erratic(m) {
                continue;
            }
            if inhand {
                let g = Goal::numbered("shoot", m.ident);
                if let Some(dir) = self.line(w, m.pos, None)
                    && !bl.contains(&g)
                {
                    let p = Self::pct(self.duel(w, &[m], true).p_win);
                    return Some(decision(
                        Intent::Throw {
                            dir,
                            letter: arr.letter,
                            target: Some(m.ident),
                        },
                        Thought::new("shoot.far")
                            .with("m", m.kind)
                            .with("p", p)
                            .with("n", arr.count),
                        Some(g),
                        false,
                        "shoot",
                    ));
                }
            } else if dist >= self.params.bow_min_dist
                && !bl.contains(&letter_goal("arm", bow.letter))
                && w.me.weapon.is_some()
                && !self.arrives_next(tree, m)
                && !w.me.weapon.as_ref().is_some_and(|i| i.cursed == Some(true))
                && self.kit_bow_ok(w, m, dist, self.need(w))
            {
                return Some(decision(
                    Intent::Wield(bow.letter),
                    Thought::new("arm.bow").with("m", m.kind),
                    Some(letter_goal("arm", bow.letter)),
                    false,
                    "arm",
                ));
            }
        }
        None
    }
    pub(super) fn ice_run<'m>(&self, w: &World, mons: &[&'m Mon]) -> Vec<&'m Mon> {
        if Self::bow_kit(w).is_some() {
            return vec![];
        }
        mons.iter()
            .copied()
            .filter(|m| kind(m) == 'I' && m.awake != Some(false) && m.targets_me != Some(false))
            .collect()
    }
    pub(super) fn ice_busy(&self, w: &World) -> bool {
        self.commit.as_ref().is_some_and(|g|matches!(g.kind(),"ice"|"snipe") && matches!(g.0.get(1),Some(GoalPart::Number(id)) if w.monsters.iter().any(|m|m.ident==*id)))
    }
    fn ice_fighters<'w>(
        &self,
        w: &'w World,
    ) -> Option<((&'w PackItem, &'w PackItem), Fighter, Fighter)> {
        let (b, a) = Self::bow_kit(w)?;
        Some((
            (b, a),
            Self::shoot_fighter(w, b, a),
            self.melee_weapon(w)
                .map_or_else(|| w.me.fighter(None), |i| Self::weapon_fighter(w, i)),
        ))
    }
    pub(super) fn ice_shots_p(&self, w: &World, order: &[&Mon]) -> f64 {
        let Some((_, sf, mf)) = self.ice_fighters(w) else {
            return 0.;
        };
        let m = order[0];
        if self.line(w, m.pos, None).is_none() {
            return 0.;
        }
        let foes: Vec<_> = order.iter().map(|m| m.foe()).collect();
        let n = (nav::chebyshev(m.pos, w.me.pos) - 1).max(0);
        k::duel_after_shots(&sf, &foes, n, &sf, &[]).max(k::duel_after_shots(
            &sf,
            &foes,
            n,
            &mf,
            &[],
        ))
    }
    fn shots_needed(&self, sf: &Fighter, mf: &Fighter, foe: &Foe) -> Option<(i32, f64)> {
        for n in 2..=self.params.ice_range {
            let shots = n - 1;
            if k::kill_within(sf, foe, shots) < self.params.ice_shoot_before {
                continue;
            }
            let foes = std::slice::from_ref(foe);
            let p = k::duel_after_shots(sf, foes, shots, sf, &[]).max(k::duel_after_shots(
                sf,
                foes,
                shots,
                mf,
                &[],
            ));
            if p >= self.params.hunt_ok {
                return Some((n, p));
            }
        }
        None
    }
    /// Shoot a sleeping ice monster from as far away as possible: its touch freezes the hero.
    pub(super) fn sniper_hunt(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
    ) -> Option<Decision> {
        if w.me.lvl > self.params.ice_max_lvl {
            return None;
        }
        let ((bow, arr), sf, mf) = self.ice_fighters(w)?;
        if !Self::bow_in_hand(w) && Self::hand_stuck(w) {
            return None;
        }
        let here = idx(w.me.pos);
        let radius = self.params.ice_quiet;
        if w.monsters.iter().any(|m| {
            kind(m) != 'I'
                && m.awake != Some(false)
                && !m.disguised
                && (nav::chebyshev(m.pos, w.me.pos) <= radius
                    || tree.dist_to(idx(m.pos)).is_some_and(|d| d <= radius))
        }) {
            return None;
        }
        let mut best = None;
        for m in &w.monsters {
            if kind(m) != 'I'
                || m.awake != Some(false)
                || m.disguised
                || bl.contains(&Goal::numbered("ice", m.ident))
            {
                continue;
            }
            let foe = m.foe();
            let Some((min, p)) = self.shots_needed(&sf, &mf, &foe) else {
                continue;
            };
            if arr.count < min - 1 + self.params.ice_arrow_spare {
                continue;
            }
            for ((dy, dx), _) in nav::DIR_KEYS {
                for n in 1..=self.params.ice_range {
                    let q = (m.pos.0 + n * dy, m.pos.1 + n * dx);
                    if !(1..=22).contains(&q.0) || !(0..80).contains(&q.1) {
                        break;
                    }
                    let cell = idx(q);
                    if " |-+".contains(w.map.pch[cell]) || (cell != here && w.mon_at(q).is_some()) {
                        break;
                    }
                    if n < min || w.map.walk[cell] == 0 || w.map.trap.contains_key(&cell) {
                        continue;
                    }
                    if let Some(d) = tree.dist_to(cell) {
                        let key = (d, -n, cell);
                        if best.as_ref().is_none_or(|(k, _, _)| key < *k) {
                            best = Some((key, m, p))
                        }
                    }
                }
            }
        }
        let ((_, _, cell), m, p) = best?;
        let g = Goal::numbered("ice", m.ident);
        if cell == here {
            if !Self::bow_in_hand(w) {
                if bl.contains(&letter_goal("arm", bow.letter)) {
                    return None;
                }
                return Some(decision(
                    Intent::Wield(bow.letter),
                    Thought::new("ice.bow").with("m", m.kind),
                    Some(g),
                    false,
                    "ice",
                ));
            }
            return Some(decision(
                Intent::Throw {
                    dir: self.line(w, m.pos, None)?,
                    letter: arr.letter,
                    target: Some(m.ident),
                },
                Thought::new("ice.shoot")
                    .with("m", m.kind)
                    .with("p", Self::pct(p)),
                Some(g),
                false,
                "ice",
            ));
        }
        let path = tree.path_to(cell).filter(|p| !p.is_empty())?;
        let progress = self.closer(&g, path.len() as i32);
        let th = Thought::new("ice.go").with("m", m.kind);
        Some(self.step(w, &path, th.with("n", path.len()), Some(g), progress, "ice"))
    }
    pub(super) fn hunt(&mut self, w: &World, tree: &Tree, bl: &HashSet<Goal>) -> Option<Decision> {
        let mut best = None;
        for m in &w.monsters {
            let c = kind(m);
            if ("FLNAI".contains(c) && !self.items_hunt_allow(w, m))
                || Self::erratic(m)
                || bl.contains(&Goal::numbered("mon", m.ident))
                || self.feared.contains_key(&m.ident)
            {
                continue;
            }
            let Some(d) = tree.dist_to(idx(m.pos)) else {
                continue;
            };
            if self.route_blocked(w, tree, idx(m.pos)) {
                continue;
            }
            let first = m.awake == Some(false);
            let du = if c == 'A' {
                k::duel(
                    &self.items_hunt_fighter(w, m, self.fighter(w)),
                    &[m.foe()],
                    DuelOptions {
                        first,
                        ..Default::default()
                    },
                )
            } else {
                self.crowd_duel(w, tree, m, first)
            };
            if du.p_win < self.params.hunt_ok
                || du.hp_left < self.params.hunt_hp_left * f64::from(w.me.max_hp)
            {
                continue;
            }
            let key = (d, m.ident);
            if best.as_ref().is_none_or(|(k, _, _)| key < *k) {
                best = Some((key, m, du))
            }
        }
        let (_, m, d) = best?;
        let p = Self::pct(d.p_win);
        let g = Some(Goal::numbered("mon", m.ident));
        if nav::can_step(w.map.nav(), w.me.pos, m.pos) {
            return Some(decision(
                Intent::Attack {
                    dir: nav::dir_key(w.me.pos, m.pos)?,
                    target: Some(m.ident),
                },
                Thought::new("fight.attack").with("m", m.kind).with("p", p),
                g,
                false,
                "hunt",
            ));
        }
        let path = tree.path_to(idx(m.pos)).filter(|p| p.len() >= 2)?;
        Some(self.step(
            w,
            &path[..path.len() - 1],
            Thought::new("hunt.go").with("m", m.kind).with("p", p),
            g,
            false,
            "hunt",
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::Est;
    use std::rc::Rc;

    /// An ice monster asleep at the far end of a hall, a sword in the hand, bow and arrows in the
    /// pack.
    fn hall(handy: bool, cursed: Option<bool>) -> World {
        let mut w = World {
            depth: 3,
            max_depth: 3,
            turn: 400,
            handy,
            ..Default::default()
        };
        w.me.pos = (10, 12);
        (w.me.hp, w.me.max_hp, w.me.lvl) = (30, 30, 3);
        (w.me.strength, w.me.max_str) = (16, 16);
        w.me.w_dmg = "4x4".into();
        let m = Rc::make_mut(&mut w.map);
        for x in 10..=24 {
            let i = idx((10, x));
            m.stepok[i] = 1;
            m.walk[i] = 1;
            m.known[i] = 1;
            m.ground[i] = '.';
            m.pch[i] = '.';
        }
        w.monsters.push(Mon {
            ident: 7,
            letter: 'I',
            kind: Some('I'),
            pos: (10, 22),
            visible: true,
            awake: Some(false),
            hp: Est {
                lo: 4.,
                hi: 4.,
                mean: 4.,
            },
            lvl: 1,
            ac: 9,
            dmg: "0x0".into(),
            ..Mon::default()
        });
        let arm = |letter, which, count, hurl: &str, dmg: &str| PackItem {
            letter,
            cls: ')',
            count,
            which: Some(which),
            hurl: Some(hurl.into()),
            dmg: Some(dmg.into()),
            hplus: Some(0),
            dplus: Some(0),
            ..PackItem::default()
        };
        let sword = PackItem {
            in_use: "weapon".into(),
            cursed,
            ..arm('r', 5, 1, "1x2", "4x4")
        };
        w.me.weapon = Some(sword.clone());
        let bow = arm('d', k::BOW, 1, "1x1", "1x1");
        w.pack = vec![sword, bow, arm('e', k::ARROW, 25, "2x3", "1x1")];
        w
    }
    fn hunts(w: &World) -> bool {
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        Strategy::new()
            .sniper_hunt(w, &tree, &HashSet::new())
            .is_some()
    }

    #[test]
    fn a_cursed_sword_is_not_changed_for_the_bow() {
        assert!(hunts(&hall(true, None)));
        assert!(!hunts(&hall(true, Some(true))));
        // The two winners are left as they were.
        assert!(hunts(&hall(false, Some(true))));
    }
}
