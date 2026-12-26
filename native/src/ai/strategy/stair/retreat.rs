//! Back to the stairs with a monster behind, on a route it cannot cut off.
use super::*;
impl Strategy {
    fn stair_steady(&mut self, w: &World, tgt: &Mon, route: &[usize], new: bool) -> bool {
        let s = &mut self.stair;
        let id = tgt.ident;
        let n = route.len();
        if s.best.get(&id).is_none_or(|&v| n < v) {
            s.best.insert(id, n);
            s.stall.insert(id, 0);
        } else {
            *s.stall.entry(id).or_default() += 1;
        }
        if new && s.prev_cell.is_some() && route.first().copied() == s.prev_cell {
            *s.flips.entry(id).or_default() += 1;
        }
        if s.flips.get(&id).copied().unwrap_or(0) >= self.params.stair_flip_max
            || s.stall.get(&id).copied().unwrap_or(0) >= self.params.stair_stall
        {
            s.no_retreat.insert(id);
            s.prev_cell = None;
            return false;
        }
        s.prev_cell = Some(idx(w.me.pos));
        true
    }
    pub fn stair_route(
        &mut self,
        w: &World,
        chasers: &[&Mon],
        blocked: &HashSet<usize>,
    ) -> (Option<Vec<usize>>, bool) {
        let st = idx(w.stairs.unwrap());
        let here = idx(w.me.pos);
        let map = w.map.nav();
        let (cells, kinds, kept) = self.stair_kite_set(w, chasers);
        let occupied: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| !kept.iter().any(|v| v.ident == m.ident))
            .map(|m| idx(m.pos))
            .collect();
        if let Some(route) = &self.stair.route {
            let start = route.iter().position(|&c| c == here).map_or(0, |j| j + 1);
            let r = &route[start..];
            if r.last() == Some(&st) && nav::kite_ok(map, here, r, &cells, &kinds, &occupied) {
                return (Some(r.to_vec()), false);
            }
        }
        let fast = chasers.iter().any(|m| self.speed_x(m) >= 2.);
        if !fast {
            let (p, _) = self.flee_route(w, chasers[0]);
            if let Some(r) = p.filter(|r| r.last() == Some(&st)) {
                if self.strict_ok(w, chasers, &r) {
                    return (Some(r), true);
                }
            }
        }
        let blocked = blocked.iter().copied().collect::<Vec<_>>();
        let p = nav::kite_path(
            map,
            here,
            &[st],
            &cells,
            &kinds,
            &blocked,
            &occupied,
            self.params.kite_depth,
            self.params.kite_states as usize,
        )
        .filter(|p| !p.is_empty());
        let new = p.is_some();
        (p, new)
    }
    fn stair_retreat_step(&mut self, w: &World, tgt: &Mon, route: Vec<usize>, p: i32) -> Decision {
        self.stair.last_retreat = Some((tgt.ident, self.stair.decisions));
        let goal = Goal::at("stairs", w.stairs.unwrap());
        let n = route.len();
        let progress = self.closer(&goal, n as i32);
        let th = Thought::new("stairs.retreat")
            .with("m", tgt.kind)
            .with("p", p)
            .with("n", n);
        let d = self.step(w, &route, th, Some(goal), progress, "stair");
        self.stair.route = Some(route);
        d
    }
    pub fn stair_retreat(
        &mut self,
        w: &World,
        tree: &Tree,
        order: &[&Mon],
        p: f64,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        if !self.stair_usable(w)
            || w.stairs == Some(w.me.pos)
            || p >= self.params.stair_prefer
            || !applies(order)
        {
            return None;
        }
        let target = order[0];
        if self.stair.no_retreat.contains(&target.ident) {
            return None;
        }
        let chasers = self.stair_chasers(w, tree, order);
        if !applies(&chasers) {
            return None;
        }
        if self.stair.route.is_none()
            && self.amulet_on_floor(w).is_some()
            && self
                .stair
                .last_retreat
                .is_some_and(|(id, n)| id == target.ident && self.stair.decisions - n <= 2)
        {
            let times = self.stair.restarts.entry(target.ident).or_default();
            *times += 1;
            if *times >= self.params.retreat_restarts {
                self.stair.no_retreat.insert(target.ident);
                return None;
            }
        }
        if self.stair.route.is_none() {
            self.stair.prev_cell = None;
        }
        let (r, new) = self.stair_route(w, &chasers, blocked);
        let Some(r) = r.filter(|r| !r.is_empty() && self.stair_steady(w, target, r, new)) else {
            self.stair.route = None;
            return None;
        };
        self.stair.route_tgt = Some(target.ident);
        Some(self.stair_retreat_step(w, target, r, Self::pct(p)))
    }
    pub fn stair_keep_retreat(
        &mut self,
        w: &World,
        tree: &Tree,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        if self.stair.route.as_ref().is_none_or(Vec::is_empty)
            || !self.stair_usable(w)
            || w.stairs == Some(w.me.pos)
        {
            self.stair.route = None;
            return None;
        }
        let chasers = self.stair_chasers(w, tree, &[]);
        if !applies(&chasers) {
            self.stair.route = None;
            return None;
        }
        let target = chasers
            .iter()
            .copied()
            .find(|m| Some(m.ident) == self.stair.route_tgt)
            .unwrap_or(chasers[0]);
        {
            if self.stair.no_retreat.contains(&target.ident) {
                self.stair.route = None;
                return None;
            }
            let order = self.order(w, &chasers);
            if self.duel(w, &order, true).p_win >= self.params.stair_prefer {
                self.stair.route = None;
                return None;
            }
        }
        let (r, new) = self.stair_route(w, &chasers, blocked);
        let Some(r) = r.filter(|r| !r.is_empty() && self.stair_steady(w, target, r, new)) else {
            self.stair.route = None;
            return None;
        };
        let order = self.order(w, &chasers);
        let p = Self::pct(self.duel(w, &order, true).p_win);
        Some(self.stair_retreat_step(w, target, r, p))
    }
}
