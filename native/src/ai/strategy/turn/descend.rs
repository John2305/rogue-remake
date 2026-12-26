//! Leave the current floor, including alternate routes around blocked stairs.
use super::*;
impl Strategy {
    pub(super) fn descend(
        &mut self,
        w: &World,
        tree: &Tree,
        stage: i32,
        bl: &HashSet<Goal>,
        starving: bool,
        budget: bool,
        blocked: &HashSet<usize>,
        fzone: &HashSet<usize>,
    ) -> Decision {
        choose!(self.items_before_descend(w));
        let Some(stairs) = w.stairs else {
            // No ordinary search or exit remains. Check for a missed
            // passage tip before searching the current square by default.
            if !starving {
                choose!(self.visit_end(w, tree, stage, bl, blocked));
            }
            if !starving {
                choose!(self.retry_exit(w, tree, stage, bl, blocked));
            }
            if !starving {
                choose!(self.search_residual(w, tree, stage, bl, blocked));
            }
            return Self::fallback(w);
        };
        let sidx = idx(stairs);
        let here = idx(w.me.pos);
        self.stair.level_done = true;
        let hunter = self
            .hunter_now
            .and_then(|id| w.monsters.iter().find(|m| m.ident == id));
        if w.me.pos == stairs {
            return decision(
                Intent::Descend,
                Thought::new("stairs.descend").with("d", w.depth + 1),
                Some(Goal::at("stairs", stairs)),
                false,
                "descend",
            );
        }
        let mut path = tree.path_to(sidx);
        if stage < 2 {
            let (halo, room) = self.sleeper_zones(w);
            if self.tether_trapdoor_ok(w) {
                let danger: Vec<_> = blocked.union(&halo).copied().collect();
                if let Some(tr) = tether::trap_route(w, &danger, tether::T_DOOR)
                    .filter(|p| !p.is_empty() && path.as_ref().is_none_or(|q| p.len() < q.len()))
                {
                    let id =
                        if self.deep.cut_td.is_some_and(|(d, _)| d == w.depth) && path.is_none() {
                            "cut.trapdoor"
                        } else {
                            "stairs.trapdoor"
                        };
                    let cell = *tr.last().unwrap();
                    let progress =
                        self.closer(&Goal::numbered("trapdoor", cell as i32), tr.len() as i32);
                    return self.step(
                        w,
                        &tr,
                        Thought::new(id).with("n", tr.len()),
                        Some(Goal::at("stairs", pos(cell))),
                        progress,
                        "descend",
                    );
                }
            }
            if let Some(existing) = path.as_ref().filter(|p| !p.is_empty())
                && let Some(quiet) = self
                    .tether_quiet_route(w, existing, blocked, &halo, &room)
                    .filter(|p| !p.is_empty())
            {
                path = Some(quiet)
            }
        }
        if path.is_none() {
            path = nav::path(
                w.map.nav(),
                here,
                &[sidx],
                &routes::list(blocked),
                &[],
                Traps::Ok,
            )
        }
        if path.is_none() {
            let avoid = self.items_avoid_cells(w);
            if !avoid.is_empty() {
                let b: Vec<_> = blocked
                    .iter()
                    .filter(|c| !avoid.contains(c))
                    .copied()
                    .collect();
                path = nav::path(w.map.nav(), here, &[sidx], &b, &[], Traps::Ok)
            }
        }
        if let Some(path) = path {
            let th = if stage >= 2 {
                Thought::new(if stage == 3 {
                    "stuck.search"
                } else {
                    "stuck.force_descend"
                })
            } else if starving {
                Thought::new("food.none")
            } else if let Some(m) = hunter {
                let p = Self::pct(self.duel(w, &[m], true).p_win);
                self.commit_to_exit(w, "stairs", m, sidx, p);
                Thought::new("stairs.lock")
                    .with("m", m.kind)
                    .with("p", p)
                    .with("n", path.len())
            } else if !budget {
                Thought::new("stairs.budget")
                    .with("t", w.level_turns)
                    .with("n", path.len())
            } else {
                Thought::new("stairs.go").with("n", path.len())
            };
            let g = Goal::at("stairs", stairs);
            let progress = self.closer(&g, path.len() as i32);
            return self.step(
                w,
                &path,
                self.trap_note(w, &path, th),
                Some(g),
                progress,
                "descend",
            );
        }
        if let Some(m) = self.blocker_on_way(w, sidx, fzone) {
            if (m.awake == Some(false) || kind(&m) == 'F')
                && self.duel(w, &[&m], true).p_win < self.need(w)
            {
                let walls = self.walls(w);
                if let Some(d) = self.search_way(
                    w,
                    tree,
                    bl,
                    blocked,
                    &[stairs],
                    stage,
                    "search.go",
                    "search.hidden",
                    "search",
                    true,
                    &walls,
                    Value::object(),
                ) {
                    return d;
                }
            }
            return self
                .blocker(w, tree, &m, stage)
                .expect("blocker returns its fallback");
        }
        let go = if stage >= 3 {
            "stuck.search"
        } else {
            "search.go"
        };
        let search = if stage >= 3 {
            "stuck.search"
        } else {
            "search.hidden"
        };
        let empty = HashSet::new();
        choose!(self.search_way(
            w,
            tree,
            bl,
            blocked,
            &[stairs],
            stage,
            go,
            search,
            "search",
            true,
            &empty,
            Value::object()
        ));
        for spot in self.hidden_spots(w, &[stairs], &empty) {
            if let Some(m) = self.blocker_on_way(w, idx(spot.spot), fzone) {
                choose!(self.blocker(w, tree, &m, stage));
            }
        }
        Self::fallback(w)
    }
}
