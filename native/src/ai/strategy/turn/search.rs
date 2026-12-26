//! Select hidden-door search sites and route to them with the matched plan.
use super::*;
use crate::ai::cognition::map::{SearchOptions, SearchSpot};
impl Strategy {
    pub fn hidden_spots(
        &mut self,
        w: &World,
        goals: &[Pos],
        avoid: &HashSet<usize>,
    ) -> Vec<SearchSpot> {
        let mut base = SearchOptions::default();
        base.blocked = routes::list(avoid);
        let mut no = self.deep_zone_cells(w);
        no.extend(self.doors_to_leave(w));
        if !no.is_empty() {
            let mut o = base.clone();
            o.nospot = no.into_iter().collect();
            let plan = w.map.search_plan(w.me.pos, goals, &o);
            if !plan.is_empty() {
                return plan;
            }
        }
        w.map.search_plan(w.me.pos, goals, &base)
    }
    pub fn search_way(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        goals: &[Pos],
        stage: i32,
        go_id: &str,
        here_id: &str,
        rule: &str,
        map_ok: bool,
        avoid: &HashSet<usize>,
        args: Value,
    ) -> Option<Decision> {
        let plan = self.hidden_spots(w, goals, avoid);
        let mut first = true;
        for s in plan {
            let spot = s.spot;
            let goal = Goal::at("search", spot);
            if !self.hidden_wait_over && self.near_hidden_foe(w, spot) {
                let since = *self.hidden_since.get_or_insert(w.level_turns);
                if stage >= 3 || w.level_turns - since >= self.params.hidden_wait {
                    self.hidden_wait_over = true
                } else {
                    continue;
                }
            }
            let sure = s.confidence >= 1.;
            if bl.contains(&goal) && !sure && stage < 3 {
                continue;
            }
            let limit = if sure {
                self.params.search_sure_max
            } else {
                w.map
                    .search
                    .borrow()
                    .spot_limit
                    .get(&spot)
                    .copied()
                    .unwrap_or(if stage >= 3 {
                        self.params.stuck_search_max
                    } else {
                        self.params.search_max
                    })
            };
            let done = self.searched_at.get(&spot).copied().unwrap_or(0);
            if done >= limit {
                continue;
            }
            if first && map_ok {
                first = false;
                offer!(self.items_read_map(w, self.searched_at.values().sum()));
            }
            if spot == w.me.pos {
                let n = self.chunk(w, self.params.search_chunk).min(limit - done);
                self.searched_at.insert(spot, done + n);
                return Some(decision(
                    Intent::Search(n),
                    with_args(Thought::new(here_id), &args),
                    Some(goal),
                    true,
                    rule,
                ));
            }
            let mut path = tree.path_to(idx(spot));
            if path.is_none() {
                let mut blocks: HashSet<_> = blocked.union(avoid).copied().collect();
                path = nav::path(
                    w.map.nav(),
                    idx(w.me.pos),
                    &[idx(spot)],
                    &routes::list(&blocks),
                    &[],
                    Traps::Ok,
                );
                if path.is_none() {
                    let scrolls = self.items_avoid_cells(w);
                    if !scrolls.is_empty() {
                        blocks.retain(|c| !scrolls.contains(c));
                        path = nav::path(
                            w.map.nav(),
                            idx(w.me.pos),
                            &[idx(spot)],
                            &routes::list(&blocks),
                            &[],
                            Traps::Ok,
                        );
                    }
                }
            }
            if let Some(path) = path.filter(|p| !p.is_empty()) {
                let progress = self.closer(&goal, path.len() as i32);
                return Some(self.step(
                    w,
                    &path,
                    with_args(Thought::new(go_id).with("n", path.len()), &args),
                    Some(goal),
                    progress,
                    rule,
                ));
            }
        }
        None
    }
    pub(super) fn search_items(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        let mut cands = self.items.unreach.clone();
        cands.retain(|(value, it)| {
            *value >= self.params.item_search_value && !bl.contains(&Goal::at("item", it.pos))
        });
        cands.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.pos.cmp(&b.1.pos)));
        for (_, it) in cands.into_iter().take(self.params.item_searches as usize) {
            let args = Value::fields([("it", items::item_arg(it.cls, it.which).into())]);
            offer!(self.search_way(
                w,
                tree,
                bl,
                blocked,
                &[it.pos],
                0,
                "search.item",
                "search.item_here",
                "search_item",
                false,
                &HashSet::new(),
                args
            ));
        }
        None
    }
}
fn with_args(mut th: Thought, args: &Value) -> Thought {
    if let Value::Object(fields) = args {
        for (k, v) in fields {
            th.args.set(k, v.clone())
        }
    }
    th
}
