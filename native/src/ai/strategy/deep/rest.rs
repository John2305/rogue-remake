//! Resting on the deep levels: only as long as it is worth the danger.
use super::*;
impl Strategy {
    pub fn deep_rest_cap(&mut self, w: &World, tree: &Tree, ratio: f64) -> Option<RestCap> {
        if w.depth < 22 {
            return None;
        }
        let st = w.stairs?;
        if w.me.pos == st || w.me.levit == Some(true) {
            return None;
        }
        let walls = self.walls(w);
        let blocked: Vec<_> = walls.into_iter().collect();
        let cut = nav::path(
            w.map.nav(),
            idx(w.me.pos),
            &[idx(st)],
            &blocked,
            &[],
            Traps::Ok,
        )
        .is_none();
        let p = tree.path_to(idx(st)).filter(|p| !p.is_empty());
        let crossing = p.as_ref().is_some_and(|p| {
            let (h, r) = self.sleeper_zones(w);
            p.iter().any(|c| h.contains(c) || r.contains(c))
        });
        if amulet(w).is_some() {
            if ratio >= self.params.amulet_rest {
                return Some(RestCap::Skip);
            }
            return Some(RestCap::Rest);
        }
        if cut
            && !w
                .map
                .search_plan(
                    w.me.pos,
                    &[st],
                    &SearchOptions {
                        blocked,
                        ..Default::default()
                    },
                )
                .is_empty()
        {
            if ratio >= self.params.rest_when_cut_off {
                return Some(RestCap::Skip);
            }
            if let Some(d) = self.deep_near_teleport(w, tree) {
                return Some(RestCap::Go(d));
            }
            return Some(RestCap::Rest);
        }
        if crossing {
            if ratio >= self.params.rest_before_crossing {
                return Some(RestCap::Skip);
            }
            return Some(RestCap::Rest);
        }
        None
    }
    fn deep_near_teleport(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let lm = &w.map;
        let here = idx(w.me.pos);
        let mut best = None;
        for &c in &lm.trap_order {
            if lm.trap[&c].0 != Some(4) {
                continue;
            }
            let (y, x) = pos(c);
            if nav::chebyshev(w.me.pos, (y, x)) <= 1 {
                return None;
            }
            for yy in (y - 1).max(1)..=(y + 1).min(22) {
                for xx in (x - 1).max(0)..=(x + 1).min(79) {
                    let p = (yy, xx);
                    let j = idx(p);
                    if j == c
                        || lm.walk[j] == 0
                        || lm.trap.contains_key(&j)
                        || w.mon_at(p).is_some()
                        || w.monsters
                            .iter()
                            .any(|m| m.awake != Some(false) && nav::chebyshev(m.pos, p) <= 1)
                    {
                        continue;
                    }
                    if let Some(d) = tree.dist_to(j).filter(|&d| d <= self.params.rest_near_trap) {
                        if best.is_none_or(|b| (d, j) < b) {
                            best = Some((d, j));
                        }
                    }
                }
            }
        }
        let (_, j) = best?;
        if j == here {
            return None;
        }
        let p = tree.path_to(j).filter(|r| !r.is_empty())?;
        let n = p.len();
        let progress = self.closer(&Goal::numbered("rest_trap", j as i32), n as i32);
        Some(self.step(
            w,
            &p,
            Thought::new("rest.near_trap").with("n", n),
            Some(Goal::at("rest", pos(j))),
            progress,
            "rest",
        ))
    }
}
