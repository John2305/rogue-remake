//! Handle the creature or trap halo blocking a route to the exit.
use super::*;
impl Strategy {
    pub fn blocker_on_way(&self, w: &World, goal: usize, fzone: &HashSet<usize>) -> Option<Mon> {
        let path = nav::path(w.map.nav(), idx(w.me.pos), &[goal], &[], &[], Traps::Ok)?;
        for cell in path {
            if let Some(m) = w.monsters.iter().rev().find(|m| idx(m.pos) == cell) {
                return Some(m.clone());
            }
            if fzone.contains(&cell)
                && let Some(m) = w
                    .monsters
                    .iter()
                    .find(|m| kind(m) == 'F' && nav::chebyshev(m.pos, pos(cell)) <= 1)
            {
                return Some(m.clone());
            }
        }
        None
    }
    pub fn blocker(&mut self, w: &World, tree: &Tree, m: &Mon, mut stage: i32) -> Option<Decision> {
        let me = &w.me;
        if self.block_forced.contains(&m.ident) {
            stage = stage.max(3)
        }
        let first = m.awake == Some(false);
        let mut crowd = vec![m];
        let du = {
            let d = self.crowd_duel(w, tree, m, first);
            let (sure, _) = self.crowd(w, tree, m);
            crowd.extend(self.order(w, &sure));
            d
        };
        let p = Self::pct(du.p_win);
        let need = self.need(w);
        if (m.awake == Some(false) || m.held == Some(true) || kind(m) == 'F')
            && self.duel(w, &[m], true).p_win < self.params.never_block_p
        {
            offer!(self.block_never(w, m, stage));
        }
        if du.p_win < need && (stage >= 3 || me.hp >= me.max_hp) {
            offer!(self.items_rescue(
                w,
                &crowd,
                du.p_win,
                nav::can_step(w.map.nav(), me.pos, m.pos),
                2,
                false
            ));
        }
        let mut force = false;
        let g = Goal::numbered("blocker", m.ident);
        if du.p_win < need && stage < 3 && me.hp >= me.max_hp {
            let since = *self.block_since.entry(m.ident).or_insert(w.level_turns);
            if w.level_turns - since < self.params.block_wait {
                let n = if self.busy(w) {
                    1
                } else {
                    self.chunk(w, self.params.rest_chunk)
                };
                return Some(decision(
                    Intent::Search(n),
                    Thought::new("block.wait").with("m", m.kind).with("p", p),
                    Some(g),
                    true,
                    "blocker",
                ));
            }
            force = true;
        }
        if du.p_win >= need || stage >= 3 || (me.hp >= me.max_hp && force) {
            if nav::can_step(w.map.nav(), me.pos, m.pos) {
                let tid = if du.p_win >= need {
                    "fight.blocker"
                } else {
                    "fight.cornered"
                };
                self.note_blocker_plan(m.ident, "toward");
                return Some(decision(
                    Intent::Attack {
                        dir: nav::dir_key(me.pos, m.pos)?,
                        target: Some(m.ident),
                    },
                    Thought::new(tid).with("m", m.kind).with("p", p),
                    Some(Goal::numbered("mon", m.ident)),
                    false,
                    "blocker",
                ));
            }
            let path = tree.path_to(idx(m.pos)).or_else(|| {
                nav::path(w.map.nav(), idx(me.pos), &[idx(m.pos)], &[], &[], Traps::Ok)
            });
            if let Some(path) = path.filter(|p| p.len() >= 2) {
                self.note_blocker_plan(m.ident, "toward");
                let mut d = self.step(
                    w,
                    &path[..path.len() - 1],
                    Thought::new("fight.blocker").with("m", m.kind).with("p", p),
                    Some(Goal::numbered("mon", m.ident)),
                    false,
                    "blocker",
                );
                if self.block_forced.contains(&m.ident) {
                    d.info = Some(Value::fields([("guard_keep", true.into())]))
                }
                return Some(d);
            }
        }
        if f64::from(me.hp) < self.params.blocker_rest * f64::from(me.max_hp) || me.hp < me.max_hp {
            let near = w.monsters.iter().any(|x| {
                x.awake == Some(true) && nav::chebyshev(x.pos, me.pos) <= self.params.safe_radius
            });
            let n = if near {
                1
            } else {
                self.chunk(w, self.params.rest_chunk)
            };
            return Some(decision(
                Intent::Rest(n),
                Thought::new("rest.blocker")
                    .with("m", m.kind)
                    .with("hp", me.hp)
                    .with("max", me.max_hp),
                Some(g),
                false,
                "blocker",
            ));
        }
        Some(Self::fallback(w))
    }
    fn block_never(&mut self, w: &World, m: &Mon, stage: i32) -> Option<Decision> {
        let pp = Self::pct(self.duel(w, &[m], true).p_win);
        let hard = self.blocker_plan_fixed(m.ident);
        let quiet = (!self.deep_mean(m)) || self.kit_wearing_stealth(w);
        let goal = Goal::numbered("blocker", m.ident);
        if nav::chebyshev(m.pos, w.me.pos) <= 1
            && m.awake == Some(false)
            && m.held != Some(true)
            && !hard
            && !quiet
            && let Some(cell) = self.away_cell(w)
        {
            self.note_blocker_plan(m.ident, "away");
            return Some(self.step(
                w,
                &[cell],
                Thought::new("block.away").with("m", m.kind),
                Some(goal),
                true,
                "blocker",
            ));
        }
        offer!(self.items_block_zap(w, m));
        let since = *self.block_since.entry(m.ident).or_insert(w.level_turns);
        let waited = w.level_turns - since;
        let wait_for = self.params.block_wait;
        if waited >= wait_for || stage >= 3 {
            offer!(self.items_block_teleport(w, m));
        }
        if stage >= 3 || (stage >= 2 && waited >= self.params.block_wait) {
            self.block_forced.insert(m.ident);
            return None;
        }
        let n = if self.busy(w) {
            1
        } else {
            self.chunk(w, self.params.rest_chunk)
        };
        Some(decision(
            Intent::Search(n),
            Thought::new("block.never").with("m", m.kind).with("p", pp),
            Some(goal),
            waited < self.params.block_wait,
            "blocker",
        ))
    }
    pub fn fallback(w: &World) -> Decision {
        decision(
            Intent::Search(1),
            Thought::new("stuck.search"),
            Some(Goal::at("fallback", w.me.pos)),
            false,
            "fallback",
        )
    }
}
