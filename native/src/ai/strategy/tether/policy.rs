//! The price of a detour as the rules see it: is this item worth the way?
use super::super::turn::Strategy;
use super::*;
impl Strategy {
    pub fn tether_trapdoor_ok(&self, w: &World) -> bool {
        !w.amulet && w.depth < k::AMULETLEVEL
    }
    pub fn tether_price(&mut self, w: &World) -> f64 {
        let time = self.kit_mode(w).map(|m| m.time);
        price(w, &self.params, time)
    }
    pub fn tether_value(&self, w: &World, it: &FloorItem) -> f64 {
        value(w, it, &self.params)
    }
    pub fn tether_quiet_route(
        &mut self,
        w: &World,
        path: &[usize],
        blocked: &HashSet<usize>,
        halo: &HashSet<usize>,
        room: &HashSet<usize>,
    ) -> Option<Vec<usize>> {
        let end = *path.last()?;
        let d = crossings(path, halo, room);
        if d == 0 {
            return None;
        }
        let mut avoid = blocked.clone();
        avoid.extend(halo.union(room).copied().filter(|&c| c != end));
        let r = nav::path(
            w.map.nav(),
            idx(w.me.pos),
            &[end],
            &avoid.into_iter().collect::<Vec<_>>(),
            &[],
            Traps::Never,
        )
        .filter(|r| !r.is_empty())?;
        let saved = self.deep_path_price(w, path);
        let allowed = f64::from(self.params.tether_route_max)
            .min(saved / (self.tether_price(w) / 100.).max(0.01));
        if r.len() as f64 - path.len() as f64 <= allowed {
            Some(r)
        } else {
            None
        }
    }
    pub fn tether_fetch_ok(
        &mut self,
        w: &World,
        tree: &Tree,
        it: &FloorItem,
        path: &[usize],
        halo: &HashSet<usize>,
        room: &HashSet<usize>,
        smap: Option<&DistMap>,
    ) -> bool {
        if it.cls == k::AMULET {
            return true;
        }
        if w.depth >= 17 && self.tether.trips >= self.params.tether_trips && !self.tether.away {
            return false;
        }
        let v = self.tether_value(w, it);
        let quote = !(it.cls == k::GOLD && w.depth <= 12) && v > 0.;
        let (door, deep, time) = if quote {
            let (door, deep) = (0., Some(self.deep_path_price(w, path)));
            (door, deep, self.tether_price(w))
        } else {
            (0., None, 0.)
        };
        self.tether.fetch_ok(
            w,
            tree,
            it,
            path,
            halo,
            room,
            smap,
            v,
            time,
            door,
            deep,
            &self.params,
        )
    }
}
