//! Scroll use, identification prompts and magic mapping.
use crate::commands::Session;
use crate::dungeon::{Coord, HEIGHT, PASS, REAL, WIDTH};
use crate::input::ItemFilter;
use crate::item_commands::{equipment::cell, word};
use crate::item_tables::{RAINBOW, SCR_INFO, WEAP_INFO};
use crate::items::{CURSED, KNOWN};
use crate::level::random_species;
use crate::messages::{self, Record, Tag};
use crate::world::{Context, Stop};

impl Context<'_> {
    fn magic_map(&mut self) {
        let detected = self.level.player_flags & 0o40000 != 0;
        for i in WIDTH..(HEIGHT - 1) * WIDTH {
            let fl = self.level.dungeon.flags[i];
            let mut ch = self.level.dungeon.chars[i];
            let passage = match ch {
                b'+' | b'%' => false,
                b'-' | b'|' => {
                    if fl & REAL == 0 {
                        ch = b'+';
                        self.level.dungeon.chars[i] = ch;
                        self.level.dungeon.flags[i] = fl | REAL;
                    }
                    false
                }
                b' ' => {
                    if fl & REAL != 0 {
                        fl & PASS != 0
                    } else {
                        self.level.dungeon.flags[i] = fl | REAL;
                        self.level.dungeon.chars[i] = b'#';
                        true
                    }
                }
                b'#' => true,
                b'.' => {
                    if fl & REAL != 0 {
                        ch = b' ';
                    } else {
                        ch = b'^';
                        self.level.dungeon.chars[i] = ch;
                        self.level.dungeon.flags[i] = fl | 0x40 | REAL;
                    }
                    false
                }
                _ => {
                    ch = b' ';
                    fl & PASS != 0
                }
            };
            if passage {
                if self.level.dungeon.flags[i] & REAL == 0 {
                    self.level.dungeon.chars[i] = b'#';
                }
                self.level.dungeon.flags[i] |= 0x40 | REAL;
                ch = b'#';
            }
            if ch == b' ' {
                continue;
            }
            let monster = self.level.monster_cells[i]
                .and_then(|uid| self.level.monsters.iter_mut().find(|m| m.uid == uid));
            let occupied = monster.is_some();
            if let Some(m) = monster {
                m.old_char = ch;
            }
            if !occupied || !detected {
                self.sight.screen.put(
                    Coord::new((i / WIDTH) as i32, (i % WIDTH) as i32),
                    ch as char,
                    false,
                );
            }
        }
    }

    fn create_adjacent(&mut self) -> Result<(), Stop> {
        let h = self.level.hero;
        let mut n = 0;
        for y in h.y - 1..=h.y + 1 {
            for x in h.x - 1..=h.x + 1 {
                let pos = Coord::new(y, x);
                if pos == h {
                    continue;
                }
                let ch = self.item_winat(pos);
                if matches!(ch, b' ' | b'|' | b'-') || ch.is_ascii_alphabetic() {
                    continue;
                }
                if ch == b'?'
                    && self
                        .level
                        .objects
                        .iter()
                        .find(|o| o.pos == pos)
                        .is_some_and(|o| o.which == 10)
                {
                    continue;
                }
                n += 1;
                if self.streams.game.rnd(n) == 0 {
                    self.runtime.create_pos = pos;
                }
            }
        }
        if n == 0 {
            self.message(
                "you hear a faint cry of anguish in the distance",
                Record::new("scr.create.none"),
            )?;
        } else {
            let pos = self.runtime.create_pos;
            let uid = self.level.allocate_uid();
            let kind = random_species(self.level.depth, false, &mut self.streams.game);
            self.level
                .add_monster(uid, pos, kind, &mut self.streams.game);
            self.level.monsters[0].old_char = self.sight.screen.get(pos) as u8;
        }
        Ok(())
    }
}

