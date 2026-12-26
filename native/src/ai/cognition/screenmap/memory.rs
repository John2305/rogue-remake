//! Reconcile visible cells with the remembered terrain under items and monsters.
use super::*;
#[path = "set_order.rs"]
mod set_order;

impl ScreenMap {
    pub(super) fn refresh(&mut self, i: usize) {
        let m = Rc::make_mut(&mut self.map);
        let c = if let Some(it) = self.items.get(&i) {
            it.0
        } else if m.known[i] != 0 {
            m.ground[i]
        } else if m.stood[i] != 0 || m.under_mon.contains(&i) || m.walk[i] != 0 {
            '.'
        } else {
            ' '
        };
        if m.pch[i] != c {
            m.pch[i] = c;
            m.version += 1;
        }
        m.walk[i] = u8::from("#+.%^".contains(c) || k::ITEM_CHARS.contains(c) || m.stood[i] != 0);
        m.stepok[i] = u8::from(!" |-".contains(c));
    }
    fn set_ground(&mut self, i: usize, c: char) -> bool {
        let m = Rc::make_mut(&mut self.map);
        let old = m.ground[i];
        if m.known[i] != 0
            && (old == c
                || !(("-|".contains(old) && "+#".contains(c))
                    || (old == '.' && "^%".contains(c))
                    || (old == '^' && c == '%')))
        {
            return false;
        }
        m.ground[i] = c;
        m.known[i] = 1;
        m.under_mon.remove(&i);
        m.version += 1;
        self.refresh(i);
        true
    }
    /// A newly opened door can be covered by an approaching monster in
    /// the very frame that announces it. Require an actual adjacent change
    /// on the screen. A detected creature behind an unchanged wall, or
    /// merely hearing that some door opened, gives no such permission.
    pub(super) fn covered_door(&mut self, v: &PublicView, hero: Pos) -> bool {
        if self.prev_pos != Some(hero) {
            return false;
        }
        let mut found = false;
        for i in neighbours(idx(hero)) {
            let (y, x) = (i / W, i % W);
            if (y == hero.0 as usize || x == hero.1 as usize)
                && v.visible[i]
                && self.map.known[i] != 0
                && matches!(self.map.ground[i], '-' | '|')
                && self.rows[y][x] == self.map.ground[i]
                && v.screen[y][x].is_ascii_uppercase()
                && !self.mimic_cells.contains(&i)
            {
                found |= self.set_ground(i, '+');
            }
        }
        found
    }
    fn walkable_unknown(&mut self, i: usize) {
        let m = Rc::make_mut(&mut self.map);
        if m.known[i] == 0 && m.walk[i] == 0 {
            m.walk[i] = 1;
            m.version += 1;
            self.refresh(i);
        }
    }
    pub(super) fn stand(&mut self, i: usize, blind: bool) {
        if blind && self.map.stood[i] == 0 {
            self.walkable_unknown(i);
            return;
        }
        let m = Rc::make_mut(&mut self.map);
        if m.stood[i] == 0 {
            m.stood[i] = 1;
            m.near_stood[i] = 1;
            for j in neighbours(i) {
                m.near_stood[j] = 1;
            }
            m.version += 1;
        }
        self.refresh(i);
    }

