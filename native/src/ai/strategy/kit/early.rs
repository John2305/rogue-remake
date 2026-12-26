//! Tools used before the monster arrives, while there is still a step or two between us.
use super::*;
fn dragon(w: &World) -> bool {
    w.monsters.iter().any(|m| {
        glyph(m) == 'D'
            && m.awake != Some(false)
            && m.cancelled != Some(true)
            && nav::chebyshev(m.pos, w.me.pos) <= 6
    })
}
impl Strategy {
    pub fn kit_early(&mut self, w: &World, t: &Tree, order: &[&Mon], p0: f64) -> Option<Decision> {
        if order.is_empty() || w.me.held == Some(true) || w.me.levit == Some(true) {
            return None;
        }
        let need = self.need(w);
        if p0 >= need {
            return None;
        }
        let mut ch = vec![];
        for &m in order {
            if m.awake == Some(false)
                || m.targets_me == Some(false)
                || m.disguised
                || m.held == Some(true)
                || Self::erratic(m)
            {
                continue;
            }
            if nav::can_step(w.map.nav(), w.me.pos, m.pos) {
                return None;
            }
            if t.dist_to(idx(m.pos))
                .is_some_and(|n| n <= self.params.early_steps)
            {
                ch.push(m);
            }
        }
        let m = *ch.first()?;
        if let Some(d) = self.kit_conf_throw(w, &ch) {
            return Some(d);
        }
        if let Some(d) = self.kit_drain_kill(w) {
            return Some(d);
        }
        if let Some(d) = self.kit_scare_back(w, &ch) {
            return Some(d);
        }
        let kind = glyph(m);
        let scare = "GJUVT".contains(kind) || kind == 'D' && m.cancelled == Some(true);
        if scare && ch.len() == 1 && !dragon(w) && self.kit_has(w, '?', k::S_SCARE) {
            return None;
        }
        let mut allow: BTreeSet<String> = [
            "wand.poly",
            "wand.away",
            "wand.drain",
            "wand.slow",
            "wand.bolt",
        ]
        .map(String::from)
        .into();
        if order.iter().all(|x| nav::chebyshev(x.pos, w.me.pos) <= 2) {
            let many = order
                .iter()
                .filter(|x| self.duel(w, &[x], true).p_win < need)
                .count()
                >= 2;
            if many
                || m.cancelled != Some(true)
                    && (kind == 'D' || kind == 'M' && m.gazed != Some(true))
            {
                allow.insert("scroll.hold".into());
            }
        }
        if m.cancelled != Some(true) && (kind == 'D' || kind == 'M' && m.gazed != Some(true)) {
            allow.insert("wand.cancel".into());
        }
        if ch.iter().all(|m| nav::chebyshev(m.pos, w.me.pos) <= 2) {
            allow.insert("potion.haste".into());
        }
        if ch.len() == 1
            && w.me.can_confuse != Some(true)
            && t.dist_to(idx(m.pos))
                .is_some_and(|n| n >= self.params.conf_min && n <= self.params.conf_max)
        {
            allow.insert("scroll.confuse".into());
        }
        if allow.is_empty() {
            return None;
        }
        self.items.allow = Some(allow);
        self.items.entry = Some("e1".into());
        let d = self.items_rescue(w, order, p0, false, 2, false);
        self.items.allow = None;
        self.items.entry = None;
        if let Some(d) = d {
            return Some(d);
        }
        self.kit_aim(w, &ch)
    }
    fn kit_aim(&mut self, w: &World, ch: &[&Mon]) -> Option<Decision> {
        if !w.pack.iter().any(|i| {
            i.cls == '/'
                && i.arm.is_none_or(|n| n > 0)
                && (i.which == Some(k::WS_POLYMORPH) || i.which == Some(k::WS_TELAWAY))
        }) {
            return None;
        }
        let m = ch[0];
        if line(w, m.ident, None).is_some() {
            return None;
        }
        let need = if self.speed(m) >= 2 { 4 } else { 3 };
        let tree = Tree::new(w.map.nav(), idx(m.pos), &[], &[], false);
        for j in move_list(w) {
            let p = pos(j);
            if w.monsters
                .iter()
                .any(|x| x.pos == p || x.awake != Some(false) && nav::chebyshev(p, x.pos) <= 1)
                || w.map.trap.contains_key(&j)
                || tree.dist_to(j).is_none_or(|d| d < need)
                || nav::chebyshev(p, m.pos) < 2
            {
                continue;
            }
            if line(w, m.ident, Some(p)).is_some() {
                return Some(decision(
                    Intent::Step(nav::dir_key(w.me.pos, p)?),
                    "kit.aim",
                    args!("m"=>m.kind),
                    Goal::numbered("kitaim", m.ident),
                    true,
                    "rescue",
                    None,
                ));
            }
        }
        None
    }
    fn kit_scare_back(&mut self, w: &World, order: &[&Mon]) -> Option<Decision> {
        if self.items.dropped_scare.is_empty()
            || !order.iter().any(|m| "GJUVT".contains(glyph(m)))
            || dragon(w)
        {
            return None;
        }
        let here = idx(w.me.pos);
        let occ = w.monsters.iter().map(|m| idx(m.pos)).collect::<Vec<_>>();
        let mut best: Option<(usize, Vec<usize>)> = None;
        for c in self.items.dropped_scare.iter().copied().collect::<Vec<_>>() {
            if c == here || occ.contains(&c) || !self.items_scare_on_floor(w, c) {
                continue;
            }
            let Some(p) = path(w, here, c, &occ, Traps::Never)
                .filter(|p| !p.is_empty() && p.len() as i32 <= self.params.scare_back)
            else {
                continue;
            };
            if !self.strict_ok(w, order, &p) {
                continue;
            }
            if best.as_ref().is_none_or(|(_, b)| p.len() < b.len()) {
                best = Some((c, p));
            }
        }
        let (c, p) = best?;
        let m = order[0];
        let g = Goal::numbered("scare", c as i32);
        if p.len() == 1 {
            self.items.scare_cell = Some(c);
            self.items.scare_since = w.turn;
            return Some(decision(
                Intent::StepOver(nav::dir_key(w.me.pos, pos(c))?),
                "scare.back",
                args!("m"=>m.kind),
                g,
                true,
                "scare",
                None,
            ));
        }
        let prog = self.closer(&g, p.len() as i32);
        Some(self.step(
            w,
            &p,
            Thought {
                id: "scare.back_go".into(),
                args: args!("m"=>m.kind,"n"=>p.len()),
            },
            Some(g),
            prog,
            "scare",
        ))
    }
    pub fn kit_scare_step(&mut self, w: &World, adj: &[&Mon]) -> Option<Decision> {
        if self.items.dropped_scare.is_empty() {
            return None;
        }
        let m = adj
            .iter()
            .copied()
            .find(|m| "GJUVT".contains(glyph(m)) || glyph(m) == 'D' && m.cancelled == Some(true))?;
        if dragon(w) || self.items.dropped_scare.contains(&idx(w.me.pos)) {
            return None;
        }
        let j = move_list(w).into_iter().find(|j| {
            self.items.dropped_scare.contains(j)
                && !w.monsters.iter().any(|m| idx(m.pos) == *j)
                && self.items_scare_on_floor(w, *j)
        })?;
        self.items.scare_cell = Some(j);
        self.items.scare_since = w.turn;
        Some(decision(
            Intent::StepOver(nav::dir_key(w.me.pos, pos(j))?),
            "scare.back",
            args!("m"=>m.kind),
            Goal::numbered("scare", j as i32),
            true,
            "scare",
            None,
        ))
    }
}
