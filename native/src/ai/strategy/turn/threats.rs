//! Target selection, encounter groups and the choice between shooting and swapping.
use super::*;
impl Strategy {
    pub fn speed(&self, m: &Mon) -> i32 {
        if m.flies() || m.hasted == Some(true) {
            2
        } else {
            1
        }
    }
    pub fn speed_x(&self, m: &Mon) -> f64 {
        if m.slowed == Some(true) {
            if m.flies() { 1. } else { 0.5 }
        } else {
            f64::from(self.speed(m))
        }
    }
    pub fn hunter<'w>(&self, w: &'w World, tree: &Tree) -> Option<&'w Mon> {
        let need = self.need(w);
        w.monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && m.held != Some(true)
                    && !Self::erratic(m)
            })
            .filter_map(|m| {
                tree.dist_to(idx(m.pos))
                    .filter(|&d| {
                        d <= self.params.hunter_reach && self.duel(w, &[m], true).p_win < need
                    })
                    .map(|d| ((d, m.ident), m))
            })
            .min_by_key(|(key, _)| *key)
            .map(|(_, m)| m)
    }
    pub fn near_hidden_foe(&self, w: &World, spot: Pos) -> bool {
        !self.hidden_foes.is_empty()
            && self.hidden_foes.iter().any(|m| {
                nav::chebyshev(m.pos, spot) <= self.params.hidden_near
                    && self.duel(w, &[m], true).p_win < self.need(w)
            })
    }
    pub fn incoming<'w>(&mut self, w: &'w World, tree: &Tree) -> Vec<&'w Mon> {
        w.monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && !Self::erratic(m)
                    && !nav::can_step(w.map.nav(), w.me.pos, m.pos)
                    && nav::chebyshev(w.me.pos, m.pos) > 1
                    && tree
                        .dist_to(idx(m.pos))
                        .is_some_and(|d| d >= 2 && d <= 1 + self.speed(m))
            })
            .collect()
    }
    pub fn joiners<'w>(&self, w: &'w World, tree: &Tree, adj: &[&Mon]) -> Vec<&'w Mon> {
        w.monsters
            .iter()
            .filter(|m| {
                !adj.contains(m)
                    && m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && !Self::erratic(m)
                    && tree
                        .dist_to(idx(m.pos))
                        .is_some_and(|d| d <= self.params.join_dist)
            })
            .collect()
    }
    pub fn arrives_next(&mut self, tree: Option<&Tree>, m: &Mon) -> bool {
        tree.and_then(|t| t.dist_to(idx(m.pos)))
            .is_some_and(|d| d <= 1 + self.speed(m))
    }
    pub fn close_plan(
        &mut self,
        w: &World,
        order: &[&Mon],
        incoming: &[&Mon],
        join: &[&Mon],
    ) -> (Duel, Strike) {
        let mut ord = order.to_vec();
        ord.extend(join.iter().copied().filter(|m| !order.contains(m)));
        if !Self::bow_in_hand(w) {
            return (self.duel(w, &ord, true), Strike::Hit);
        }
        let foes: Vec<_> = order.iter().map(|m| m.foe()).collect();
        let foes_d: Vec<_> = ord.iter().map(|m| m.foe()).collect();
        let mut group = foes.clone();
        group.extend(incoming.iter().map(|m| m.foe()));
        group.extend(
            join.iter()
                .filter(|m| !order.contains(m) && !incoming.contains(m))
                .map(|m| m.foe()),
        );
        let pre: Vec<_> = foes.iter().collect();
        let opts = DuelOptions {
            pre: &pre,
            ..Default::default()
        };
        let mut best = Self::bow_kit(w).map(|(b, a)| {
            let mut f = Self::shoot_fighter(w, b, a);
            f = self.items_fighter(w, f);
            (
                k::duel(&f, &group, Default::default()).p_win,
                k::duel(&f, &foes_d, Default::default()),
                Strike::Shoot(a.letter),
            )
        });
        if let Some(mw) = self.melee_weapon(w) {
            let mut f = Self::weapon_fighter(w, mw);
            f = self.items_fighter(w, f);
            let pg = k::duel(&f, &group, opts).p_win;
            if best.is_none_or(|(p, _, _)| pg > p + 0.) {
                let d = k::duel(&f, &foes_d, opts);
                best = Some((pg, d, Strike::Swap(mw.letter)));
            }
        }
        best.map_or_else(
            || (self.duel(w, &ord, true), Strike::Hit),
            |(_, d, m)| (d, m),
        )
    }
    pub fn strike(&self, w: &World, tgt: &Mon, how: Strike, th: Thought) -> Decision {
        let dir = nav::dir_key(w.me.pos, tgt.pos).expect("adjacent attack");
        let goal = Goal::numbered("mon", tgt.ident);
        let p = th.args.get("p").cloned().unwrap_or(0.into());
        match how {
            Strike::Hit => decision(
                Intent::Attack {
                    dir,
                    target: Some(tgt.ident),
                },
                th,
                Some(goal),
                false,
                "fight",
            ),
            Strike::Shoot(letter) => decision(
                Intent::Throw {
                    dir,
                    letter,
                    target: Some(tgt.ident),
                },
                Thought::new("fight.shoot").with("m", tgt.kind).with("p", p),
                Some(goal),
                false,
                "fight",
            ),
            Strike::Swap(letter) => decision(
                Intent::Wield(letter),
                Thought::new("arm.melee_fight")
                    .with("m", tgt.kind)
                    .with("p", p),
                Some(letter_goal("arm", letter)),
                false,
                "fight",
            ),
        }
    }
    pub fn bow_targets<'w>(&self, w: &'w World, tree: &Tree, reach: i32) -> Vec<&'w Mon> {
        w.monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && !Self::erratic(m)
                    && (2..=reach).contains(&nav::chebyshev(m.pos, w.me.pos))
                    && tree.dist_to(idx(m.pos)).is_some()
            })
            .collect()
    }
    pub fn group_duel<'w>(
        &mut self,
        w: &'w World,
        tree: &Tree,
        extra: &[&'w Mon],
    ) -> (Duel, Vec<&'w Mon>) {
        let mut grp = self.bow_targets(w, tree, self.params.flee_see);
        let mut ids: HashSet<_> = grp.iter().map(|m| m.ident).collect();
        grp.extend(extra.iter().copied().filter(|m| ids.insert(m.ident)));
        let order = self.order(w, &grp);
        (self.duel(w, &order, true), order)
    }
    pub(super) fn crowd<'w>(
        &self,
        w: &'w World,
        tree: &Tree,
        m: &Mon,
    ) -> (Vec<&'w Mon>, Vec<&'w Mon>) {
        let room = w.rooms.iter().find(|&&r| in_room(m.pos, r));
        let mut sure = Vec::new();
        let mut maybe = Vec::new();
        for o in &w.monsters {
            if o.ident == m.ident || o.disguised || o.held == Some(true) {
                continue;
            }
            let same = room.is_some_and(|&r| in_room(o.pos, r));
            if o.awake != Some(false) {
                if same
                    || (o.targets_me != Some(false)
                        && tree
                            .dist_to(idx(o.pos))
                            .is_some_and(|d| d <= self.params.group_dist))
                {
                    sure.push(o)
                }
            } else if same && self.deep_mean(o) {
                maybe.push(o)
            }
        }
        (sure, maybe)
    }
    pub fn crowd_duel(&mut self, w: &World, tree: &Tree, m: &Mon, first: bool) -> Duel {
        let (mut sure, maybe) = self.crowd(w, tree, m);
        let mut group = vec![m];
        group.extend(self.order(w, &sure));
        let mut d = self.duel(w, &group, first);
        if !maybe.is_empty() {
            sure.extend(maybe);
            group.truncate(1);
            group.extend(self.order(w, &sure));
            let other = self.duel(w, &group, first);
            let j = self.params.sleeper_join;
            d.p_win = (1. - j) * d.p_win + j * other.p_win;
            d.hp_left = (1. - j) * d.hp_left + j * other.hp_left;
        }
        d
    }
}
