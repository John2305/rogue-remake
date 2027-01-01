//! What is worth picking up, and what to drop when the pack is full.
use super::*;
fn want_potion(k: i32) -> i32 {
    match k {
        k::P_STRENGTH => 25,
        k::P_RESTORE => 10,
        k::P_RAISE => 40,
        k::P_HEALING | k::P_XHEAL | k::P_HASTE => 20,
        _ => 0,
    }
}
fn want_scroll(k: i32) -> i32 {
    match k {
        k::S_ARMOR | k::S_PROTECT | k::S_ENCH => 25,
        k::S_CONFUSE | k::S_TELEP => 20,
        k::S_HOLD | k::S_SCARE => 30,
        _ => 0,
    }
}
impl Strategy {
    pub fn items_class_value(&self, w: &World, i: &FloorItem) -> i32 {
        if w.map.dropped.get(&idx(i.pos)) == Some(&i.cls) {
            return 0;
        }
        match i.cls {
            '!' => 12,
            '?' => 14,
            '=' => 20,
            '/' => 20,
            ']' => 15,
            ')' => 5,
            _ => 0,
        }
    }
    fn floor_value(&self, w: &World, i: &FloorItem) -> i32 {
        let Some(k) = i.which else {
            return self.items_class_value(w, i);
        };
        if i.cls == '=' && k == 12 && i.cursed != Some(true) {
            return self.params.stealth_loot;
        }
        if i.cls == '!' && k == k::P_LEVIT && w.depth >= 13 {
            return self.params.levit_loot;
        }
        match i.cls {
            '!' => {
                if k == k::P_RESTORE && w.me.strength >= w.me.max_str {
                    5
                } else {
                    want_potion(k)
                }
            }
            '?' => {
                let mut v = want_scroll(k);
                if k == k::S_SCARE && i.found == Some(true) {
                    v = 0;
                }
                if k == k::S_REMOVE && find(w, '?', &[k]).is_none() {
                    v = 5;
                }
                if k == k::S_SLEEP && w.me.mon_plus4 == Some(true) && find(w, '?', &[k]).is_none()
                    || k == k::S_MAP
                {
                    v = v.max(20);
                }
                v
            }
            '/' => {
                if lastditch::wand_name(k).is_some() && i.arm.is_none_or(|n| n > 0) {
                    20
                } else {
                    0
                }
            }
            ')' if !matches!(k, k::BOW | k::ARROW)
                && i.dmg.as_ref().is_some_and(|s| !s.is_empty()) =>
            {
                let cur = self
                    .best_weapon(w)
                    .map_or_else(|| equip::base(w), |x| equip::weapon(w, x));
                let new = equip::weapon_fighter(w, i.dmg.as_deref(), i.hplus, i.dplus);
                if self.investment(w, &new) > self.investment(w, &cur) + self.params.gear_margin {
                    30
                } else if equip::future(w, &new)
                    > equip::future(w, &cur) + self.params.gear_carry_margin
                {
                    15
                } else {
                    0
                }
            }
            '=' => self.ring_value(i.which, i.cursed, i.arm),
            ']' if i.arm.is_some_and(|n| {
                n < w
                    .pack
                    .iter()
                    .filter(|x| x.cls == ']')
                    .filter_map(|x| x.arm)
                    .min()
                    .unwrap_or(k::PLAYER_BASE_ARM)
            }) =>
            {
                30
            }
            _ => 0,
        }
    }
    pub fn items_junk<'w>(&mut self, w: &'w World) -> Option<&'w PackItem> {
        let mut picks = [None, None, None];
        let mut pack: Vec<_> = w.pack.iter().collect();
        pack.sort_by_key(|x| x.letter);
        for i in pack {
            if !i.in_use.is_empty() || matches!(i.cls, k::FOOD | k::AMULET) {
                continue;
            }
            let k = i.which;
            if i.cls == '!' && k == Some(k::P_LEVIT) && w.depth >= 13
                || i.cls == '=' && k == Some(12) && i.cursed != Some(true)
            {
                continue;
            }
            let tier = match i.cls {
                '!' if k.is_none() => 2,
                '!' if k.is_some_and(|n| want_potion(n) == 0) => 0,
                '?' if k.is_some() => {
                    let k = k.unwrap();
                    let useful =
                        want_scroll(k) > 0 || k == k::S_SLEEP || k == k::S_REMOVE || k == k::S_MAP;
                    if !useful {
                        0
                    } else {
                        continue;
                    }
                }
                ')' if !matches!(k, Some(k::BOW | k::ARROW))
                    && !self.best_weapon(w).is_some_and(|x| x.letter == i.letter) =>
                {
                    1
                }
                ']' if !self.best_armor(w).is_some_and(|x| x.letter == i.letter) => 1,
                '=' | '/' => {
                    if i.cls == '='
                        && (self.ring_score(w, i) > 0.
                            || self.ring_value(i.which, i.cursed, i.arm) > 0)
                    {
                        continue;
                    }
                    if i.cls == '/'
                        && k.is_some_and(|n| lastditch::wand_name(n).is_some())
                        && i.arm.is_none_or(|a| a > 0)
                    {
                        continue;
                    }
                    if i.cls == '/' && k.is_none() && !trial::tried(w, '/', i) {
                        continue;
                    }
                    2
                }
                _ => continue,
            };
            picks[tier].get_or_insert(i);
        }
        picks.into_iter().flatten().next()
    }
    pub fn items_wants<'w>(
        &mut self,
        w: &'w World,
        t: &Tree,
    ) -> BTreeMap<usize, (i32, &'w FloorItem)> {
        let mut out = BTreeMap::new();
        let need = self.need(w);
        let full = w.pack_count >= k::MAXPACK;
        let junk = !full || self.items_junk(w).is_some();
        for i in &w.items {
            if matches!(i.cls, k::FOOD | k::GOLD | k::AMULET)
                || self.items.dropped_scare.contains(&idx(i.pos))
            {
                continue;
            }
            let v = self.floor_value(w, i);
            if v <= 0 {
                continue;
            }
            if t.dist_to(idx(i.pos)).is_none() {
                self.items.unreach.push((v, i.clone()));
                continue;
            }
            if full && !junk {
                continue;
            }
            if w.monsters.iter().any(|m| {
                nav::chebyshev(m.pos, i.pos) <= self.params.fetch_danger
                    && !"FLN".contains(glyph(m))
                    && self.duel(w, &[m], m.awake != Some(false)).p_win < need
            }) {
                continue;
            }
            out.insert(idx(i.pos), (v, i));
        }
        out
    }
    /// Fewer than two meals left, and room for one more or something useless to drop for it.
    pub fn room_for_food(&mut self, w: &World) -> bool {
        w.handy
            && !w.amulet
            && w.food_items().map(|i| i.count).sum::<i32>() < 2
            && (w.pack_count < k::MAXPACK || self.items_junk(w).is_some())
    }
    pub fn items_make_room(&mut self, w: &World) -> Option<Decision> {
        if w.pack_count < k::MAXPACK {
            return None;
        }
        let j = self.items_junk(w)?;
        if !self.can_drop_here(w) {
            return None;
        }
        let info = use_info("drop", &item(j));
        Some(dec(
            Intent::Drop(j.letter),
            th!("pack.drop","it"=>item(j)),
            goal!("drop", j.letter),
            false,
            "loot",
            Some(info),
        ))
    }
}
