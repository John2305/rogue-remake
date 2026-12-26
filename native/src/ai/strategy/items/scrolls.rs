//! When to read which known scroll.
use super::*;
impl Strategy {
    pub(super) fn read_item(&mut self, i: &PackItem, id: &str, extra: Value) -> Decision {
        let info = use_info("read", k::kind_name('?', i.which));
        let mut th = th!(id,"scr"=>item(i));
        if let Value::Object(args) = extra {
            for (k, v) in args {
                th.args.set(k, v);
            }
        }
        dec(
            Intent::Read(i.letter),
            th,
            goal!("read", i.letter),
            false,
            "scroll",
            Some(info),
        )
    }
    pub(super) fn scroll_upkeep(&mut self, w: &World) -> Option<Decision> {
        // Nothing below can be read without one of these four scrolls.
        // In particular, avoid pricing the whole armoury a second time
        // just to decide whether to enchant an item.
        find(w, '?', &[k::S_REMOVE, k::S_ARMOR, k::S_PROTECT, k::S_ENCH])?;
        let wp = w.me.weapon.as_ref();
        let ar = w.me.armor.as_ref();
        let stuck = ar
            .filter(|a| a.cursed == Some(true))
            .or_else(|| wp.filter(|p| p.cursed == Some(true)));
        if let (Some(stuck), Some(i)) = (stuck, find(w, '?', &[k::S_REMOVE])) {
            let armor = ar.is_some_and(|a| std::ptr::eq(a, stuck));
            if find(w, '?', &[if armor { k::S_ARMOR } else { k::S_ENCH }]).is_none() {
                return Some(self.read_item(i, "read.uncurse", fields!("arm"=>item(stuck))));
            }
        }
        if let Some(ar) = ar.filter(|_| !self.better_armor(w)) {
            if let Some(i) = find(w, '?', &[k::S_ARMOR]) {
                let a = 10 - w.me.ac;
                return Some(self.read_item(i, "read.armor", fields!("a"=>a,"b"=>a+1)));
            }
            if let Some(i) = find(w, '?', &[k::S_PROTECT]) {
                if ar.prot != Some(true) && ar.which != Some(k::LEATHER) {
                    return Some(self.read_item(i, "read.protect", Value::object()));
                }
            }
        }
        if let Some(wp) =
            wp.filter(|wp| !matches!(wp.which, Some(k::BOW | k::ARROW)) && !self.better_weapon(w))
        {
            if let Some(i) = find(w, '?', &[k::S_ENCH]) {
                return Some(self.read_item(i, "read.weapon", fields!("wp"=>item(wp))));
            }
        }
        None
    }
    fn deep_map(&self, w: &World) -> bool {
        let n = count(w, '?', &[k::S_MAP]);
        w.depth >= self.params.map_from_depth || w.depth >= 17 && n >= 2 || n >= 3
    }
    pub fn items_read_map(&mut self, w: &World, searched: i32) -> Option<Decision> {
        let i = find(w, '?', &[k::S_MAP])?;
        (self.deep_map(w) || searched >= self.params.map_after)
            .then(|| self.read_item(i, "read.map", Value::object()))
    }
    pub fn items_held(&mut self, w: &World, m: &Mon) -> Option<Decision> {
        let i = find(w, '?', &[k::S_TELEP])?;
        let p = self.duel(w, &[m], true).p_win;
        if p >= self.params.tool_below {
            return None;
        }
        Some(self.read_item(i, "read.teleport", fields!("m"=>m.kind)))
    }
    pub fn items_scare_on_floor(&self, w: &World, c: usize) -> bool {
        w.items.iter().any(|i| {
            i.cls == '?'
                && idx(i.pos) == c
                && i.which.map_or_else(
                    || self.items.dropped_scare.contains(&c),
                    |k| k == k::S_SCARE,
                )
        })
    }
    pub fn items_standing(&mut self, w: &World, t: &Tree) -> Option<Decision> {
        let c = self.items.scare_cell?;
        let here = idx(w.me.pos);
        if c != here
            || !self.items_scare_on_floor(w, here)
            || (w.turn - self.items.scare_since > self.params.scare_max)
        {
            self.items.scare_cell = None;
            return None;
        }
        if w.me.confused == Some(true) {
            return Some(dec(
                Intent::Search(1),
                th!("scare.confused"),
                goal!("scare", here),
                true,
                "scare",
                None,
            ));
        }
        if w.monsters.iter().any(|m| {
            glyph(m) == 'D'
                && m.awake != Some(false)
                && m.cancelled != Some(true)
                && m.room.is_some()
                && m.room == w.me.room
        }) {
            self.items.scare_cell = None;
            return None;
        }
        let f = self.fighter(w);
        let tgt = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && nav::can_step(w.map.nav(), w.me.pos, m.pos)
                    && glyph(m) != 'F'
            })
            .min_by(|x, y| {
                k::expected_hits_to_kill(&f, &x.foe())
                    .total_cmp(&k::expected_hits_to_kill(&f, &y.foe()))
                    .then_with(|| x.ident.cmp(&y.ident))
            });
        let hit = |m: &Mon| {
            Some(dec(
                Intent::Attack {
                    dir: nav::dir_key(w.me.pos, m.pos)?,
                    target: Some(m.ident),
                },
                th!("scare.fight","m"=>m.kind),
                goal!("mon", m.ident),
                false,
                "scare",
                Some(fields!("mode"=>"scare")),
            ))
        };
        if let Some(m) = tgt {
            if Self::bow_in_hand(w) {
                if let Some(wp) = self.melee_weapon(w) {
                    return Some(dec(
                        Intent::Wield(wp.letter),
                        th!("arm.melee_fight","m"=>m.kind,"p"=>100),
                        goal!("arm", wp.letter),
                        false,
                        "scare",
                        None,
                    ));
                }
            }
            return hit(m);
        }
        let calm = safe(w, t, self.params.safe_radius, true);
        if w.me.hp < w.me.max_hp || !calm {
            let n = if calm {
                self.chunk(w, self.params.rest_chunk)
            } else {
                1
            };
            return Some(dec(
                Intent::Search(n),
                th!("scare.rest","hp"=>w.me.hp,"max"=>w.me.max_hp),
                goal!("scare", here),
                true,
                "scare",
                None,
            ));
        }
        self.items.scare_cell = None;
        self.items.pending_thought = Some("scare.leave".into());
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_scare_scroll_underfoot_shelters_a_rest_while_it_is_there_and_time_remains() {
        let mut w = World {
            depth: 19,
            turn: 260,
            ..World::default()
        };
        w.me.pos = (10, 36);
        w.me.hp = 40;
        w.me.max_hp = 56;
        w.me.lvl = 9;
        w.items.push(FloorItem {
            cls: '?',
            pos: w.me.pos,
            which: Some(k::S_SCARE),
            count: 1,
            known: Some(true),
            found: Some(true),
            cursed: None,
            hplus: None,
            dplus: None,
            arm: None,
            dmg: None,
        });
        let stand = |w: &World, cell: Option<usize>| {
            let mut s = Strategy::new();
            s.items.scare_cell = cell;
            s.items.scare_since = 1;
            let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
            s.items_standing(w, &tree).map(|d| d.intent)
        };
        let here = Some(idx(w.me.pos));
        assert!(matches!(stand(&w, here), Some(Intent::Search(_))));
        assert!(stand(&w, None).is_none());
        let mut healed = w.clone();
        healed.me.hp = healed.me.max_hp;
        assert!(stand(&healed, here).is_none());
        let mut late = w.clone();
        late.turn = 1 + Strategy::new().params.scare_max;
        assert!(stand(&late, here).is_some());
        late.turn += 1;
        assert!(stand(&late, here).is_none());
        w.items[0].which = Some(k::S_HOLD);
        assert!(stand(&w, here).is_none());
        w.items.clear();
        assert!(stand(&w, here).is_none());
    }

    #[test]
    fn a_known_magic_mapping_is_read_at_once_deep_down_and_after_a_search_above() {
        let read = |depth, count, searched| {
            let mut w = World {
                depth,
                ..World::default()
            };
            w.pack.push(PackItem {
                cls: '?',
                letter: 'a',
                which: Some(k::S_MAP),
                known: Some(true),
                count,
                ..PackItem::default()
            });
            Strategy::new()
                .items_read_map(&w, searched)
                .map(|d| d.intent)
        };
        assert_eq!(read(22, 1, 0), Some(Intent::Read('a')));
        assert_eq!(read(17, 2, 0), Some(Intent::Read('a')));
        assert_eq!(read(17, 1, 0), None);
        assert_eq!(read(12, 1, 0), None);
        assert_eq!(read(12, 1, 15), Some(Intent::Read('a')));
    }
}