    pub(super) fn merge(&mut self, v: &PublicView, hero: Pos, halluc: bool, turn: i32) {
        let here = idx(hero);
        let mut changed = BTreeSet::new();
        for y in 1..23 {
            if self.rows[y] != v.screen[y] {
                self.rows[y].clone_from(&v.screen[y]);
                changed.insert(y);
            }
        }
        let entered = v.visible != self.prev_visible
            && v.visible.iter().filter(|b| **b).count() > 9
            && v.visible
                .iter()
                .zip(&self.prev_visible)
                .any(|(&a, &b)| a && !b);
        let near: BTreeSet<_> = neighbours(here).collect();
        let confirm = set_order::confirm_order(hero, &v.visible, entered);
        let mut mask = vec![false; CELLS];
        for &i in &confirm {
            mask[i] = true;
        }
        for &y in &changed {
            for (x, &c) in v.screen[y].iter().enumerate().take(W) {
                let i = y * W + x;
                if c != ' ' && i != here {
                    self.cell(i, c, v.visible[i], halluc, turn, mask[i]);
                }
            }
        }
        for i in confirm {
            if i != here && !changed.contains(&(i / W)) {
                let c = v.screen[i / W][i % W];
                if c != ' ' {
                    self.cell(i, c, v.visible[i], halluc, turn, true);
                }
            }
        }
        for i in self.items.keys().copied().collect::<Vec<_>>() {
            if i == here || !(mask[i] || v.visible[i] && changed.contains(&(i / W))) {
                continue;
            }
            let c = v.screen[i / W][i % W];
            if c.is_ascii_uppercase() {
                self.items.get_mut(&i).unwrap().2 = true;
                continue;
            }
            if k::ITEM_CHARS.contains(c) || c == ' ' && !near.contains(&i) {
                continue;
            }
            self.remove_item(i);
            Rc::make_mut(&mut self.map).version += 1;
            self.refresh(i);
        }
    }
    fn hallucinated_cell(
        &mut self,
        i: usize,
        c: char,
        visible: bool,
        halluc: bool,
        confirm: bool,
    ) -> bool {
        let m = Rc::make_mut(&mut self.map);
        let object = k::ITEM_CHARS.contains(c) || c == '%';
        if halluc {
            if object && visible && m.halu_dirty.insert(i) {
                m.version += 1;
            }
            return false;
        }
        if !m.halu_dirty.contains(&i) {
            return false;
        }
        if object {
            if !confirm {
                return true;
            }
            m.halu_dirty.remove(&i);
            m.version += 1;
        } else if !c.is_ascii_uppercase() {
            m.halu_dirty.remove(&i);
            m.version += 1;
        }
        false
    }
    fn cell(&mut self, i: usize, c: char, visible: bool, halluc: bool, turn: i32, confirm: bool) {
        // Only plain terrain has no per-observation bookkeeping. A dirty
        // square still needs its first sober confirmation.
        if matches!(c, '.' | '#' | '+' | '-' | '|')
            && self.map.known[i] != 0
            && self.map.ground[i] == c
            && !self.map.halu_dirty.contains(&i)
        {
            return;
        }
        if self.mimic_cells.contains(&i) {
            return;
        }
        if c == '%' && !halluc && self.no_stairs.contains(&i) {
            return;
        }
        if self.hallucinated_cell(i, c, visible, halluc, confirm) {
            self.walkable_unknown(i);
            return;
        }
        match c {
            '-' | '|' | '+' | '#' => {
                self.set_ground(i, c);
            }
            '%' => {
                if halluc {
                    self.walkable_unknown(i);
                    return;
                }
                self.set_ground(i, '%');
                if !self.stair_cands.contains(&i) {
                    self.stair_cands.push(i);
                }
                if self.remove_item(i) {
                    Rc::make_mut(&mut self.map).version += 1;
                }
                self.refresh(i);
            }
            '^' => {
                self.set_ground(i, '^');
                if !self.map.known_trap(i) {
                    Rc::make_mut(&mut self.map).set_trap(i, self.trap_kind.get(&i).copied());
                }
            }
            '.' => {
                if self.map.known[i] == 0 && self.map.under_mon.contains(&i) && !visible {
                    return;
                }
                self.set_ground(i, '.');
            }
            item if k::ITEM_CHARS.contains(item) => {
                if halluc {
                    if !self.items.contains_key(&i) {
                        self.walkable_unknown(i);
                    }
                    return;
                }
                if let Some(it) = self.items.get_mut(&i) {
                    if it.0 != c {
                        it.0 = c;
                        Rc::make_mut(&mut self.map).version += 1;
                    }
                    it.1 = turn;
                    if confirm {
                        it.2 = false;
                    }
                } else {
                    self.item_order.push(i);
                    self.items.insert(i, (c, turn, false));
                    Rc::make_mut(&mut self.map).version += 1;
                }
                self.walkable_unknown(i);
                self.refresh(i);
            }
            monster if monster.is_ascii_uppercase() => {
                if let Some(it) = self.items.get_mut(&i) {
                    it.2 = true;
                }
                let m = Rc::make_mut(&mut self.map);
                if m.known[i] == 0 && m.under_mon.insert(i) {
                    m.version += 1;
                    self.walkable_unknown(i);
                    self.refresh(i);
                }
            }
            _ => {}
        }
    }
    fn trap_at(&mut self, i: usize, kind: i32) {
        self.trap_kind.insert(i, kind);
        self.set_ground(i, '^');
        Rc::make_mut(&mut self.map).set_trap(i, Some(kind));
    }
    pub(super) fn traps(&mut self, recs: &[Record], hero: Pos, screen: &[Vec<char>], halluc: bool) {
        for r in recs {
            let kind = match r.id {
                "trap.bear" => k::T_BEAR,
                "trap.sleep" => k::T_SLEEP,
                "trap.arrow.hit" | "trap.arrow.miss" | "trap.arrow.kill" => k::T_ARROW,
                "trap.dart.hit" | "trap.dart.miss" | "trap.dart.kill" => k::T_DART,
                "trap.rust" => k::T_RUST,
                other if other.starts_with("trap.myst") => k::T_MYST,
                _ => continue,
            };
            self.trap_at(idx(hero), kind);
        }
        if let Some(p) = self.prev_pos
            && let Some(d) = direction(&self.keys)
        {
            let t = (p.0 + d.0, p.1 + d.1);
            if p != hero
                && t != hero
                && in_level(t)
                && screen[t.0 as usize][t.1 as usize] == '^'
                && chebyshev(hero, p) > 1
            {
                self.set_ground(idx(t), '^');
                self.trap_at(idx(t), k::T_TELEP);
            }
        }
        let found: Vec<_> = recs.iter().filter(|r| r.id == "search.trap").collect();
        if !halluc && !found.is_empty() {
            let mut new = Vec::new();
            for y in hero.0 - 1..=hero.0 + 1 {
                for x in hero.1 - 1..=hero.1 + 1 {
                    let p = (y, x);
                    if in_level(p)
                        && screen[y as usize][x as usize] == '^'
                        && !self.trap_kind.contains_key(&idx(p))
                    {
                        new.push(idx(p));
                    }
                }
            }
            if new.len() == found.len() {
                for (i, r) in new.into_iter().zip(found) {
                    let Some(t) = sub(r, "trap").and_then(|s| arg_text(s, "s")) else {
                        continue;
                    };
                    if let Some(kind) = TRAPS.iter().position(|&n| n == t) {
                        self.set_ground(i, '^');
                        self.trap_at(i, kind as i32);
                    }
                }
            }
        }
    }
    pub(super) fn rooms_lit(&mut self, p: Pos, visible: &[bool]) {
        let i = idx(p);
        let m = &self.map;
        let c = if m.known[i] != 0 {
            m.ground[i]
        } else if self.items.contains_key(&i) {
            '.'
        } else {
            '?'
        };
        if !".+%^".contains(c) {
            return;
        }
        let s = slot_of(p);
        let (y, x, ye, xe) = slot_box(s);
        if !(y..=ye).contains(&p.0) || !(x..=xe).contains(&p.1) {
            return;
        }
        if visible
            .iter()
            .enumerate()
            .any(|(j, &v)| v && chebyshev(pos(j), p) > 1)
        {
            self.slot_lit.insert(s, true);
        } else if c == '.' {
            self.slot_lit.entry(s).or_insert(false);
        }
    }
}
const TRAPS: [&str; 8] = [
    "a trapdoor",
    "an arrow trap",
    "a sleeping gas trap",
    "a beartrap",
    "a teleport trap",
    "a poison dart trap",
    "a rust trap",
    "a mysterious trap",
];
pub fn rooms_on_screen(m: &mut LevelMap, lit: &BTreeMap<i32, bool>) -> Rooms {
    if let Some((version, rooms)) = &m.rooms_cache
        && *version == m.version
    {
        return rooms.clone();
    }
    let mut boxes = BTreeMap::new();
    for i in W..23 * W {
        if m.known[i] == 0 || !"-|+.^%".contains(m.ground[i]) {
            continue;
        }
        let p = pos(i);
        let s = slot_of(p);
        let (y, x, ye, xe) = slot_box(s);
        if !(y..=ye).contains(&p.0) || !(x..=xe).contains(&p.1) {
            continue;
        }
        let b = boxes.entry(s).or_insert((p.0, p.1, p.0, p.1));
        b.0 = b.0.min(p.0);
        b.1 = b.1.min(p.1);
        b.2 = b.2.max(p.0);
        b.3 = b.3.max(p.1);
    }
    let mut out: Rooms = Default::default();
    for (s, (y, x, ye, xe)) in boxes {
        if ye - y < 1 || xe - x < 1 {
            continue;
        }
        let ground = |p, wall: &str| {
            let i = idx(p);
            m.known[i] != 0 && wall.contains(m.ground[i])
        };
        let sure = ye - y >= 3
            && xe - x >= 3
            && (x..=xe).all(|col| ground((y, col), "-+") && ground((ye, col), "-+"))
            && (y + 1..ye).all(|row| ground((row, x), "|+") && ground((row, xe), "|+"));
        out.0.push((y, x, ye - y + 1, xe - x + 1));
        out.1.push(!lit.get(&s).copied().unwrap_or(false));
        out.2.push(sure);
        out.3.push(s);
    }
    m.rooms_cache = Some((m.version, out.clone()));
    out
}
