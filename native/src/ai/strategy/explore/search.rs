//! Nothing left to explore: walk to the best place for a hidden door and search there.
use super::*;
impl Strategy {
    pub fn explore_search(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        why: &str,
        min_conf: f64,
    ) -> Option<Decision> {
        let lm = &w.map;
        let mut opt = SearchOptions::default();
        opt.blocked = blocked.iter().copied().collect();
        let plan = lm.search_plan(w.me.pos, &[], &opt);
        if plan.is_empty() {
            return None;
        }
        if why == "stairs" {
            if let Some(d) = self.items_read_map(w, self.searched_at.values().sum()) {
                return Some(d);
            }
        }
        let state = lm.search.borrow().clone();
        for cand in plan {
            let spot = cand.spot;
            let conf = cand.confidence;
            let sure = conf >= 1.;
            let g = Goal::at("search", spot);
            if conf < min_conf || bl.contains(&g) && !sure && stage < 3 {
                continue;
            }
            if spot == w.me.pos {
                let mut limit = state
                    .spot_limit
                    .get(&spot)
                    .copied()
                    .unwrap_or(self.params.search_max);
                if sure {
                    limit = limit.max(self.params.search_sure_max);
                }
                let done = self.searched_at.get(&spot).copied().unwrap_or(0);
                let count = self
                    .chunk(w, self.params.search_chunk)
                    .min(limit - done)
                    .max(1);
                let kind = state.spot_kind.get(&spot).copied().unwrap_or('A');
                self.searched_at.insert(spot, done + count);
                let th = if sure {
                    Thought::new("search.only")
                } else {
                    Thought::new(match kind {
                        'B' => "search.door_out",
                        'C' => "search.wall",
                        _ => "search.gap",
                    })
                    .with("n", done + count)
                };
                return Some(dec(Intent::Search(count), th, g, true, "search", None));
            }
            let p = tree.path_to(idx(spot)).or_else(|| {
                nav::path(
                    lm.nav(),
                    idx(w.me.pos),
                    &[idx(spot)],
                    &opt.blocked,
                    &[],
                    Traps::Ok,
                )
            });
            if let Some(p) = p.filter(|p| !p.is_empty()) {
                let n = p.len();
                let th = self.trap_note(w, &p, Thought::new("search.spot").with("n", n));
                let progress = self.closer(&g, n as i32);
                return Some(self.step(w, &p, th, Some(g), progress, "search"));
            }
        }
        None
    }
    // Called only after the ordinary walk failed to yield a step.
    // An ignored or blacklisted but reachable exit is still an exit.
    pub(in crate::ai::strategy) fn relocate_unseen(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
    ) -> Option<Decision> {
        if !Self::stair_trial(w)
            || w.stairs.is_some()
            || w.map.stairs_known
            || [w.me.blind, w.me.confused, w.me.halluc, w.me.held].contains(&Some(true))
            || truth(w.extra.get("unseen_attack"))
            || w.monsters
                .iter()
                .any(|m| nav::chebyshev(w.me.pos, m.pos) <= 5)
        {
            return None;
        }
        let scroll = item(w, '?', k::S_TELEP)?;
        let goal = text_goal("return_teleport", scroll.letter);
        if scroll.known != Some(true)
            || bl.contains(&goal)
            || w.map
                .frontiers()
                .iter()
                .any(|&(i, _, _)| i != tree.s && tree.dist.contains(i))
        {
            return None;
        }
        let info = use_info("read", k::SCROLLS[k::S_TELEP as usize]);
        Some(dec(
            Intent::Read(scroll.letter),
            Thought::new("return.relocate"),
            goal,
            false,
            "scroll",
            Some(info),
        ))
    }
}
