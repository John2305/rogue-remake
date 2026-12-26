//! The way to the amulet from level 26 on, and staying alive on the stairs of the deep levels.
use super::*;
impl Strategy {
    fn deep_quiet_path(
        &self,
        w: &World,
        tree: &Tree,
        target: usize,
        blocked: &HashSet<usize>,
    ) -> Option<Vec<usize>> {
        let path = tree.path_to(target)?;
        if path.is_empty() {
            return Some(path);
        }
        let (halo, room) = self.sleeper_zones(w);
        let mut zone: HashSet<_> = halo.union(&room).copied().collect();
        zone.remove(&target);
        if path.iter().any(|c| zone.contains(c)) {
            zone.extend(blocked);
            if let Some(r) = nav::path(
                w.map.nav(),
                idx(w.me.pos),
                &[target],
                &zone.into_iter().collect::<Vec<_>>(),
                &[],
                Traps::Never,
            )
            .filter(|r| {
                !r.is_empty() && r.len() as i32 - path.len() as i32 <= self.params.tether_route_max
            }) {
                return Some(r);
            }
        }
        Some(path)
    }
    fn deep_sleeper_adjacent(&self, w: &World) -> bool {
        let need = self.need(w);
        w.monsters.iter().any(|m| {
            m.awake == Some(false)
                && m.held != Some(true)
                && !m.disguised
                && self.deep_mean(m)
                && nav::chebyshev(m.pos, w.me.pos) <= 1
                && self.duel(w, &[m], true).p_win < need
        })
    }
    fn deep_chasers<'w>(&self, w: &'w World, tree: &Tree, hunter: Option<&'w Mon>) -> Vec<&'w Mon> {
        let mut out: Vec<_> = w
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
                        .is_some_and(|n| n <= self.params.hunter_reach)
            })
            .collect();
        if let Some(m) = hunter.filter(|m| !out.iter().any(|v| v.ident == m.ident)) {
            out.push(m);
        }
        out
    }
    fn deep_hunt_allow(
        &mut self,
        w: &World,
        tree: &Tree,
        it: &FloorItem,
        h: &Mon,
    ) -> Option<&'static str> {
        let gi = idx(it.pos);
        let d1 = tree.dist_to(gi);
        if let Some(st) = w.stairs {
            let s = idx(st);
            let map = nav::dist_map(w.map.nav(), s, &[], &[], true);
            if let Some((a, &b)) = d1.zip(map.get(gi)) {
                if tree
                    .dist_to(s)
                    .is_some_and(|d0| b <= 1 || a + b - d0 <= self.params.amulet_detour)
                {
                    return Some("onway");
                }
                let chasers = self.deep_chasers(w, tree, Some(h));
                if tree
                    .path_to(gi)
                    .filter(|p| !p.is_empty())
                    .is_some_and(|p| self.strict_ok(w, &chasers, &p))
                {
                    let won = chasers.into_iter().all(|m| {
                        nav::dist_map(w.map.nav(), idx(m.pos), &[], &[], true)
                            .get(s)
                            .is_none_or(|&d| d as f64 > f64::from(a + b) * self.speed_x(m))
                    });
                    if won {
                        return Some("race");
                    }
                }
            }
        }
        (!super::super::outs::out_for(w, h).is_empty()).then_some("outs")
    }
    pub fn deep_first(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        hunter: Option<&Mon>,
    ) -> Option<Decision> {
        if w.depth < k::AMULETLEVEL || w.amulet || stage >= 3 || w.me.levit == Some(true) {
            return None;
        }
        let it = amulet(w)?;
        let goal = Goal::at("item", it.pos);
        if w.mon_at(it.pos).is_some() || bl.contains(&goal) {
            return None;
        }
        if let Some(h) = hunter {
            self.deep
                .hunter_seen
                .get_or_insert((w.level_turns, kind(h)));
        }
        let gi = idx(it.pos);
        let stair = w.stairs.map(idx);
        if w.level_turns > self.params.amulet_wait_turns
            && w.depth < self.params.amulet_max_depth
            && stair.and_then(|s| tree.dist_to(s)).is_some()
        {
            return None;
        }
        let why = if let Some(h) = hunter {
            let why = self.deep_hunt_allow(w, tree, it, h)?;
            self.deep.hunt_ok = Some((w.depth, h.ident));
            Some(why)
        } else {
            None
        };
        let me = &w.me;
        if hunter.is_none()
            && me.max_hp > 0
            && (me.hp as f64) < self.params.amulet_rest * me.max_hp as f64
        {
            if w.monsters.iter().any(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && tree.dist_to(idx(m.pos)).unwrap_or(99) <= self.params.safe_radius
            }) || self.deep_sleeper_adjacent(w)
            {
                return None;
            }
            let busy = w.monsters.iter().any(|m| {
                m.awake != Some(false) && nav::chebyshev(m.pos, me.pos) <= self.params.safe_radius
            });
            let n = if busy {
                1
            } else {
                self.chunk(w, self.params.rest_chunk)
            };
            return Some(dec(
                Intent::Search(n),
                Thought::new("rest.search")
                    .with("hp", me.hp)
                    .with("max", me.max_hp),
                Goal::at("rest", me.pos),
                false,
                "rest",
                None,
            ));
        }
        if tree.dist_to(gi).is_some() {
            let p = self
                .deep_quiet_path(w, tree, gi, blocked)
                .filter(|r| !r.is_empty())?;
            self.stair.base_done = true;
            let n = p.len();
            let t = if let Some(h) = hunter {
                Thought::new("get.amulet_hunted")
                    .with("m", h.kind)
                    .with("n", n)
            } else {
                Thought::new("get.amulet").with("n", n)
            };
            let progress = self.closer(&goal, n as i32);
            return Some(self.step(w, &p, t, Some(goal), progress, "fetch"));
        }
        if nav::path(w.map.nav(), idx(me.pos), &[gi], &[], &[], Traps::Ok).is_some()
            || why == Some("race")
        {
            return None;
        }
        let empty = HashSet::new();
        let ca = self.deep_plan_cost(w, it.pos, &empty)?;
        let limit = if hunter.is_some() {
            self.params.amulet_search_hard
        } else {
            self.params.amulet_search
        };
        if ca > f64::from(limit) && w.depth < self.params.amulet_max_depth {
            return None;
        }
        if let Some(st) = w.stairs {
            if hunter.is_none()
                && self.stair_usable(w)
                && !self.stair.open_done
                && nav::path(w.map.nav(), idx(me.pos), &[idx(st)], &[], &[], Traps::Ok).is_none()
                && self
                    .deep_plan_cost(w, st, &empty)
                    .is_some_and(|cs| cs + f64::from(self.params.amulet_prefer) < ca)
            {
                return None;
            }
        }
        let d = self.search_way(
            w,
            tree,
            bl,
            blocked,
            &[it.pos],
            stage,
            "search.amulet",
            "search.amulet_here",
            "search_item",
            true,
            &empty,
            Value::object(),
        );
        d
    }
    pub fn deep_amulet_gettable(&mut self, w: &World, tree: Option<&Tree>) -> bool {
        if w.amulet || w.depth < k::AMULETLEVEL {
            return false;
        }
        if let Some(it) = amulet(w) {
            return nav::path(
                w.map.nav(),
                idx(w.me.pos),
                &[idx(it.pos)],
                &[],
                &[],
                Traps::Ok,
            )
            .is_some()
                || self
                    .deep_plan_cost(w, it.pos, &HashSet::new())
                    .is_some_and(|c| {
                        c <= f64::from(self.params.amulet_search)
                            || w.depth >= self.params.amulet_max_depth
                    });
        }
        if !self.deep.carry_none {
            if let Some(m) = carrier(w) {
                let own;
                let tree = match tree {
                    Some(t) => t,
                    None => {
                        own = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
                        &own
                    }
                };
                return self.deep_carry_plan(w, tree, m).is_some();
            }
        }
        false
    }
    pub fn deep_stay_rescue(
        &mut self,
        w: &World,
        stage: i32,
        min_p: f64,
        tree: Option<&Tree>,
    ) -> Option<Decision> {
        if w.amulet || w.depth < k::AMULETLEVEL || !self.deep_amulet_gettable(w, tree) {
            return None;
        }
        let mons: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && nav::chebyshev(m.pos, w.me.pos) <= self.params.stair_chase
            })
            .collect();
        if mons.is_empty() {
            return None;
        }
        let order = self.order(w, &mons);
        let p = self.duel(w, &order, true).p_win;
        let adj = order
            .iter()
            .any(|m| nav::can_step(w.map.nav(), w.me.pos, m.pos));
        self.items.min_p1 = min_p;
        let d = self.items_rescue(w, &order, p, adj, stage, true);
        self.items.min_p1 = 0.;
        d
    }
}
