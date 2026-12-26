//! Retreat commitments, escape resources and ranged monster approaches.
use super::*;

impl Strategy {
    fn kite_to(
        &mut self,
        w: &World,
        tree: &Tree,
        chasers: &[&Mon],
        goals: &[usize],
    ) -> Option<Vec<usize>> {
        self.kite_to_run(w, tree, chasers, goals).ok()
    }
    fn kite_to_run(
        &mut self,
        w: &World,
        tree: &Tree,
        chasers: &[&Mon],
        goals: &[usize],
    ) -> Result<Vec<usize>, &'static str> {
        let mut all = self.stair_chasers(w, tree, chasers);
        if all.is_empty() {
            all = chasers.to_vec()
        }
        all = self.still_drop(w, &all);
        let (cpos, kinds, all) = self.stair_kite_set(w, &all);
        let ids: HashSet<_> = all.iter().map(|m| m.ident).collect();
        let occupied: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| !ids.contains(&m.ident))
            .map(|m| idx(m.pos))
            .collect();
        let blocked: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| m.awake == Some(false))
            .map(|m| idx(m.pos))
            .collect();
        let leave_trap = Self::stair_trial(w) && w.map.known_trap(idx(w.me.pos));
        nav::kite_run(
            w.map.nav(),
            idx(w.me.pos),
            goals,
            &cpos,
            &kinds,
            &blocked,
            &occupied,
            self.params.kite_depth,
            self.params.kite_states as usize,
            leave_trap,
        )
    }
    pub(super) fn landing(
        &mut self,
        w: &World,
        tree: &Tree,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        let come: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && m.held != Some(true)
                    && !Self::erratic(m)
                    && tree
                        .dist_to(idx(m.pos))
                        .is_some_and(|d| d <= self.params.stair_chase)
            })
            .collect();
        if come.is_empty() {
            return None;
        }
        let order = self.order(w, &come);
        let p = self.duel(w, &order, true).p_win;
        if p >= self.need(w) {
            return None;
        }
        if w.stairs.is_some() {
            if self
                .flee_route(w, order[0])
                .0
                .is_some_and(|path| self.strict_ok(w, &come, &path))
            {
                return None;
            }
            if self.stair_usable(w) {
                let ch = self.stair_chasers(w, tree, &order);
                if self
                    .stair_route(w, &ch, blocked)
                    .0
                    .is_some_and(|p| !p.is_empty())
                {
                    return None;
                }
            }
        }
        let adj = order
            .iter()
            .any(|m| nav::can_step(w.map.nav(), w.me.pos, m.pos));
        self.items_rescue(w, &order, p, adj, 2, false)
    }
    pub fn flee(
        &mut self,
        w: &World,
        tree: &Tree,
        chasers: &[&Mon],
        p: i32,
        tgt: &Mon,
        low: bool,
        strict: bool,
        th_id: Option<&str>,
    ) -> Option<Decision> {
        let me = &w.me;
        let leave = |up: bool| {
            decision(
                if up { Intent::Ascend } else { Intent::Descend },
                Thought::new(if up { "flee.ascend" } else { "flee.descend" }),
                Some(Goal::at("flee", w.stairs.expect("at stairs"))),
                false,
                "flee",
            )
        };
        if Self::exit_here(w) {
            if w.amulet {
                return Some(leave(true));
            }
            offer!(self.deep_stay_rescue(w, 2, self.params.stay_p, Some(tree)));
            return Some(leave(false));
        }
        let fast = chasers.iter().any(|m| self.speed_x(m) >= 2.);
        let Some(stairs) = w.stairs else {
            return self.flee_explore(w, tree, chasers, p, tgt, fast);
        };
        let goal = Goal::at("flee", stairs);
        if fast && me.pos != stairs {
            let path = self
                .kite_to(w, tree, chasers, &[idx(stairs)])
                .filter(|p| !p.is_empty())?;
            self.flee_from = Some(tgt.ident);
            self.flee_path = None;
            self.feared.entry(tgt.ident).or_insert(w.turn);
            let progress = self.closer(&goal, path.len() as i32);
            return Some(
                self.step(
                    w,
                    &path,
                    Thought::new("flee.kite")
                        .with("m", tgt.kind)
                        .with("n", path.len()),
                    Some(goal),
                    progress,
                    "flee",
                ),
            );
        }
        if me.pos == stairs {
            if w.amulet {
                return Some(leave(true));
            }
            if !w.amulet {
                offer!(self.deep_stay_rescue(w, 2, self.params.stay_p, Some(tree)));
            }
            return Some(leave(false));
        }
        let mut stair_lock = false;
        if let Some(lock) = self.commitment_from(w, chasers, self.stage) {
            if lock.kind == commitment::ExitKind::Stairs {
                stair_lock = true
            } else {
                offer!(self.step_to_trap(w));
            }
        }
        let (path, mut committed) = self.flee_route(w, tgt);
        if stair_lock {
            if path.is_none() {
                self.commitment.lock = None
            } else if !committed && self.knows_trap_exit(w) {
                committed = true;
            }
        }
        let Some(path) =
            path.filter(|path| !strict || committed || self.strict_ok(w, chasers, path))
        else {
            return self.trap_flee(w, chasers, strict, tgt, p);
        };
        self.flee_from = Some(tgt.ident);
        self.flee_path = Some(path.clone());
        let need = self.need(w);
        self.feared.entry(tgt.ident).or_insert(w.turn);
        for m in chasers {
            if !self.feared.contains_key(&m.ident) && self.duel(w, &[m], true).p_win < need {
                self.feared.insert(m.ident, w.turn);
            }
        }
        let id = th_id.unwrap_or_else(|| if low { "flee.lowhp" } else { "flee.stairs" });
        let mut th = Thought::new(id)
            .with("m", tgt.kind)
            .with("p", p)
            .with("n", path.len());
        if id == "flee.lowhp" && th_id.is_none() {
            th = th.with("hp", me.hp).with("max", me.max_hp)
        }
        self.commit_to_exit(w, "stairs", tgt, idx(stairs), p);
        let progress = self.closer(&goal, path.len() as i32);
        Some(self.step(w, &path, th, Some(goal), progress, "flee"))
    }
    fn flee_explore(
        &mut self,
        w: &World,
        tree: &Tree,
        chasers: &[&Mon],
        p: i32,
        tgt: &Mon,
        fast: bool,
    ) -> Option<Decision> {
        if let Some(d) = self.trap_flee(w, chasers, false, tgt, p) {
            return Some(d);
        }
        if fast || chasers.iter().any(|m| kind(m) == 'D') {
            return None;
        }
        if p >= Self::pct(self.params.flee_explore_max) && !(kind(tgt) == 'I') {
            return None;
        }
        let goals: Vec<_> = w
            .map
            .frontiers()
            .into_iter()
            .filter(|(_, k, _)| *k != "mon")
            .map(|(c, _, _)| c)
            .collect();
        if goals.is_empty() {
            return None;
        }
        let path = self
            .kite_to_run(w, tree, chasers, &goals)
            .ok()
            .filter(|p| !p.is_empty())?;
        self.flee_from = Some(tgt.ident);
        self.flee_path = None;
        self.feared.entry(tgt.ident).or_insert(w.turn);
        let g = Goal::at("flee", pos(*path.last()?));
        let progress = self.closer(&g, path.len() as i32);
        Some(
            self.step(
                w,
                &path,
                Thought::new("flee.explore")
                    .with("m", tgt.kind)
                    .with("p", p)
                    .with("n", path.len()),
                Some(g),
                progress,
                "flee",
            ),
        )
    }
    pub fn trap_flee(
        &mut self,
        w: &World,
        chasers: &[&Mon],
        strict: bool,
        tgt: &Mon,
        p: i32,
    ) -> Option<Decision> {
        let mut danger = HashSet::new();
        for m in &w.monsters {
            if m.awake == Some(false) {
                danger.insert(idx(m.pos));
            } else {
                danger.extend(routes::around(m.pos))
            }
        }
        danger.remove(&idx(w.me.pos));
        for (tk, id) in [
            (tether::T_DOOR, "flee.trapdoor"),
            (tether::T_TELEP, "flee.teleport_trap"),
        ] {
            if tk == tether::T_DOOR && !self.tether_trapdoor_ok(w) {
                continue;
            }
            let Some(path) =
                tether::trap_route(w, &routes::list(&danger), tk).filter(|p| !p.is_empty())
            else {
                continue;
            };
            if strict && !self.strict_ok(w, chasers, &path) {
                continue;
            }
            self.flee_from = Some(tgt.ident);
            self.flee_path = None;
            self.feared.entry(tgt.ident).or_insert(w.turn);
            let cell = *path.last()?;
            self.commit_to_exit(w, tk, tgt, cell, p);
            if path.len() == 1
                && let Some(lock) = self.commitment.lock.as_mut()
            {
                lock.onto = true
            }
            let progress = self.closer(&Goal::numbered("flee", cell as i32), path.len() as i32);
            return Some(
                self.step(
                    w,
                    &path,
                    Thought::new(id)
                        .with("m", tgt.kind)
                        .with("p", p)
                        .with("n", path.len()),
                    Some(Goal::at("flee", pos(cell))),
                    progress,
                    "flee",
                ),
            );
        }
        None
    }
    pub(super) fn ranged(
        &mut self,
        w: &World,
        tree: &Tree,
        targets: &[&Mon],
        bl: &HashSet<Goal>,
    ) -> Option<Decision> {
        let me = &w.me;
        let &m = targets
            .iter()
            .min_by_key(|m| (nav::chebyshev(m.pos, me.pos), m.ident))?;
        let here = idx(me.pos);
        let dm = nav::dist_map(w.map.nav(), idx(m.pos), &[], &[], true);
        let d = dm
            .get(here)
            .copied()
            .unwrap_or_else(|| nav::chebyshev(m.pos, me.pos));
        let q = k::flame_hit(me.lvl);
        let foes = [m.foe()];
        let mf = self.fighter(w);
        let mut opts = vec![];
        if let Some(s) = w.stairs
            && !m.flies()
            && m.hasted != Some(true)
            && !bl.contains(&Goal::numbered("rflee", m.ident))
        {
            if s == me.pos {
                opts.push((1., "flee"))
            } else if let (Some(path), committed) = self.flee_route(w, m) {
                let n = self.fire_steps(w, m, &path);
                let mut surv = k::py_sum(k::exposure(me.hp, n, q));
                if !committed && !self.strict_ok(w, &[m], &path) {
                    surv *= self.params.ranged_cutoff
                }
                if self.flee_from == Some(m.ident) {
                    surv += 0.05
                }
                opts.push((surv, "flee"));
            }
        }
        if !bl.contains(&Goal::numbered("rgo", m.ident)) {
            opts.push((
                k::duel_mixed(
                    &mf,
                    &k::exposure(me.hp, (d - 1).div_euclid(2), q),
                    &foes,
                    d % 2 == 1,
                    4,
                ),
                "approach",
            ));
        }
        if !bl.contains(&Goal::numbered("rwait", m.ident)) {
            let n = (f64::from((d - 1) * k::DRAGONSHOT) / f64::from(k::DRAGONSHOT - 1))
                .round_ties_even() as i32;
            opts.push((
                k::duel_mixed(&mf, &k::exposure(me.hp, n, q), &foes, true, 4),
                "wait",
            ));
        }
        let (pw, mut how) = opts
            .iter()
            .copied()
            .reduce(|a, b| if b.0 > a.0 { b } else { a })?;
        if opts.iter().all(|v| v.1 != "flee")
            && pw < self.params.dragon_min_p
            && let Some(d) = self.items_rescue(
                w,
                &[m],
                pw,
                nav::can_step(w.map.nav(), me.pos, m.pos),
                2,
                false,
            )
        {
            return Some(d);
        }
        let p = Self::pct(pw.min(1.));
        if how == "flee" {
            offer!(self.flee(w, tree, &[m], p, m, false, false, Some("ranged.flee")));
            how = "approach";
        }
        let mut excluded = HashSet::new();
        for x in &w.monsters {
            if x.awake == Some(false) {
                excluded.insert(idx(x.pos));
            } else if x.ident != m.ident {
                excluded.extend(routes::around(x.pos));
            }
        }
        let moves = nav::moves(w.map.nav(), here, None);
        if how == "approach" {
            let g = Goal::numbered("rgo", m.ident);
            let th = Thought::new("ranged.approach")
                .with("m", m.kind)
                .with("p", p);
            if let Some((_, _, cell)) = moves
                .iter()
                .filter(|j| !excluded.contains(j) && !w.map.trap.contains_key(j))
                .filter_map(|&j| {
                    dm.get(j)
                        .copied()
                        .filter(|&v| v < d)
                        .map(|v| (self.in_fire(w, m.pos, pos(j)), v, j))
                })
                .min()
            {
                let progress = self.closer(&g, d);
                return Some(self.step(w, &[cell], th, Some(g), progress, "ranged"));
            }
            if let Some(path) = tree.path_to(idx(m.pos)).filter(|p| p.len() >= 2) {
                return Some(self.step(w, &path[..path.len() - 1], th, Some(g), false, "ranged"));
            }
        }
        let g = Goal::numbered("rwait", m.ident);
        if self.in_fire(w, m.pos, me.pos)
            && let Some((_, _, cell)) = moves
                .iter()
                .copied()
                .filter(|j| {
                    !excluded.contains(j)
                        && !w.map.trap.contains_key(j)
                        && nav::chebyshev(pos(*j), m.pos) > 1
                        && !self.in_fire(w, m.pos, pos(*j))
                })
                .map(|j| {
                    let v = dm.get(j).copied().unwrap_or(99);
                    ((v - d).abs(), v, j)
                })
                .min()
        {
            return Some(self.step(
                w,
                &[cell],
                Thought::new("ranged.dodge").with("m", m.kind),
                Some(g),
                false,
                "ranged",
            ));
        }
        Some(decision(
            Intent::Search(1),
            Thought::new("ranged.wait").with("m", m.kind).with("p", p),
            Some(g),
            false,
            "ranged",
        ))
    }
}
