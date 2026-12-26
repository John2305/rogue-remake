//! What it may cost to walk past a sleeping monster, and what to do when one cuts off the stairs.
use super::*;
#[derive(Clone)]
pub struct Zone {
    pub price: f64,
    pub halo: HashSet<usize>,
    pub room: HashSet<usize>,
}
fn inside((y, x, h, width): Rect, p: Pos) -> bool {
    (y..y + h).contains(&p.0) && (x..x + width).contains(&p.1)
}
fn room_cells(r: Option<Rect>) -> HashSet<usize> {
    r.into_iter()
        .flat_map(|(y, x, h, w)| (y..y + h).flat_map(move |a| (x..x + w).map(move |b| idx((a, b)))))
        .collect()
}
impl Strategy {
    pub fn deep_door_price(&mut self, w: &World, m: &Mon) -> f64 {
        if w.me.levit == Some(true) || w.me.rings.iter().any(|i| i.which == Some(12)) {
            return 0.;
        }
        let c = kind(m);
        let n = if c == 'D' {
            w.pack
                .iter()
                .map(|i| match (i.cls, i.which) {
                    ('/', Some(k::WS_POLYMORPH | k::WS_TELAWAY | k::WS_CANCEL)) => {
                        i.arm.unwrap_or(0).max(0)
                    }
                    ('?', Some(k::S_HOLD)) => i.count,
                    _ => 0,
                })
                .sum()
        } else {
            tether::hard(w)
        };
        let rows = self.params.door_prices;
        let row = rows
            .iter()
            .find(|(s, _)| s.starts_with(c))
            .or_else(|| rows.iter().find(|(s, _)| *s == "*"))
            .unwrap()
            .1;
        let base = match n {
            ..=0 => row.0,
            1..=2 => row.1,
            3..=5 => row.2,
            _ => row.3,
        };
        f64::from(base) * self.kit_door_mult(w, Some(c))
    }
    pub fn deep_zones(&mut self, w: &World) -> Vec<Zone> {
        let mine = w.rooms.iter().copied().find(|&r| inside(r, w.me.pos));
        let need = self.need(w);
        let mut zones = vec![];
        for m in &w.monsters {
            if m.awake != Some(false)
                || m.held == Some(true)
                || m.disguised
                || kind(m) == 'F'
                || !self.deep_mean(m)
                || self.duel(w, &[m], true).p_win >= need
            {
                continue;
            }
            let mut halo = HashSet::new();
            let (y, x) = m.pos;
            for a in y - 1..=y + 1 {
                for b in x - 1..=x + 1 {
                    halo.extend(nav::ring_cell((a, b)));
                }
            }
            halo.remove(&idx(w.me.pos));
            let r = w
                .rooms
                .iter()
                .copied()
                .find(|&r| inside(r, m.pos))
                .filter(|r| Some(*r) != mine);
            let room = room_cells(r);
            zones.push(Zone {
                price: self.deep_door_price(w, m),
                halo,
                room,
            });
        }
        if w.me.blind != Some(true) && w.me.halluc != Some(true) {
            for m in &w.monsters {
                if kind(m) != 'M'
                    || m.awake == Some(false)
                    || m.cancelled == Some(true)
                    || m.gazed == Some(true)
                    || m.disguised
                {
                    continue;
                }
                if let Some((i, &r)) = w.rooms.iter().enumerate().find(|(_, r)| inside(**r, m.pos))
                {
                    if Some(r) != mine && w.room_dark.get(i) == Some(&false) {
                        let room = room_cells(Some(r));
                        zones.push(Zone {
                            price: self.params.gaze_price,
                            halo: HashSet::new(),
                            room,
                        });
                    }
                }
            }
        }
        zones
    }
    pub fn deep_path_price(&mut self, w: &World, path: &[usize]) -> f64 {
        self.deep_zones(w)
            .into_iter()
            .filter(|z| z.price > 0.)
            .fold(0., |sum, z| {
                sum + f64::from(tether::crossings(path, &z.halo, &z.room)) * z.price
            })
    }
    /// Squares near a sleeping monster that would cost more to pass than it is worth.
    pub fn deep_zone_cells(&mut self, w: &World) -> HashSet<usize> {
        self.deep_zones(w)
            .into_iter()
            .filter(|z| z.price > 0.)
            .flat_map(|z| z.halo)
            .collect()
    }
    pub fn deep_cut_trapdoor(&mut self, w: &World) -> Option<usize> {
        if w.depth < 17 || !self.tether_trapdoor_ok(w) || !self.deep_is_cut(w) {
            return None;
        }
        let (mut a, b) = self.sleeper_zones(w);
        a.extend(b);
        a.extend(w.monsters.iter().map(|m| idx(m.pos)));
        let r = tether::trap_route(w, &a.into_iter().collect::<Vec<_>>(), 0)?;
        let end = *r.last()?;
        self.deep.cut_td = Some((w.depth, end));
        Some(end)
    }
    pub fn deep_cut_threat(&mut self, w: &World, tree: &Tree, adj: &[&Mon]) -> Option<Decision> {
        if w.depth < 17 || !adj.is_empty() || !self.deep_is_cut(w) {
            return None;
        }
        let m = self.hunter(w, tree)?;
        if nav::can_step(w.map.nav(), w.me.pos, m.pos) {
            return None;
        }
        let p = self.duel(w, &[m], true).p_win;
        if let Some(d) = self.trap_flee(w, &[m], true, m, Self::pct(p)) {
            return Some(d);
        }
        if nav::chebyshev(m.pos, w.me.pos) <= self.params.cut_off_near {
            let mut mons: Vec<_> = w
                .monsters
                .iter()
                .filter(|a| {
                    a.awake != Some(false)
                        && a.targets_me != Some(false)
                        && !a.disguised
                        && nav::chebyshev(a.pos, w.me.pos) <= self.params.cut_off_near
                })
                .collect();
            if mons.is_empty() {
                mons.push(m);
            }
            let order = self.order(w, &mons);
            let p = self.duel(w, &order, true).p_win;
            let d = self.items_rescue(w, &order, p, false, 2, false);
            return d;
        }
        None
    }
    pub fn deep_search_on(&mut self, w: &World, tree: &Tree, m: &Mon) -> Option<Decision> {
        if w.depth < 17 || !self.deep_is_cut(w) {
            return None;
        }
        let walls = self.walls(w);
        let st = w.stairs?;
        let plan = self.hidden_spots(w, &[st], &walls);
        let spot = plan.first()?.spot;
        let g = Goal::at("search", spot);
        if w.me.pos == spot {
            *self.searched_at.entry(spot).or_default() += 1;
            return Some(dec(
                Intent::Search(1),
                Thought::new("cut.search_on").with("m", m.kind),
                g,
                true,
                "search",
                None,
            ));
        }
        let p = tree.path_to(idx(spot)).filter(|r| !r.is_empty())?;
        let dist = nav::chebyshev(pos(p[0]), m.pos);
        if dist < nav::chebyshev(w.me.pos, m.pos) || dist <= 1 {
            return None;
        }
        let n = p.len();
        let progress = self.closer(&g, n as i32);
        Some(self.step(
            w,
            &p,
            Thought::new("cut.walk_on").with("m", m.kind).with("n", n),
            Some(g),
            progress,
            "search",
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::nav::CELLS;
    use std::rc::Rc;

    /// A weak hero at (1,3) and a sleeping troll at (1,0), in the top-left corner of a level.
    /// Column -1 is counted as the last column of the row above, never as a cell outside the map.
    #[test]
    fn a_sleeper_in_the_first_column_has_a_halo_inside_the_map() {
        let mut m = LevelMap::new();
        m.depth = 13;
        for x in 0..=6 {
            let i = idx((1, x));
            m.known[i] = 1;
            m.ground[i] = '#';
            m.pch[i] = '#';
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        let mut w = World::default();
        w.depth = 13;
        w.me.pos = (1, 3);
        w.me.hp = 1;
        w.me.max_hp = 12;
        w.monsters.push(Mon {
            ident: 1,
            letter: 'T',
            kind: Some('T'),
            pos: (1, 0),
            visible: true,
            awake: Some(false),
            ..Mon::default()
        });
        w.map = Rc::new(m);
        let mut p = Strategy::new();
        let zones = p.deep_zones(&w);
        assert_eq!(zones.len(), 1);
        let halo = &zones[0].halo;
        assert!(halo.iter().all(|&i| i < CELLS), "{halo:?}");
        let want: HashSet<usize> = [0, 1, 79, 80, 81, 159, 160, 161].into_iter().collect();
        assert_eq!(*halo, want);
    }
}
