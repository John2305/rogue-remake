//! Equipment, eating, throwing and dropping commands.
use crate::chase::ChaseContext;
use crate::commands::Session;
use crate::daemons::Function;
use crate::dungeon::{Coord, DARK, GONE, HEIGHT, RoomId, WIDTH};
use crate::input::ItemFilter;
use crate::inventory::{DropEffect, Taken};
use crate::item_commands::word;
use crate::item_tables::WEAP_INFO;
use crate::items::{CURSED, Item, KNOWN};
use crate::messages::{self, Record, Tag};
use crate::world::{Context, Stop, World};

pub(crate) fn cell(p: Coord) -> Option<usize> {
    ((0..HEIGHT as i32).contains(&p.y) && (0..WIDTH as i32).contains(&p.x))
        .then(|| p.y as usize * WIDTH + p.x as usize)
}

impl Context<'_> {
    pub(crate) fn invis_on(&mut self) {
        self.level.player_flags |= 2;
        for m in &self.level.monsters {
            if m.flags & 0o2000 != 0
                && self.level.see_monster(m)
                && self.level.player_flags & 0o4000 == 0
            {
                self.sight.screen.put(m.pos, m.disguise as char, false);
            }
        }
    }

    pub(crate) fn aggravate_all(&mut self) {
        let positions: Vec<_> = self.level.monsters.iter().map(|m| m.pos).collect();
        let mut chase = ChaseContext {
            state: &mut self.runtime.chase,
            level: self.level,
            sight: self.sight,
            streams: self.streams,
        };
        for pos in positions {
            chase.runto(pos);
        }
    }

    pub(crate) fn motion(&mut self, item: &mut Item, direction: Coord) {
        item.pos = self.level.hero;
        let room = match self.level.hero_room {
            Some(RoomId::Room(i)) => self.level.dungeon.rooms[i].flags,
            Some(RoomId::Passage(i)) => self.level.dungeon.passages[i].flags,
            None => 0,
        };
        let show_floor = room & (DARK | GONE) != DARK
            || self.level.player_flags & 4 != 0
            || self.sight.see_floor;
        loop {
            if item.pos != self.level.hero
                && self.sight.can_see(self.level, item.pos)
                && !self.runtime.options.terse
            {
                let ch = self.level.dungeon.chars[cell(item.pos).unwrap()];
                self.sight.screen.put(
                    item.pos,
                    if ch == b'.' && !show_floor {
                        ' '
                    } else {
                        ch as char
                    },
                    false,
                );
            }
            item.pos = Coord::new(item.pos.y + direction.y, item.pos.x + direction.x);
            let Some(i) = cell(item.pos) else { break };
            let ch = self.level.monster_cells[i]
                .and_then(|uid| self.level.monsters.iter().find(|m| m.uid == uid))
                .map_or(self.level.dungeon.chars[i], |m| m.disguise);
            if matches!(ch, b' ' | b'|' | b'-' | b'+') || ch.is_ascii_alphabetic() {
                break;
            }
            if !self.runtime.options.terse && self.sight.can_see(self.level, item.pos) {
                self.sight.screen.put(item.pos, item.class as char, false);
            }
        }
    }
}

impl World {
    /// Armor remains worn during the extra daemon/fuse cycle.
    pub(crate) fn check_drop(&mut self, uid: u32) -> Result<bool, Stop> {
        let p = &self.runtime.inventory;
        if p.armor == Some(uid) && p.get(uid).is_some_and(|i| i.flags & CURSED == 0) {
            self.waste_time()?;
        }
        let preserve = self.runtime.options.fix_seeinvis
            && self
                .runtime
                .timers
                .slots
                .iter()
                .any(|s| s.phase != 0 && s.function == Some(Function::Unsee));
        let mut pending = None;
        let ok = self
            .runtime
            .inventory
            .drop_check(uid, preserve, |action, _| {
                pending = Some(action);
                Ok::<_, Stop>(())
            })?;
        match pending {
            Some(DropEffect::Cursed) => {
                self.context()
                    .message("you can't.  It appears to be cursed", Record::new("cursed"))?;
            }
            Some(DropEffect::ChangeStrength(amount)) => {
                self.context().change_player_strength(amount)
            }
            Some(DropEffect::RemoveSeeInvisible) => {
                let other_ring = self.runtime.inventory.rings.iter().flatten().any(|id| {
                    self.runtime
                        .inventory
                        .get(*id)
                        .is_some_and(|r| r.which == 4)
                });
                if !self.runtime.options.fix_seeinvis || !other_ring {
                    for m in &self.level.monsters {
                        if m.flags & 0o2000 != 0 && self.level.see_monster(m) {
                            self.sight.screen.put(m.pos, m.old_char as char, false);
                        }
                    }
                    self.level.player_flags &= !2;
                }
                self.runtime.timers.extinguish(Function::Unsee);
            }
            Some(DropEffect::WasteTime) | None => {}
        }
        Ok(ok)
    }
}

