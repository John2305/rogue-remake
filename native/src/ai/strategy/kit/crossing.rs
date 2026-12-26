//! Protect movement across a sleeping monster's territory and before changing floors.
use super::*;
use crate::ai::strategy::tether::{T_DOOR, T_TELEP, crossings};

enum Crossing<'w> {
    Levit(&'w PackItem, usize),
    Cancel(&'w Mon, char, &'w PackItem),
    Poly(&'w Mon, char, &'w PackItem),
}

impl Strategy {
    pub fn kit_post(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        if w.me.levit == Some(true)
            && let Some(d) = self.kit_levit_wait(w, d)
        {
            return Some(d);
        }
        if matches!(d.intent, Intent::Step(_))
            && let Some(d) = self.kit_cross(w, d)
        {
            return Some(d);
        }
        if let Some(d) = self.kit_raise_before(w, d) {
            return Some(d);
        }
        if let Some(d) = self.kit_before_leave(w, d) {
            return Some(d);
        }
        if matches!(d.intent, Intent::Rest(_) | Intent::Search(_)) && d.rule == "rest" {
            return self.kit_poly_near_range(w, 2, 0);
        }
        None
    }
    fn kit_levit_wait(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        let wait = match d.intent {
            Intent::Descend | Intent::Ascend => true,
            Intent::Step(dir) => {
                let nxt = nav::step(w.me.pos, dir)?;
                gpos(d.goal.as_ref()) == Some(nxt)
                    && (gname(d) == "item"
                        || matches!(w.map.trap.get(&idx(nxt)), Some((Some(T_DOOR | T_TELEP), _))))
            }
            _ => false,
        };
        if !wait {
            return None;
        }
        Some(decision(
            Intent::Search(1),
            "levit.wait",
            Value::object(),
            Goal::at("levit", w.me.pos),
            true,
            "levit",
            None,
        ))
    }
    fn kit_cross(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        if !matches!(gname(d), "stairs" | "search" | "item")
            || !matches!(
                d.rule.as_str(),
                "descend" | "fetch" | "search" | "search_item" | "stair" | "up"
            )
        {
            return None;
        }
        if w.me.levit == Some(true)
            || self.kit_wearing_stealth(w)
            || w.monsters.iter().any(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && m.held != Some(true)
                    && nav::chebyshev(m.pos, w.me.pos) <= 8
            })
        {
            return None;
        }
        let goal = gpos(d.goal.as_ref())?;
        if gname(d) == "item" {
            let it = w.items.iter().find(|it| it.pos == goal)?;
            if it.cls != k::AMULET && self.tether_value(w, it) < 15. {
                return None;
            }
        }
        let Intent::Step(dir) = d.intent else {
            return None;
        };
        let nxt = nav::step(w.me.pos, dir)?;
        let ni = idx(nxt);
        let here = idx(w.me.pos);
        let gi = idx(goal);
        let zones: Vec<_> = self
            .deep_zones(w)
            .into_iter()
            .filter(|z| z.price > 0.)
            .collect();
        let halos: Vec<_> = zones
            .iter()
            .filter(|z| (z.room.contains(&ni) && !z.room.contains(&here)) || z.halo.contains(&ni))
            .map(|z| &z.halo)
            .collect();
        if halos.is_empty() {
            return None;
        }
        let cells: HashSet<_> = zones
            .iter()
            .flat_map(|z| z.room.union(&z.halo).copied())
            .collect();
        let blocked: Vec<_> = cells.iter().copied().filter(|&c| c != gi).collect();
        if path(w, here, gi, &blocked, Traps::Ok).is_some_and(|p| !p.is_empty()) {
            return None;
        }
        let levit = w
            .pack
            .iter()
            .filter(|it| it.cls == '!' && it.which == Some(k::P_LEVIT))
            .min_by_key(|it| it.letter)
            .and_then(|pot| {
                let route = path(w, here, gi, &[], Traps::Ok)?;
                if !cells.contains(route.first()?) {
                    return None;
                }
                let span = route.iter().rposition(|c| cells.contains(c))? + 1;
                if span as i32 > self.params.levit_steps {
                    return None;
                }
                let price = zones.iter().fold(0., |sum, z| {
                    sum + f64::from(crossings(&route, &z.halo, &z.room)) * z.price
                });
                if price < self.params.levit_min {
                    return None;
                }
                if w.items
                    .iter()
                    .any(|it| idx(it.pos) != gi && route[..span].contains(&idx(it.pos)))
                {
                    return None;
                }
                Some(Crossing::Levit(pot, span))
            });
        let poly = self.kit_poly_opt(w, &halos);
        let cancel = self
            .kit_cancel_opt(w, &halos)
            .map(|(m, d, i)| Crossing::Cancel(m, d, i));
        let mut options = vec![];
        options.extend(levit);
        options.extend(cancel);
        options.extend(poly.map(|(m, d, i)| Crossing::Poly(m, d, i)));
        let opt = options.into_iter().next()?;
        self.kit.cross_from.clone_from(&d.goal);
        let crossing = |name: &str| {
            Goal(vec![
                GoalPart::Text("cross".into()),
                GoalPart::Text(name.into()),
                GoalPart::Position(nxt),
            ])
        };
        match opt {
            Crossing::Levit(it, n) => {
                let info = use_info("quaff", k::POTIONS[k::P_LEVIT as usize]);
                Some(decision(
                    Intent::Quaff(it.letter),
                    "quaff.levit",
                    args!("n"=>n),
                    crossing("levit"),
                    true,
                    "potion",
                    Some(info),
                ))
            }
            Crossing::Cancel(m, dir, it) | Crossing::Poly(m, dir, it) => {
                let (name, id) = if it.which == Some(k::WS_CANCEL) {
                    ("cancel", "zap.cancel_cross")
                } else {
                    ("poly", "zap.poly_cross")
                };
                let info = use_info(
                    "zap",
                    k::STICKS[it.which.expect("known wand type") as usize],
                );
                Some(decision(
                    Intent::Zap {
                        dir,
                        letter: it.letter,
                        target: Some(m.ident),
                    },
                    id,
                    args!("m"=>m.kind),
                    crossing(name),
                    true,
                    "rescue",
                    Some(info),
                ))
            }
        }
    }
    fn kit_poly_opt<'w>(
        &self,
        w: &'w World,
        halos: &[&HashSet<usize>],
    ) -> Option<(&'w Mon, char, &'w PackItem)> {
        if charges(w, k::WS_POLYMORPH) < self.params.poly_cross {
            return None;
        }
        let wand = w
            .pack
            .iter()
            .filter(|i| i.cls == '/' && i.which == Some(k::WS_POLYMORPH) && i.arm.unwrap_or(0) > 0)
            .min_by_key(|i| i.letter)?;
        for d in directions() {
            if let Some(m) = items::ray_target(w, d, None)
                && m.awake == Some(false)
                && m.held != Some(true)
                && nav::chebyshev(m.pos, w.me.pos) >= 2
                && halos.iter().any(|h| h.contains(&idx(m.pos)))
            {
                return Some((m, d, wand));
            }
        }
        None
    }
    pub fn kit_stealth(&mut self, w: &World) -> Option<Decision> {
        let starving = matches!(w.me.hunger.as_str(), "Weak" | "Faint")
            && w.food_items().next().is_none()
            && !w.amulet;
        if let Some(it) = stealth_ring(w, Some(true)) {
            if !starving {
                return None;
            }
            let hand = if it.in_use == "left" { 'l' } else { 'r' };
            return Some(decision(
                Intent::RemoveRing(hand),
                "ring.off",
                args!("it"=>items::item_arg(it.cls,it.which)),
                gtext("ring", &it.letter.to_string()),
                false,
                "equip",
                None,
            ));
        }
        let it = stealth_ring(w, Some(false))?;
        if starving || (w.depth < self.params.stealth_depth && !w.amulet) {
            return None;
        }
        self.kit_put_on(w, it)
    }
    fn kit_put_on(&mut self, w: &World, it: &PackItem) -> Option<Decision> {
        if !self.ring_fits_return(w, it) {
            return None;
        }
        let worn: Vec<_> = w
            .pack
            .iter()
            .filter(|x| x.cls == '=' && matches!(x.in_use.as_str(), "left" | "right"))
            .collect();
        if worn.len() >= 2 {
            let off = worn
                .iter()
                .copied()
                .filter(|x| x.cursed != Some(true) && x.which != Some(12))
                .map(|x| (self.ring_score(w, x), x))
                .min_by(|a, b| a.0.total_cmp(&b.0).then(a.1.letter.cmp(&b.1.letter)))?
                .1;
            let hand = if off.in_use == "left" { 'l' } else { 'r' };
            return Some(decision(
                Intent::RemoveRing(hand),
                "ring.off",
                args!("it"=>items::item_arg(off.cls,off.which)),
                gtext("ring", &off.letter.to_string()),
                false,
                "equip",
                None,
            ));
        }
        let hand = if worn.iter().any(|x| x.in_use == "left") {
            'r'
        } else {
            'l'
        };
        let info = use_info("wear", "stealth");
        Some(decision(
            Intent::PutOn {
                letter: it.letter,
                hand,
            },
            "ring.on",
            args!("it"=>items::item_arg(it.cls,it.which)),
            gtext("ring", &it.letter.to_string()),
            false,
            "equip",
            Some(info),
        ))
    }
    fn kit_before_leave(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        if matches!(d.rule.as_str(), "flee" | "rescue") {
            return None;
        }
        let next = match d.intent {
            Intent::Ascend => w.depth - 1,
            Intent::Descend => w.depth + 1,
            Intent::Step(dir)
                if w.map
                    .trap
                    .get(&idx(nav::step(w.me.pos, dir)?))
                    .is_some_and(|t| t.0 == Some(T_DOOR)) =>
            {
                w.depth + 1
            }
            _ => return None,
        };
        if next < self.params.stealth_depth && !w.amulet {
            return None;
        }
        let it = stealth_ring(w, Some(false))?;
        if self.kit_wearing_stealth(w)
            || (matches!(w.me.hunger.as_str(), "Weak" | "Faint")
                && w.food_items().next().is_none()
                && !w.amulet)
        {
            return None;
        }
        if w.monsters.iter().any(|m| {
            m.awake != Some(false) && m.held != Some(true) && nav::chebyshev(m.pos, w.me.pos) <= 3
        }) {
            return None;
        }
        if self.stair_burst_now(w).0 >= w.me.hp {
            return None;
        }
        self.kit_put_on(w, it)
    }
}
