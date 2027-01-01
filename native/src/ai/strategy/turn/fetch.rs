//! Item priority, detour costs and the amulet pickup ledger.
use super::*;
impl Strategy {
    pub(super) fn fetch(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        only_food: bool,
        blocked: &HashSet<usize>,
        amulet_only: bool,
    ) -> Option<Decision> {
        let full = w.pack_count >= k::MAXPACK;
        let arrows = (w.depth <= self.params.bow_max_depth || self.shot_depth == Some(w.depth))
            && !full
            && !only_food
            && w.pack
                .iter()
                .any(|it| it.cls == ')' && it.which == Some(k::BOW));
        let fetch_max = self.params.arrow_fetch;
        let throw = !full && !only_food && self.shot_depth == Some(w.depth);
        let wanted = if only_food {
            BTreeMap::new()
        } else {
            self.items_wants(w, tree)
        };
        let mut cand = vec![];
        for it in &w.items {
            if amulet_only && it.cls != k::AMULET {
                continue;
            }
            let cell = idx(it.pos);
            let wanted_here = wanted.contains_key(&cell);
            let throwing = it.cls == ')' && matches!(it.which, Some(7 | 4 | 8 | 6));
            let want = if it.cls == k::FOOD && (!full || self.room_for_food(w)) {
                true
            } else if it.cls == k::GOLD && !only_food {
                true
            } else if it.cls == k::AMULET && w.depth >= k::AMULETLEVEL {
                true
            } else if arrows && it.cls == ')' && it.which == Some(k::ARROW) {
                true
            } else {
                (throw && throwing && !wanted_here) || wanted_here
            };
            if !want || bl.contains(&Goal::at("item", it.pos)) || w.mon_at(it.pos).is_some() {
                continue;
            }
            let Some(d) = tree.dist_to(cell) else {
                continue;
            };
            if (it.cls == ')' && it.which == Some(k::ARROW) && d > fetch_max)
                || (throwing
                    && !wanted_here
                    && d > if w.depth < 17 {
                        self.params.ranged_fetch_mid
                    } else {
                        self.params.ranged_fetch_deep
                    })
            {
                continue;
            }
            let rank = if it.cls == k::AMULET {
                0
            } else if wanted_here {
                1
            } else {
                2
            };
            cand.push(((rank, d, it.pos), it));
        }
        cand.sort_by_key(|c| c.0);
        let mut quiet = None;
        let item = {
            let (halo, room) = self.sleeper_zones(w);
            let tether = !only_food;
            let smap = w
                .stairs
                .filter(|_| tether)
                .map(|s| nav::dist_map(w.map.nav(), idx(s), &[], &[], true));
            let mut best = None;
            for (_, it) in cand {
                let cell = idx(it.pos);
                if self.route_blocked(w, tree, cell) {
                    continue;
                }
                if tether
                    && let Some(p) = tree.path_to(cell).filter(|x| !x.is_empty())
                    && !self.tether_fetch_ok(w, tree, it, &p, &halo, &room, smap.as_ref())
                {
                    continue;
                }
                if halo.is_empty() {
                    best = Some(it);
                    break;
                }
                let value = wanted.get(&cell).map_or(0, |x| x.0);
                if let Some(p) = self
                    .quiet_path(
                        w,
                        tree,
                        it,
                        &halo,
                        &room,
                        f64::from(value),
                        blocked,
                        only_food,
                    )
                    .filter(|p| !p.is_empty())
                {
                    best = Some(it);
                    quiet = Some(p);
                    break;
                }
            }
            best?
        };
        let path = quiet
            .or_else(|| tree.path_to(idx(item.pos)))
            .filter(|p| !p.is_empty())?;
        self.tether.note_trip(w);
        let goal = Goal::at("item", item.pos);
        let th = if wanted.contains_key(&idx(item.pos)) {
            offer!(self.items_make_room(w));
            self.items_fetch_thought(item, path.len())
        } else {
            if full && item.cls == k::FOOD {
                offer!(self.items_make_room(w));
                // Something lies here already. Drop it a step further on, if there is one.
                if path.len() < 2 {
                    return None;
                }
            }
            let tid = match item.cls {
                k::FOOD => "get.food",
                k::GOLD => "get.gold",
                k::AMULET => "get.amulet",
                ')' if item.which == Some(k::ARROW) => "get.arrows",
                ')' => "get.thrown",
                _ => unreachable!("fetchable class"),
            };
            Thought::new(tid).with("n", path.len())
        };
        let mut progress = false;
        if item.cls == k::AMULET {
            if !w.amulet {
                progress = self.closer(&goal, path.len() as i32)
            }
        }
        Some(self.step(
            w,
            &path,
            self.trap_note(w, &path, th),
            Some(goal),
            progress,
            "fetch",
        ))
    }
}
