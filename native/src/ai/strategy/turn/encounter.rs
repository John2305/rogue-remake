//! Combat and pursuit in first-applicable-rule order.
use super::*;
impl Strategy {
    pub(super) fn encounter(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        awake: &[&Mon],
        threats: &[&Mon],
        inc: &[&Mon],
        mut need: f64,
    ) -> Option<Decision> {
        let me = &w.me;
        if awake.is_empty() && self.heal.walking() {
            offer!(self.heal_walk(w, tree));
        }
        if !awake.is_empty() {
            offer!(self.kit_scare_step(w, awake));
            offer!(self.stair_fight(w, tree, awake, inc));
            offer!(self.kit_hit_run(w, tree, awake));
            offer!(self.heal_walk(w, tree));
            let order = self.order(w, awake);
            let tgt = order[0];
            let join = self.joiners(w, tree, awake);
            let arrivals: Vec<_> = inc.iter().copied().filter(|m| !awake.contains(m)).collect();
            let (d, how) = self.close_plan(w, &order, &arrivals, &join);
            let p = Self::pct(d.p_win);
            let mut ice = None;
            offer!(self.walk_around_ice(w, &order, d.p_win));
            let n = self.ice_odds(&order, d.p_win, need);
            if n > need {
                ice = Some("ice.run")
            }
            need = n;
            offer!(self.stair_retreat(w, tree, &order, d.p_win, blocked));
            offer!(self.items_rescue(w, &order, d.p_win, true, 1, false));
            if d.p_win < need {
                offer!(self.flee(
                    w,
                    tree,
                    if threats.is_empty() { awake } else { threats },
                    p,
                    tgt,
                    ice.is_none() && d.p_win >= self.params.flee,
                    false,
                    ice
                ));
                let stand = if join.is_empty() {
                    self.stand_odds(d.p_win)
                } else {
                    d.p_win
                };
                offer!(self.items_rescue(w, &order, stand, true, 2, false));
                let tid = if d.p_win < self.params.flee {
                    "fight.cornered"
                } else {
                    "fight.risky_stuck"
                };
                return Some(
                    self.strike(
                        w,
                        tgt,
                        how,
                        Thought::new(tid)
                            .with("m", tgt.kind)
                            .with("p", p)
                            .with("hp", me.hp)
                            .with("max", me.max_hp),
                    ),
                );
            }
            offer!(self.items_try_wand(w, &order));
            let tid = if Self::erratic(tgt) {
                "fight.erratic"
            } else if d.p_win >= self.params.fight_ok {
                "fight.attack"
            } else {
                "fight.risky"
            };
            return Some(self.strike(
                w,
                tgt,
                how,
                Thought::new(tid).with("m", tgt.kind).with("p", p),
            ));
        }
        offer!(self.kit_poly_near(w));
        let mut rng: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                k::RANGED.contains(kind(m))
                    && m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && nav::chebyshev(m.pos, me.pos) <= k::BOLT_LENGTH + 1
            })
            .collect();
        if !rng.is_empty() {
            rng.retain(|m| m.room.is_none() || me.room.is_none() || m.room == me.room)
        }
        if !rng.is_empty() {
            rng.retain(|m| m.cancelled != Some(true));
            offer!(self.kit_cancel_dragon(w, &rng));
        }
        if !rng.is_empty() {
            offer!(self.ranged(w, tree, &rng, bl));
        }
        offer!(self.step_to_committed_exit(w, self.stage));
        let (early, early_p) = self.pre_swap(w, inc, bl);
        offer!(self.stair_wait(w, tree, bl, early.clone()));
        let near: Vec<_> = threats
            .iter()
            .copied()
            .filter(|m| nav::chebyshev(m.pos, me.pos) == 2)
            .collect();
        if !near.is_empty() {
            let (d, order) = self.group_duel(w, tree, &near);
            let tgt = self.order(w, &near)[0];
            let pw = early_p.map_or(d.p_win, |p| p.max(d.p_win));
            let p = Self::pct(pw);
            let icy = self.ice_run(w, &near);
            let ice = icy.first().copied();
            if ice.is_none() {
                offer!(self.stair_retreat(w, tree, &order, pw, blocked));
            }
            offer!(self.items_rescue(w, &order, pw, false, 1, false));
            if pw < need || ice.is_some() {
                let target = ice.unwrap_or(tgt);
                offer!(self.flee(
                    w,
                    tree,
                    &near,
                    p,
                    target,
                    pw >= self.params.flee,
                    false,
                    ice.map(|_| "ice.flee")
                ));
                offer!(self.beat(w, &near, p, target));
                if pw < need && ice.is_none() {
                    offer!(self.kit_early(w, tree, &order, pw));
                }
                if pw < need {
                    offer!(self.items_rescue(w, &order, pw, false, 2, false));
                }
            }
            offer!(early);
            offer!(self.bow_shot(w, &near, bl, Some(tree)));
            let goal = Goal::numbered("wait", tgt.ident);
            let n = self.waits.get(&tgt.ident).copied().unwrap_or(0);
            if n < self.params.wait_max && !bl.contains(&goal) {
                if pw < need {
                    offer!(self.deep_search_on(w, tree, tgt));
                }
                self.waits.insert(tgt.ident, n + 1);
                let tid = if Self::erratic(tgt) {
                    "wait.erratic"
                } else {
                    "fight.wait"
                };
                return Some(decision(
                    Intent::Search(1),
                    Thought::new(tid).with("m", tgt.kind),
                    Some(goal),
                    false,
                    "wait",
                ));
            }
        } else {
            offer!(early);
        }
        if self.stair.route.as_ref().is_some_and(|r| !r.is_empty()) {
            offer!(self.stair_keep_retreat(w, tree, blocked));
        }
        if let Some(id) = self.flee_from {
            let fm = w.monsters.iter().find(|m| m.ident == id);
            if let Some(m) = fm
                && m.awake != Some(false)
                && (nav::chebyshev(m.pos, me.pos) <= 8)
            {
                let (du, _) = self.group_duel(w, tree, &[m]);
                let ice = !self.ice_run(w, &[m]).is_empty();
                offer!(self.flee(
                    w,
                    tree,
                    &[m],
                    Self::pct(du.p_win),
                    m,
                    du.p_win >= self.params.flee,
                    nav::chebyshev(m.pos, me.pos) > 2,
                    ice.then_some("ice.flee")
                ));
            }
            self.flee_from = None;
            self.flee_path = None;
        }
        let mut approach =
            self.bow_targets(w, tree, self.params.flee_see.max(self.params.bow_range));
        let far: Vec<_> = approach
            .iter()
            .copied()
            .filter(|m| (3..=self.params.flee_see).contains(&nav::chebyshev(m.pos, me.pos)))
            .collect();
        if !far.is_empty() {
            let (d, order) = self.group_duel(w, tree, &far);
            let mut pw = d.p_win;
            let icy = self.ice_run(w, &far);
            let ice = icy.first().copied();
            if kind(order[0]) == 'I' {
                pw = pw.max(self.ice_shots_p(w, &order))
            }
            if ice.is_none() {
                offer!(self.stair_retreat(w, tree, &order, pw, blocked));
            }
            offer!(self.items_rescue(w, &order, pw, false, 1, false));
            if pw < need || ice.is_some() {
                let tgt = ice.unwrap_or(order[0]);
                let p = Self::pct(pw);
                offer!(self.flee(
                    w,
                    tree,
                    &far,
                    p,
                    tgt,
                    pw >= self.params.flee,
                    true,
                    ice.map(|_| "ice.flee")
                ));
                offer!(self.beat(w, &far, p, tgt));
                if pw < need && ice.is_none() {
                    offer!(self.kit_early(w, tree, &order, pw));
                }
                offer!(self.bow_shot(w, &approach, bl, Some(tree)));
                if pw < need {
                    offer!(self.items_rescue(w, &order, pw, false, 2, false));
                }
                let goal = Goal::numbered("wait", tgt.ident);
                let n = self.far_waits.get(&tgt.ident).copied().unwrap_or(0);
                if n < self.params.wait_far_max && !bl.contains(&goal) {
                    if pw < need {
                        offer!(self.deep_search_on(w, tree, tgt));
                    }
                    self.far_waits.insert(tgt.ident, n + 1);
                    return Some(decision(
                        Intent::Search(1),
                        Thought::new("fight.brace").with("m", tgt.kind).with("p", p),
                        Some(goal),
                        false,
                        "brace",
                    ));
                }
            }
        }
        offer!(self.kit_stealth(w));
        let extra: Vec<_> = self
            .bow_targets(w, tree, self.params.ice_range)
            .into_iter()
            .filter(|m| kind(m) == 'I' && !approach.contains(m))
            .collect();
        approach.extend(extra);
        offer!(self.bow_shot(w, &approach, bl, Some(tree)));
        if Self::bow_in_hand(w) {
            let weapon = self.melee_weapon(w);
            let mut tg = self.bow_targets(w, tree, self.params.bow_range + 3);
            if w.depth > self.params.bow_max_depth {
                tg = self
                    .bow_targets(w, tree, self.params.ice_range + 3)
                    .into_iter()
                    .filter(|m| kind(m) == 'I')
                    .collect();
            }
            let busy = Self::bow_kit(w).is_some() && (!tg.is_empty() || self.ice_busy(w));
            if let Some(it) = weapon
                && !busy
                && !bl.contains(&letter_goal("arm", it.letter))
            {
                return Some(decision(
                    Intent::Wield(it.letter),
                    Thought::new("arm.melee"),
                    Some(letter_goal("arm", it.letter)),
                    false,
                    "arm",
                ));
            }
        }
        None
    }
    pub(super) fn burst_rescue(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let mut hot = vec![];
        let mut total = 0;
        for m in &w.monsters {
            let b = self.stair_burst_of(w, m);
            if b > 0 {
                total += b;
                hot.push(m)
            }
        }
        if hot.is_empty() || total < w.me.hp {
            return None;
        }
        // During a possible slow, preserve the free swing after a
        // silent follow. The normal escape and stairs checks went first.
        if let [m] = hot.as_slice()
            && self.apparent_turn(w, m) == Some(false)
            && let Some(d) = self.kit_hit_run(w, tree, &hot)
        {
            return Some(d);
        }
        offer!(self.heal_walk_first(w, tree));
        let order = self.order(w, &hot);
        let p = self.duel(w, &order, true).p_win;
        let rescue = self.items_rescue(
            w,
            &order,
            p,
            hot.iter()
                .any(|m| nav::can_step(w.map.nav(), w.me.pos, m.pos)),
            3,
            false,
        );
        self.probe_retreat(w, tree, &hot, rescue)
    }

    pub(in crate::ai::strategy) fn probe_retreat(
        &mut self,
        w: &World,
        tree: &Tree,
        hot: &[&Mon],
        rescue: Option<Decision>,
    ) -> Option<Decision> {
        // If a swing went unanswered, try preserving the gap in a
        // desperate fight. Never divert from a known escape or a stair.
        if (w.amulet || w.depth >= k::AMULETLEVEL)
            && rescue
                .as_ref()
                .is_some_and(|r| r.thought.id == "gamble.zap")
            && let [m] = hot
            && self.apparent_turn(w, m) == Some(true)
            && let Some(d) = self.kit_hit_run(w, tree, hot)
            && matches!(d.intent, Intent::Step(_))
        {
            return Some(d);
        }
        rescue
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::model::Est;
    use std::rc::Rc;

    fn exactly(n: f64) -> Est {
        Est {
            lo: n,
            hi: n,
            mean: n,
        }
    }

    /// The hero at one end of a short row, an awake rattlesnake two squares away.
    fn lane() -> World {
        let mut w = World::default();
        w.depth = 4;
        w.max_depth = 4;
        w.me.pos = (10, 12);
        w.me.hp = 36;
        w.me.max_hp = 36;
        w.me.lvl = 4;
        w.me.strength = 17;
        w.me.max_str = 17;
        w.me.w_dmg = "2x4".into();
        w.me.w_hplus = 1;
        w.me.w_dplus = 1;
        w.me.food = exactly(900.);
        let mut map = LevelMap::new();
        for x in 12..=14 {
            let i = idx((10, x));
            map.stepok[i] = 1;
            map.walk[i] = 1;
            map.known[i] = 1;
            map.ground[i] = '.';
            map.pch[i] = '.';
        }
        map.here = Some(idx(w.me.pos));
        map.depth = w.depth;
        w.map = Rc::new(map);
        w.monsters.push(Mon {
            ident: 27,
            letter: 'R',
            kind: Some('R'),
            pos: (10, 14),
            visible: true,
            awake: Some(true),
            targets_me: Some(true),
            hp: exactly(9.),
            lvl: 2,
            ac: 3,
            dmg: "1x6".into(),
            ..Mon::default()
        });
        w.pack.push(PackItem {
            letter: 'd',
            cls: ')',
            which: Some(k::ARROW),
            count: 35,
            ..PackItem::default()
        });
        w
    }

    #[test]
    fn a_silent_follow_can_override_the_emergency_estimate() {
        for (depth, carrier, expected) in [
            (20, false, true),
            (26, false, true),
            (18, true, true),
            (10, true, false),
        ] {
            let mut w = lane();
            w.depth = depth;
            w.amulet = carrier;
            w.turn = 500;
            w.me.hp = 3;
            w.me.pos = (10, 13);
            w.monsters[0].kind = Some('U');
            w.monsters[0].letter = 'U';
            let mut p = Strategy::new();
            let hit = Intent::Attack {
                dir: 'l',
                target: Some(27),
            };
            p.note_beat(&w, &hit);
            w.turn += 1;
            w.events = vec!["miss".into()];
            p.note_beat(&w, &Intent::Step('h'));
            w.me.pos = (10, 12);
            w.monsters[0].pos = (10, 13);
            w.turn += 1;
            w.events.clear();
            let t = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
            assert!(p.stair_burst_of(&w, &w.monsters[0]) >= w.me.hp);
            assert_eq!(p.apparent_turn(&w, &w.monsters[0]) == Some(false), expected);
            if expected {
                assert_eq!(p.burst_rescue(&w, &t).unwrap().intent, hit);
                w.events.push("hit".into());
                assert!(p.apparent_turn(&w, &w.monsters[0]).is_none());
            }
        }
    }

    #[test]
    fn an_enemy_two_squares_away_is_left_to_come_closer() {
        let w = lane();
        let t = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        let threats: Vec<_> = w.monsters.iter().collect();
        let none = HashSet::new();
        let d = Strategy::new()
            .encounter(&w, &t, &HashSet::new(), &none, &[], &threats, &threats, 0.5)
            .unwrap();
        assert_eq!(d.thought.id, "fight.wait");
        assert_eq!(d.intent, Intent::Search(1));
    }
}
