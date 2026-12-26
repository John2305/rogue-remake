//! Fighting, waiting and resting on the stairs, where one key ends the fight.
use super::*;
impl Strategy {
    pub(super) fn stair_deep_rescue(
        &mut self,
        w: &World,
        min_p: f64,
        stage: i32,
        tree: Option<&Tree>,
    ) -> Option<Decision> {
        self.deep_stay_rescue(w, stage, min_p, tree)
    }
    // Same cutoff as waiting on the stairs. The payoff is finishing the
    // fight while keeping a safe exit, not just winning a fight to the death.
    fn safe_stair_kill(&self, w: &World, order: &[&Mon]) -> f64 {
        let foes = order.iter().map(|m| m.foe()).collect::<Vec<_>>();
        let bursts = order
            .iter()
            .map(|m| {
                k::burst(
                    kind(m),
                    &m.dmg,
                    "adj",
                    false,
                    m.hasted == Some(true),
                    m.cancelled == Some(true),
                    self.stair.vf_est,
                )
            })
            .collect::<Vec<_>>();
        let bs: Vec<_> = (0..order.len()).map(|i| bursts[i..].iter().sum()).collect();
        k::stair_duel(&self.fighter(w), &foes, &bs)
    }
    pub fn stair_fight(
        &mut self,
        w: &World,
        tree: &Tree,
        adj: &[&Mon],
        inc: &[&Mon],
    ) -> Option<Decision> {
        if !self.stair_usable(w)
            || Some(w.me.pos) != w.stairs
            || adj.is_empty()
            || no_s1(w)
            || adj.iter().any(|m| kind(m) == 'I')
        {
            return None;
        }
        let order = self.order(w, adj);
        let incoming: Vec<_> = inc.iter().copied().filter(|m| !adj.contains(m)).collect();
        let (du, how) = self.close_plan(w, &order, &incoming, &[]);
        let tgt = order[0];
        let me = &w.me;
        let p = Self::pct(du.p_win);
        if w.amulet && du.p_win < self.params.leave_win {
            return Some(leave(
                w,
                "stairs.return_up",
                "stairs.return_up",
                Some(tgt),
                Value::fields([("p", p.into())]),
            ));
        }
        if !w.amulet
            && me.max_hp > 0
            && (me.hp as f64) < self.params.stair_floor * me.max_hp as f64
            && du.p_win < self.params.stair_floor_p
        {
            if let Some(d) = self.deep_stay_rescue(w, 2, self.params.stay_p, Some(tree)) {
                return Some(d);
            }
            return Some(leave(
                w,
                "stairs.floor",
                "stairs.floor",
                Some(tgt),
                Value::fields([
                    ("hp", me.hp.into()),
                    ("max", me.max_hp.into()),
                    ("p", p.into()),
                ]),
            ));
        }
        let th = Thought::new("stairs.fight")
            .with("m", tgt.kind)
            .with("hp", me.hp)
            .with("max", me.max_hp)
            .with("p", p);
        let mut d = self.strike(w, tgt, how, th.clone());
        if d.thought.id == "stairs.fight" {
            d.thought = th;
            d.rule = "stair".into();
        }
        Some(d)
    }
    pub fn stair_wait(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        early: Option<Decision>,
    ) -> Option<Decision> {
        if !self.stair_usable(w) || Some(w.me.pos) != w.stairs {
            return None;
        }
        self.stair.route = None;
        let come: Vec<_> = self
            .stair_chasers(w, tree, &[])
            .into_iter()
            .filter(|m| !nav::can_step(w.map.nav(), w.me.pos, m.pos))
            .collect();
        if !applies(&come) {
            return None;
        }
        let order = self.order(w, &come);
        let tgt = order[0];
        let p = self.duel(w, &order, true).p_win;
        if w.amulet && p < self.params.leave_win {
            return Some(leave(
                w,
                "stairs.return_up",
                "stairs.return_up",
                Some(tgt),
                Value::fields([("p", Self::pct(p).into())]),
            ));
        }
        if p >= self.params.stair_prefer || no_s1(w) {
            return None;
        }
        let pk = self.safe_stair_kill(w, &order);
        if pk < self.params.stair_fight_min {
            let limit = self.params.stay_p;
            if let Some(d) = self.stair_deep_rescue(w, limit, 2, Some(tree)) {
                return Some(d);
            }
            return Some(leave(
                w,
                "stairs.leave",
                "stairs.leave_up",
                Some(tgt),
                Value::fields([("p", Self::pct(pk).into())]),
            ));
        }
        let goal = Goal::numbered("wait", tgt.ident);
        let count = self.stair.waits.get(&tgt.ident).copied().unwrap_or(0);
        if count >= self.params.stair_wait_max || bl.contains(&goal) {
            return None;
        }
        if early.is_some() {
            return early;
        }
        if let Some(d) = self.bow_shot(w, &come, bl, Some(tree)) {
            return Some(d);
        }
        self.stair.waits.insert(tgt.ident, count + 1);
        Some(decision(
            Intent::Search(1),
            Thought::new("stairs.wait")
                .with("m", tgt.kind)
                .with("p", Self::pct(pk)),
            goal,
            true,
        ))
    }
    pub fn stair_open_way(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        if !self.stair_usable(w) {
            return None;
        }
        let st = w.stairs.unwrap();
        let here = idx(w.me.pos);
        let goal = idx(st);
        let walls = self.walls(w);
        if !self.stair.open_done && self.deep_cut_trapdoor(w).is_some() {
            self.stair.open_done = true;
        }
        if !self.stair.open_done {
            let open = nav::path(
                w.map.nav(),
                here,
                &[goal],
                &walls.iter().copied().collect::<Vec<_>>(),
                &[],
                Traps::Ok,
            )
            .is_some();
            if !open
                && let Some(d) = self.search_way(
                    w,
                    tree,
                    bl,
                    blocked,
                    &[st],
                    0,
                    "stairs.open",
                    "stairs.open_search",
                    "stair",
                    true,
                    &walls,
                    Value::object(),
                )
            {
                return Some(d);
            }
            self.stair.open_done = true;
        }
        if !self.stair.base_done && w.depth >= self.params.stair_first_depth {
            let g = Goal::at("stairs", st);
            let p = tree.path_to(goal).filter(|p| !p.is_empty());
            if w.me.pos == st || p.is_none() || bl.contains(&g) {
                self.stair.base_done = true;
                return None;
            }
            let p = p.unwrap();
            let n = p.len();
            let progress = self.closer(&g, n as i32);
            return Some(self.step(
                w,
                &p,
                Thought::new("stairs.base").with("n", n),
                Some(g),
                progress,
                "stair",
            ));
        }
        None
    }
    pub fn stair_rest_spot(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        if !self.stair_usable(w)
            || w.stairs == Some(w.me.pos)
            || !(self.stair.level_done
                || (w.me.hp as f64) < self.params.stair_rest_low * w.me.max_hp as f64)
        {
            return None;
        }
        let st = w.stairs?;
        let p = tree.path_to(idx(st))?;
        if p.is_empty() || p.len() as i32 > self.params.stair_rest_dist {
            return None;
        }
        let g = Goal::at("rest", st);
        let n = p.len();
        let progress = self.closer(&g, n as i32);
        Some(self.step(
            w,
            &p,
            Thought::new("rest.stairs").with("n", n),
            Some(g),
            progress,
            "stair",
        ))
    }
}