impl Session {
    pub(crate) fn in_use(&self, uid: u32) -> Result<bool, Stop> {
        let current = self.with(|w| {
            let p = &w.runtime.inventory;
            p.weapon == Some(uid) || p.armor == Some(uid) || p.rings.contains(&Some(uid))
        });
        if current {
            let terse = self.terse();
            if !terse {
                self.append("That's already ")?;
            }
            self.message("in use", Record::new("inuse").arg("terse", terse))?;
        }
        Ok(current)
    }

    pub(crate) fn consume(&self, uid: u32) {
        self.with(|w| {
            w.runtime
                .inventory
                .leave(uid, false, false, &mut w.level.last_uid);
        });
    }

    async fn eat(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("eat", ItemFilter::Class(':')).await? else {
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class != b':' {
            return self.variant(
                "eat.inedible",
                "ugh, you would get ill if you ate that",
                "that's Inedible!",
            );
        }
        self.with(|w| {
            let p = &mut w.runtime.player;
            p.food_left = (p.food_left.max(0) + 1100 + w.streams.game.rnd(400)).min(2000);
            p.hungry_state = 0;
            p.estimate.eat();
            if w.runtime.inventory.weapon == Some(uid) {
                w.runtime.inventory.weapon = None;
            }
        });
        if item.which == 1 {
            let fruit = self.with(|w| w.runtime.options.fruit.clone());
            self.message(
                &format!("my, that was a yummy {fruit}"),
                Record::new("eat.fruit").arg("fruit", word("fruit", &fruit)),
            )?;
        } else {
            let (bad, trip) = self.with(|w| {
                (
                    w.streams.game.rnd(100) > 70,
                    w.level.player_flags & 0o4000 != 0,
                )
            });
            if bad {
                self.with(|w| w.runtime.experience += 1);
            }
            let (id, msg) = match (bad, trip) {
                (true, true) => ("eat.awful.halu", "bummer, this food tastes awful"),
                (true, false) => ("eat.awful", "yuk, this food tastes awful"),
                (false, true) => ("eat.good.halu", "oh, wow, that tasted good"),
                (false, false) => ("eat.good", "yum, that tasted good"),
            };
            self.simple(id, msg)?;
            if bad {
                self.with(|w| w.context().check_experience())?;
            }
        }
        self.consume(uid);
        Ok(())
    }

    async fn drop_item(&self) -> Result<(), Stop> {
        if !self.with(|w| {
            matches!(
                w.level.dungeon.chars[cell(w.level.hero).unwrap()],
                b'.' | b'#'
            )
        }) {
            self.after(false);
            return self.simple("drop.occupied", "there is something there already");
        }
        let Some(uid) = self.choose_item("drop", ItemFilter::Code(0)).await? else {
            return Ok(());
        };
        if !self.with(|w| w.check_drop(uid))? {
            return Ok(());
        }
        let item = self.with(|w| {
            let all = !matches!(
                w.runtime.inventory.get(uid).unwrap().class,
                b'!' | b'?' | b':'
            );
            let Some(Taken::Detached(mut i)) =
                w.runtime
                    .inventory
                    .leave(uid, true, all, &mut w.level.last_uid)
            else {
                unreachable!()
            };
            i.pos = w.level.hero;
            let pos = cell(i.pos).unwrap();
            w.level.dungeon.chars[pos] = i.class;
            w.level.dungeon.flags[pos] |= 0x20;
            if i.class == b',' {
                w.level.amulet = false;
                w.runtime.inventory.amulet = false;
            }
            w.level.objects.insert(0, i.clone());
            i
        });
        let nm = self.item_name(&item, true);
        self.message(
            &format!("dropped {}", nm.text),
            Record::new("drop.done").arg("item", nm.record),
        )
    }

    async fn wield(&self) -> Result<(), Stop> {
        let current = self.with(|w| w.runtime.inventory.weapon);
        if let Some(uid) = current {
            let ok = self.with(|w| w.check_drop(uid))?;
            self.with(|w| w.runtime.inventory.weapon = current);
            if !ok {
                return Ok(());
            }
        }
        let Some(uid) = self.choose_item("wield", ItemFilter::Class(')')).await? else {
            self.after(false);
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class == b']' {
            self.simple("wield.armor", "you can't wield armor")?;
            self.after(false);
            return Ok(());
        }
        if self.in_use(uid)? {
            self.after(false);
            return Ok(());
        }
        let nm = self.item_name(&item, true);
        self.with(|w| w.runtime.inventory.weapon = Some(uid));
        let terse = self.terse();
        if !terse {
            self.append("you are now ")?;
        }
        let letter = item.letter as char;
        self.message(
            &format!("wielding {} ({letter})", nm.text),
            Record::new("wield.now")
                .arg("item", nm.record)
                .arg("letter", letter.to_string())
                .arg("terse", terse),
        )
    }

    async fn wear(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("wear", ItemFilter::Class(']')).await? else {
            return Ok(());
        };
        let terse = self.terse();
        if self.with(|w| w.runtime.inventory.armor.is_some()) {
            self.append("you are already wearing some")?;
            if !terse {
                self.append(".  You'll have to take it off first")?;
            }
            self.with(|w| {
                messages::end(
                    &mut w.context(),
                    Tag::Structured(Record::new("wear.already").arg("terse", terse)),
                )
            })?;
            self.after(false);
            return Ok(());
        }
        if self.item_copy(uid).class != b']' {
            return self.simple("wear.cant", "you can't wear that");
        }
        self.with(|w| w.waste_time())?;
        let Some(item) = self.with(|w| {
            let i = w.runtime.inventory.get_mut(uid)?;
            i.flags |= KNOWN;
            Some(i.clone())
        }) else {
            return Ok(());
        };
        let nm = self.item_name(&item, true);
        self.with(|w| w.runtime.inventory.armor = Some(uid));
        if !terse {
            self.append("you are now ")?;
        }
        self.message(
            &format!("wearing {}", nm.text),
            Record::new("wear.now")
                .arg("item", nm.record)
                .arg("terse", terse),
        )
    }

    fn take_off(&self) -> Result<(), Stop> {
        let Some(uid) = self.with(|w| w.runtime.inventory.armor) else {
            self.after(false);
            return self.variant(
                "takeoff.none",
                "you aren't wearing any armor",
                "not wearing armor",
            );
        };
        let before = self.item_copy(uid);
        if !self.with(|w| w.check_drop(uid))? {
            return Ok(());
        }
        self.with(|w| w.runtime.inventory.armor = None);
        let terse = self.terse();
        self.append(if terse { "was" } else { "you used to be" })?;
        let item = self
            .with(|w| w.runtime.inventory.get(uid).cloned())
            .unwrap_or(before);
        let nm = self.item_name(&item, true);
        let letter = item.letter as char;
        self.message(
            &format!(" wearing {letter}) {}", nm.text),
            Record::new("takeoff.done")
                .arg("letter", letter.to_string())
                .arg("item", nm.record)
                .arg("terse", terse),
        )
    }

    async fn hand(&self) -> Result<Option<usize>, Stop> {
        loop {
            self.variant(
                "ring.hand",
                "left hand or right hand? ",
                "left or right ring? ",
            )?;
            let key = self.read("hand").await?;
            if key == '\u{1b}' {
                return Ok(None);
            }
            self.with(|w| w.runtime.io.position = 0);
            match key {
                'l' | 'L' => return Ok(Some(0)),
                'r' | 'R' => return Ok(Some(1)),
                _ => self.variant("ring.lr", "please type L or R", "L or R")?,
            }
        }
    }

    async fn put_ring(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("put on", ItemFilter::Class('=')).await? else {
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class != b'=' {
            return self.variant(
                "ring.notring",
                "it would be difficult to wrap that around a finger",
                "not a ring",
            );
        }
        if self.in_use(uid)? {
            return Ok(());
        }
        let hand = match self.with(|w| w.runtime.inventory.rings) {
            [None, None] => {
                let Some(h) = self.hand().await? else {
                    return Ok(());
                };
                h
            }
            [None, _] => 0,
            [_, None] => 1,
            _ => {
                return self.variant(
                    "ring.two",
                    "you already have a ring on each hand",
                    "wearing two",
                );
            }
        };
        self.with(|w| {
            w.runtime.inventory.rings[hand] = Some(uid);
            let mut c = w.context();
            match item.which {
                1 => c.change_player_strength(item.arm),
                4 => c.invis_on(),
                6 => c.aggravate_all(),
                _ => (),
            };
        });
        let terse = self.terse();
        if !terse {
            self.append("you are now wearing ")?;
        }
        let nm = self.item_name(&item, true);
        let letter = item.letter as char;
        self.message(
            &format!("{} ({letter})", nm.text),
            Record::new("ring.on")
                .arg("item", nm.record)
                .arg("letter", letter.to_string())
                .arg("terse", terse),
        )
    }

    async fn remove_ring(&self) -> Result<(), Stop> {
        let hand = match self.with(|w| w.runtime.inventory.rings) {
            [None, None] => {
                return self.variant("ring.none", "you aren't wearing any rings", "no rings");
            }
            [None, _] => 1,
            [_, None] => 0,
            _ => {
                let Some(h) = self.hand().await? else {
                    return Ok(());
                };
                h
            }
        };
        self.with(|w| w.runtime.io.position = 0);
        let Some(uid) = self.with(|w| w.runtime.inventory.rings[hand]) else {
            return self.simple("ring.nosuch", "not wearing such a ring");
        };
        if !self.with(|w| w.check_drop(uid))? {
            return Ok(());
        }
        let item = self.item_copy(uid);
        let nm = self.item_name(&item, true);
        let letter = item.letter as char;
        self.message(
            &format!("was wearing {}({letter})", nm.text),
            Record::new("ring.off")
                .arg("item", nm.record)
                .arg("letter", letter.to_string()),
        )
    }

    async fn throw_item(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("throw", ItemFilter::Class(')')).await? else {
            return Ok(());
        };
        if !self.with(|w| w.check_drop(uid))? || self.in_use(uid)? {
            return Ok(());
        }
        self.with(|w| {
            let Some(Taken::Detached(mut item)) =
                w.runtime
                    .inventory
                    .leave(uid, true, false, &mut w.level.last_uid)
            else {
                unreachable!()
            };
            let dir = w.runtime.chase.delta;
            let mut c = w.context();
            c.motion(&mut item, dir);
            if cell(item.pos)
                .and_then(|j| c.level.monster_cells[j])
                .is_some()
                && c.player_attack(item.pos, Some(item.clone()), true)?
            {
                return Ok(());
            }
            if let Some(lost) = c.fall(item) {
                if c.runtime.chase.has_hit {
                    messages::end(&mut c, Tag::Pending)?;
                    c.runtime.chase.has_hit = false;
                }
                let (category, n) = match lost.class {
                    b')' => ("weapon", WEAP_INFO[lost.which].name),
                    b'!' => ("type", "potion"),
                    b'?' => ("type", "scroll"),
                    b':' => ("type", "food"),
                    b']' => ("type", "armor"),
                    b'=' => ("type", "ring"),
                    b'/' => ("type", "stick"),
                    b',' => ("type", "amulet"),
                    b'*' => ("type", "gold"),
                    _ => ("type", "object"),
                };
                c.message(
                    &format!("the {n} vanishes as it hits the ground"),
                    Record::new("fall.vanish").arg("name", word(category, n)),
                )?;
            }
            Ok(())
        })
    }

    pub(crate) async fn equipment_command(&self, key: char) -> Result<(), Stop> {
        match key {
            'd' => self.drop_item().await,
            'e' => self.eat().await,
            'w' => self.wield().await,
            'W' => self.wear().await,
            'T' => self.take_off(),
            'P' => self.put_ring().await,
            'R' => self.remove_ring().await,
            't' => self.throw_item().await,
            _ => Err(Stop::Unsupported("equipment command")),
        }
    }
}
