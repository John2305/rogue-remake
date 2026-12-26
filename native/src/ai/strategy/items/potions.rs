//! Potions in quiet moments: strength, experience, healing. And naps to save food.
use super::*;
impl Strategy {
    /// A long hallucination can cost a ration. A known poison can clear it
    /// in one turn if no sustain ring interferes. Only consider it when
    /// *all* possible strength losses preserve this hero's combat bonuses.
    pub(in crate::ai::strategy) fn short_recovery(&mut self, w: &World) -> Option<Decision> {
        let me = &w.me;
        if w.amulet
            || !(5..=16).contains(&w.depth)
            || me.halluc != Some(true)
            || [me.blind, me.confused, me.held].contains(&Some(true))
            || w.extra
                .get("halluc_wait_lo")
                .and_then(Value::as_int)
                .unwrap_or(0)
                < 200
            || vflag(&w.extra, "unseen_attack")
            || w.events
                .iter()
                .any(|e| matches!(e.as_str(), "hit" | "miss"))
        {
            return None;
        }
        let constant = (1..=3).all(|n| k::str_value(me.strength) == k::str_value(me.strength - n));
        let dose = if constant
            && me.strength < 16
            && me
                .rings
                .iter()
                .all(|i| i.which.is_some_and(|k| k != k::R_SUSTSTR))
        {
            find(w, '!', &[k::P_POISON])
        } else {
            None
        };
        let it = dose.or_else(|| find(w, '!', &[k::P_XHEAL]))?;
        if self.blacklist.contains(&goal!("quaff", it.letter)) {
            return None;
        }
        let poison = it.which == Some(k::P_POISON);
        let id = if poison { "quaff.flat" } else { "quaff.clear" };
        Some(self.quaff(it, id, Value::object()))
    }
    pub(super) fn quaff(&self, i: &PackItem, id: &str, extra: Value) -> Decision {
        let info = use_info("quaff", k::kind_name('!', i.which));
        let mut th = th!(id,"pot"=>item(i));
        if let Value::Object(args) = extra {
            for (k, v) in args {
                th.args.set(k, v);
            }
        }
        dec(
            Intent::Quaff(i.letter),
            th,
            goal!("quaff", i.letter),
            false,
            "potion",
            Some(info),
        )
    }
    pub(super) fn raise_now(&self, w: &World) -> bool {
        let m = &w.me;
        if m.lvl <= 2 {
            return true;
        }
        if w.depth < self.params.raise_depth && m.lvl < self.params.raise_lvl {
            return false;
        }
        if w.depth >= k::AMULETLEVEL - 2 {
            return true;
        }
        let lo = k::E_LEVELS.get((m.lvl - 2) as usize).copied().unwrap_or(0);
        let hi = k::E_LEVELS.get((m.lvl - 1) as usize).copied().unwrap_or(lo);
        hi <= lo || f64::from(m.exp - lo) <= self.params.raise_fresh * f64::from(hi - lo)
    }
    pub(super) fn potion_upkeep(&mut self, w: &World) -> Option<Decision> {
        let m = &w.me;
        if let Some(i) = find(w, '!', &[k::P_RAISE]) {
            if self.raise_now(w) {
                return Some(self.quaff(i, "quaff.level", fields!("d"=>m.lvl+1)));
            }
        }
        let restore = find(w, '!', &[k::P_RESTORE]);
        let lost = m.strength < m.max_str && k::str_value(m.strength) != k::str_value(m.max_str);
        if let Some(i) = restore {
            if lost && !w.monsters.iter().any(|m| glyph(m) == 'R') {
                return Some(self.quaff(
                    i,
                    "quaff.restore",
                    fields!("a"=>m.strength,"b"=>m.max_str),
                ));
            }
        }
        if let Some(i) = find(w, '!', &[k::P_STRENGTH]) {
            let a = k::str_value(m.strength);
            let b = k::str_value(m.strength + 1);
            if m.strength >= m.max_str
                || (b.0 > a.0 || b.1 > a.1) && !(restore.is_some() && lost)
                || restore.is_none()
            {
                return Some(self.quaff(
                    i,
                    "quaff.strength",
                    fields!("a"=>m.strength,"b"=>m.strength+1),
                ));
            }
        }
        if m.hp >= m.max_hp {
            let i = find(w, '!', &[k::P_HEALING]).or_else(|| find(w, '!', &[k::P_XHEAL]))?;
            if m.lvl <= self.params.heal_early_lvl {
                return Some(self.quaff(i, "quaff.heal_early", Value::object()));
            }
            if count(w, '!', &[k::P_HEALING, k::P_XHEAL]) > self.params.heal_keep {
                return Some(self.quaff(i, "quaff.heal_spare", Value::object()));
            }
        }
        None
    }
    pub(super) fn nap(&mut self, w: &World, t: &Tree) -> Option<Decision> {
        let m = &w.me;
        if m.mon_plus4 == Some(false) {
            if m.hunger.is_empty() && m.food.lo <= f64::from(self.params.eat_before) {
                let i = w.food_items().next()?;
                return Some(dec(
                    Intent::Eat(i.letter),
                    th!("nap.eat"),
                    goal!("eat", i.letter),
                    false,
                    "nap",
                    Some(fields!("nap"=>"eat")),
                ));
            }
            return None;
        }
        let keep = if self.items.nap_goal.is_some() {
            self.params.nap_keep
        } else {
            0
        };
        if m.levit == Some(true)
            || !m.hunger.is_empty()
            || !safe(w, t, self.params.sleep_safe - keep, false)
        {
            self.items.nap_goal = None;
            return None;
        }
        if let Some(i) = find(w, '?', &[k::S_SLEEP]) {
            let info = use_info("read", "sleep");
            return Some(dec(
                Intent::Read(i.letter),
                th!("nap.read"),
                goal!("read", i.letter),
                false,
                "nap",
                Some(info),
            ));
        }
        let traps: Vec<_> = w
            .map
            .trap_order
            .iter()
            .copied()
            .filter(|i| {
                w.map
                    .trap
                    .get(i)
                    .is_some_and(|(kind, _)| *kind == Some(k::T_SLEEP))
            })
            .collect();
        if traps.is_empty() || w.level_turns >= self.params.level_soft_turns {
            return None;
        }
        let here = idx(m.pos);
        if w.stairs.is_some_and(|s| {
            nav::path(w.map.nav(), here, &[idx(s)], &[], &[], nav::Traps::Ok).is_none()
        }) {
            self.items.nap_goal = None;
            return None;
        }
        let blocked = w
            .map
            .trap
            .keys()
            .copied()
            .filter(|i| !traps.contains(i))
            .chain(w.monsters.iter().map(|m| idx(m.pos)))
            .collect::<Vec<_>>();
        let best = traps
            .into_iter()
            .filter_map(|i| nav::path(w.map.nav(), here, &[i], &blocked, &[], nav::Traps::Ok))
            .filter(|p| !p.is_empty())
            .min_by_key(|p| p.len());
        let Some(p) = best.filter(|p| p.len() <= 60) else {
            self.items.nap_goal = None;
            return None;
        };
        let last = *p.last().unwrap();
        self.items.nap_goal = Some(last);
        Some(dec(
            Intent::Step(nav::dir_key(m.pos, nav::pos(p[0]))?),
            th!("nap.trap","n"=>p.len()),
            goal!("nap", last),
            true,
            "nap",
            None,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn a_nap_uses_a_sleep_scroll_or_walks_onto_a_sleeping_trap() {
        for scroll in [true, false] {
            let mut s = Strategy::new();
            let mut w = World::default();
            w.me.pos = (3, 3);
            let here = idx(w.me.pos);
            let next = here + 1;
            let map = Rc::make_mut(&mut w.map);
            for cell in [here, next] {
                map.walk[cell] = 1;
                map.stepok[cell] = 1;
            }
            map.set_trap(next, Some(k::T_SLEEP));
            if scroll {
                w.pack.push(PackItem {
                    cls: '?',
                    letter: 'a',
                    which: Some(k::S_SLEEP),
                    known: Some(true),
                    count: 1,
                    ..PackItem::default()
                });
            }
            let tree = Tree::new(w.map.nav(), here, &[], &[], false);
            let d = s.nap(&w, &tree).unwrap();
            if scroll {
                assert_eq!(d.intent, Intent::Read('a'));
                assert_eq!(s.items.nap_goal, None);
            } else {
                assert_eq!(d.intent, Intent::Step('l'));
                assert_eq!(s.items.nap_goal, Some(next));
            }
        }
    }
}