impl Session {
    pub(crate) fn pick_color(&self, normal: &'static str) -> &'static str {
        self.with(|w| {
            if w.level.player_flags & 0o4000 != 0 {
                RAINBOW[w.streams.display.rnd(RAINBOW.len() as i32) as usize]
            } else {
                normal
            }
        })
    }

    async fn identify_scroll_target(
        &self,
        filter: ItemFilter,
        category: &'static str,
    ) -> Result<(), Stop> {
        if self.with(|w| w.runtime.inventory.items.is_empty()) {
            return self.simple(
                "ident.empty",
                "you don't have anything in your pack to identify",
            );
        }
        let uid = loop {
            let selected = self.choose_item("identify", filter.clone()).await?;
            if self.with(|w| w.runtime.listing.object_count == 0) {
                return Ok(());
            }
            let Some(uid) = selected else {
                self.simple("ident.must", "you must identify something")?;
                continue;
            };
            let item = self.item_copy(uid);
            let allowed = match filter {
                ItemFilter::Class(ch) => item.class as char == ch,
                ItemFilter::Code(-2) => matches!(item.class, b'=' | b'/'),
                _ => true,
            };
            if allowed {
                break uid;
            }
            self.message(
                &format!("you must identify a {category}"),
                Record::new("ident.musttype").arg("type", word("type", category)),
            )?;
        };
        let item = self.with(|w| {
            let o = w.runtime.inventory.get_mut(uid).unwrap();
            if let Some(info) = w.runtime.knowledge.identify_mut(o.class, o.which) {
                info.known = true;
                info.guess = None;
            }
            o.flags |= KNOWN;
            o.clone()
        });
        let nm = self.item_name(&item, false);
        self.message(&nm.text, nm.record)
    }

    pub(crate) async fn read_scroll(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("read", ItemFilter::Class('?')).await? else {
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class != b'?' {
            return self.variant(
                "read.bad",
                "there is nothing on it to read",
                "nothing to read",
            );
        }
        self.with(|w| {
            if w.runtime.inventory.weapon == Some(uid) {
                w.runtime.inventory.weapon = None;
            }
        });
        self.consume(uid);
        let kind = item.which;
        match kind {
            0 => {
                self.with(|w| w.level.player_flags |= 1);
                let col = self.pick_color("red");
                self.message(
                    &format!("your hands begin to glow {col}"),
                    Record::new("scr.confuse").arg("color", word("color", col)),
                )?;
            }
            1 => {
                self.known(b'?', kind);
                self.simple("scr.map", "oh, now this scroll has a map on it")?;
                self.with(|w| w.context().magic_map());
            }
            2 => {
                let n = self.with(|w| {
                    let h = w.level.hero;
                    let mut count = 0;
                    for x in h.x - 2..=h.x + 2 {
                        for y in h.y - 2..=h.y + 2 {
                            if let Some(m) = cell(Coord::new(y, x))
                                .and_then(|i| w.level.monster_cells[i])
                                .and_then(|id| w.level.monsters.iter_mut().find(|m| m.uid == id))
                            {
                                if m.flags & 0o20000 != 0 {
                                    m.flags = (m.flags & !0o20000) | 0o400;
                                    count += 1;
                                }
                            }
                        }
                    }
                    count
                });
                if n == 0 {
                    self.simple("scr.loss", "you feel a strange sense of loss")?;
                } else {
                    self.append("the monster")?;
                    if n > 1 {
                        self.append("s around you")?;
                    }
                    self.append(" freeze")?;
                    if n == 1 {
                        self.append("s")?;
                    }
                    self.with(|w| {
                        messages::end(
                            &mut w.context(),
                            Tag::Structured(Record::new("scr.hold").arg("n", n)),
                        )
                    })?;
                    self.known(b'?', kind);
                }
            }
            3 => {
                self.known(b'?', kind);
                self.with(|w| {
                    w.runtime.player.no_command += w.streams.game.rnd(5) + 4;
                    w.level.player_flags &= !0o20000;
                });
                self.simple("scr.sleep", "you fall asleep")?;
            }
            4 => {
                let exists = self.with(|w| {
                    let p = &mut w.runtime.inventory;
                    if let Some(o) = p.armor.and_then(|id| p.get_mut(id)) {
                        o.arm -= 1;
                        o.flags &= !CURSED;
                        true
                    } else {
                        false
                    }
                });
                if exists {
                    let col = self.pick_color("silver");
                    self.message(
                        &format!("your armor glows {col} for a moment"),
                        Record::new("scr.enchant_armor").arg("color", word("color", col)),
                    )?;
                }
            }
            5..=9 => {
                self.known(b'?', kind);
                let name = SCR_INFO[kind].name;
                self.message(
                    &format!("this scroll is an {name} scroll"),
                    Record::new("scr.identify").arg("name", word("scroll", name)),
                )?;
                let (filter, cat) = match kind {
                    5 => (ItemFilter::Class('!'), "potion"),
                    6 => (ItemFilter::Class('?'), "scroll"),
                    7 => (ItemFilter::Class(')'), "weapon"),
                    8 => (ItemFilter::Class(']'), "suit of armor"),
                    _ => (ItemFilter::Code(-2), "ring, wand or staff"),
                };
                self.identify_scroll_target(filter, cat).await?;
            }
            10 => self.simple("scr.scare", "you hear maniacal laughter in the distance")?,
            11 => {
                let marks = self.with(|w| {
                    w.level
                        .objects
                        .iter()
                        .filter(|o| o.class == b':')
                        .map(|o| o.pos)
                        .collect::<Vec<_>>()
                });
                if marks.is_empty() {
                    self.simple("scr.food.none", "your nose tingles")?;
                } else {
                    self.known(b'?', kind);
                    self.show_marks(
                        "Your nose tingles and you smell food.--More--",
                        "scr.food",
                        &marks,
                        ':',
                    )
                    .await?;
                }
            }
            12 => {
                let moved = self.with(|w| {
                    let room = w.level.hero_room;
                    w.context().teleport()?;
                    Ok::<_, Stop>(room != w.level.hero_room)
                })?;
                if moved {
                    self.known(b'?', kind);
                }
            }
            13 => {
                let weapon = self.with(|w| {
                    let p = &mut w.runtime.inventory;
                    let o = p.weapon.and_then(|id| p.get_mut(id))?;
                    if o.class != b')' {
                        return None;
                    }
                    o.flags &= !CURSED;
                    if w.streams.game.rnd(2) == 0 {
                        o.hit += 1;
                    } else {
                        o.damage_bonus += 1;
                    }
                    Some(o.which)
                });
                if let Some(which) = weapon {
                    let n = WEAP_INFO[which].name;
                    let col = self.pick_color("blue");
                    self.message(
                        &format!("your {n} glows {col} for a moment"),
                        Record::new("scr.enchant_weapon")
                            .arg("name", word("weapon", n))
                            .arg("color", word("color", col)),
                    )?;
                } else {
                    self.simple("scr.loss", "you feel a strange sense of loss")?;
                }
            }
            14 => self.with(|w| w.context().create_adjacent())?,
            15 => {
                self.with(|w| {
                    let p = &mut w.runtime.inventory;
                    for id in [p.armor, p.weapon, p.rings[0], p.rings[1]]
                        .into_iter()
                        .flatten()
                    {
                        if let Some(o) = p.get_mut(id) {
                            o.flags &= !CURSED;
                        }
                    }
                });
                if self.trip() {
                    self.simple(
                        "scr.remove.halu",
                        "you feel in touch with the Universal Onenes",
                    )?;
                } else {
                    self.simple("scr.remove", "you feel as if somebody is watching over you")?;
                }
            }
            16 => {
                self.with(|w| w.context().aggravate_all());
                self.simple("scr.aggr", "you hear a high pitched humming noise")?;
            }
            17 => {
                let armor = self.with(|w| {
                    let p = &mut w.runtime.inventory;
                    if let Some(o) = p.armor.and_then(|id| p.get_mut(id)) {
                        o.flags |= 0o40;
                        true
                    } else {
                        false
                    }
                });
                if armor {
                    let col = self.pick_color("gold");
                    self.message(
                        &format!("your armor is covered by a shimmering {col} shield"),
                        Record::new("scr.protect").arg("color", word("color", col)),
                    )?;
                } else {
                    self.simple("scr.loss", "you feel a strange sense of loss")?;
                }
            }
            _ => unreachable!(),
        }
        self.with(|w| {
            w.look_now(true)?;
            w.context().draw_status();
            Ok::<_, Stop>(())
        })?;
        self.call_it(b'?', kind).await
    }
}
