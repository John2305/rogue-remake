//! Wands, staves and the common bouncing-bolt path.
use crate::chase::ChaseContext;
use crate::commands::Session;
use crate::dungeon::{Coord, DARK, GONE, RoomId};
use crate::input::ItemFilter;
use crate::item_commands::{equipment::cell, word};
use crate::items::Item;
use crate::level::Destination;
use crate::messages::{self, Record, Tag, Value};
use crate::world::{Context, Stop};

impl Context<'_> {
    pub(crate) fn wand_runto(&mut self, pos: Coord) {
        ChaseContext {
            state: &mut self.runtime.chase,
            level: self.level,
            sight: self.sight,
            streams: self.streams,
        }
        .runto(pos);
    }

    pub(crate) fn item_winat(&self, pos: Coord) -> u8 {
        cell(pos).map_or(b' ', |i| {
            self.level.monster_cells[i]
                .and_then(|id| self.level.monsters.iter().find(|m| m.uid == id))
                .map_or(self.level.dungeon.chars[i], |m| m.disguise)
        })
    }

    /// The chase AI calls this for a dragon. Keep source identity separate from
    /// coordinate equality, as the player and a monster can share a cell.
    pub fn fire_bolt(
        &mut self,
        start: Coord,
        direction: &mut Coord,
        name: &'static str,
    ) -> Result<(), Stop> {
        self.bolt_from(start, direction, name, false)
    }

    fn bolt_from(
        &mut self,
        start: Coord,
        direction: &mut Coord,
        name: &'static str,
        player_source: bool,
    ) -> Result<(), Stop> {
        let mut bolt = Item::blank(0);
        bolt.class = b')';
        bolt.which = 9;
        bolt.hurled = "6x6".into();
        bolt.hit = 100;
        bolt.launcher = -1;
        self.runtime.knowledge.bolt_name = Some(name.into());
        let glyph = match direction.x + direction.y {
            0 => '/',
            1 | -1 if direction.y == 0 => '-',
            1 | -1 => '|',
            _ => '\\',
        };
        let mut pos = start;
        let mut aimed_at_player = !player_source;
        let mut changed = false;
        let mut spots = Vec::new();
        let terse = self.runtime.options.terse;
        for _ in 0..6 {
            loop {
                pos = Coord::new(pos.y + direction.y, pos.x + direction.x);
                let ch = self.item_winat(pos);
                if !(matches!(ch, b'|' | b'-' | b' ') || (ch == b'+' && pos != self.level.hero)) {
                    break;
                }
                if !changed {
                    aimed_at_player = !aimed_at_player;
                }
                changed = false;
                direction.y = -direction.y;
                direction.x = -direction.x;
                self.message(
                    &format!("the {name} bounces"),
                    Record::new("bolt.bounce").arg("name", word("weapon", name)),
                )?;
            }
            let mut spent = false;
            let tile = cell(pos).unwrap();
            let target = self.level.monster_cells[tile]
                .and_then(|id| self.level.monsters.iter().position(|m| m.uid == id));
            if let Some(i) = target.filter(|_| !aimed_at_player) {
                aimed_at_player = true;
                changed = !changed;
                let m = &mut self.level.monsters[i];
                m.old_char = self.level.dungeon.chars[tile];
                let (uid, kind, disguise) = (m.uid, m.kind, m.disguise);
                if !crate::combat::save_throw(&mut self.streams.game, 3, m.level) {
                    bolt.pos = pos;
                    spent = true;
                    if kind == b'D' && name == "flame" {
                        messages::add(self, "the flame bounces", Tag::Pending)?;
                        if !terse {
                            messages::add(self, " off the dragon", Tag::Pending)?;
                        }
                        messages::end(
                            self,
                            Tag::Structured(Record::new("bolt.dragon").arg("terse", terse)),
                        )?;
                    } else {
                        self.player_attack(pos, Some(bolt.clone()), true)?;
                    }
                } else if self.item_winat(pos) != b'M' || disguise == b'M' {
                    if player_source {
                        self.wand_runto(pos);
                    }
                    if terse {
                        self.message(
                            &format!("{name} misses"),
                            Record::new("bolt.miss.t").arg("name", word("weapon", name)),
                        )?;
                    } else {
                        let m = self.monster_name(uid);
                        self.message(
                            &format!("the {name} whizzes past {}", m.text),
                            Record::new("bolt.miss")
                                .arg("name", word("weapon", name))
                                .arg("mon", m.record),
                        )?;
                    }
                }
            } else if aimed_at_player && pos == self.level.hero {
                aimed_at_player = false;
                changed = !changed;
                if !self.player_save(3) {
                    self.runtime.player.hp -= self.streams.game.roll(6, 6);
                    if self.runtime.player.hp <= 0 {
                        let source = if player_source {
                            'b'
                        } else {
                            cell(start)
                                .and_then(|i| self.level.monster_cells[i])
                                .and_then(|id| self.level.monsters.iter().find(|m| m.uid == id))
                                .map_or('D', |m| m.kind as char)
                        };
                        return Err(Stop::Killed(source));
                    }
                    spent = true;
                    let text = if terse {
                        format!("the {name} hits")
                    } else {
                        format!("you are hit by the {name}")
                    };
                    self.message(
                        &text,
                        Record::new("bolt.hit")
                            .arg("name", word("weapon", name))
                            .arg("terse", terse),
                    )?;
                } else {
                    self.message(
                        &format!("the {name} whizzes by you"),
                        Record::new("bolt.byyou").arg("name", word("weapon", name)),
                    )?;
                }
            }
            self.sight.screen.put(pos, glyph, false);
            spots.push(pos);
            if spent {
                break;
            }
        }
        for pos in spots {
            self.sight.screen.put(
                pos,
                self.level.dungeon.chars[cell(pos).unwrap()] as char,
                false,
            );
        }
        Ok(())
    }

    fn drain_life(&mut self) -> Result<(), Stop> {
        let hero = cell(self.level.hero).unwrap();
        let corp = (self.level.dungeon.chars[hero] == b'+')
            .then(|| RoomId::Passage(usize::from(self.level.dungeon.flags[hero] & 15)));
        let room = self.level.hero_room;
        let gone = room.is_some_and(|r| match r {
            RoomId::Room(i) => self.level.dungeon.rooms[i].flags & GONE != 0,
            RoomId::Passage(i) => self.level.dungeon.passages[i].flags & GONE != 0,
        });
        let selected: Vec<_> = self
            .level
            .monsters
            .iter()
            .filter(|m| {
                let t = cell(m.pos).unwrap();
                m.room == room
                    || m.room == corp
                    || (gone
                        && self.level.dungeon.chars[t] == b'+'
                        && room
                            == Some(RoomId::Passage((self.level.dungeon.flags[t] & 15) as usize)))
            })
            .map(|m| m.uid)
            .collect();
        if selected.is_empty() {
            self.message("you have a tingling feeling", Record::new("zap.drain.none"))?;
            return Ok(());
        }
        self.runtime.player.hp /= 2;
        let share = self.runtime.player.hp / selected.len() as i64;
        for id in selected {
            let i = self
                .level
                .monsters
                .iter()
                .position(|m| m.uid == id)
                .unwrap();
            self.level.monsters[i].hp -= share as i32;
            if self.level.monsters[i].hp <= 0 {
                let pr = self.level.see_monster(&self.level.monsters[i]);
                self.killed(id, pr)?;
            } else {
                let p = self.level.monsters[i].pos;
                self.wand_runto(p);
            }
        }
        Ok(())
    }

    fn wand_target(&self) -> Option<usize> {
        let mut p = self.level.hero;
        loop {
            let ch = self.item_winat(p);
            if matches!(ch, b' ' | b'|' | b'-') || ch.is_ascii_alphabetic() {
                break;
            }
            p = Coord::new(
                p.y + self.runtime.chase.delta.y,
                p.x + self.runtime.chase.delta.x,
            );
        }
        cell(p)
            .and_then(|i| self.level.monster_cells[i])
            .and_then(|id| self.level.monsters.iter().position(|m| m.uid == id))
    }

    fn zap_target(&mut self, kind: usize) -> Result<(), Stop> {
        let Some(i) = self.wand_target() else {
            return Ok(());
        };
        let uid = self.level.monsters[i].uid;
        let pos = self.level.monsters[i].pos;
        if matches!(kind, 1 | 5 | 11 | 12 | 13) && self.level.monsters[i].kind == b'F' {
            self.level.player_flags &= !0o400;
        }
        match kind {
            1 => {
                self.level.monsters[i].flags |= 0o2000;
                if self.sight.can_see(self.level, pos) {
                    self.sight
                        .screen
                        .put(pos, self.level.monsters[i].old_char as char, false);
                }
            }
            5 => {
                let old = self.level.monsters.remove(i);
                if self.level.see_monster(&old) {
                    self.sight.screen.put(
                        pos,
                        self.level.dungeon.chars[cell(pos).unwrap()] as char,
                        false,
                    );
                }
                self.runtime.chase.delta = pos;
                let species = b'A' + self.streams.game.rnd(26) as u8;
                self.level.monster_cells[cell(pos).unwrap()] = None;
                self.level
                    .add_monster(uid, pos, species, &mut self.streams.game);
                if self.level.see_monster(&self.level.monsters[0]) {
                    self.sight.screen.put(pos, species as char, false);
                }
                self.level.monsters[0].old_char = old.old_char;
                self.level.monsters[0].pack = old.pack;
                // new_monster writes t_dest only if aggravation triggers runto().
                if !self.level.wearing_aggravation {
                    self.level.monsters[0].dest = old.dest;
                }
                if self.level.see_monster(&self.level.monsters[0]) {
                    self.runtime.knowledge.sticks[kind].known = true;
                }
            }
            7 | 8 => {
                let m = &mut self.level.monsters[i];
                if kind == 7 {
                    if m.flags & 0o100000 != 0 {
                        m.flags &= !0o100000;
                    } else {
                        m.flags |= 0o100;
                    }
                } else {
                    if m.flags & 0o100 != 0 {
                        m.flags &= !0o100;
                    } else {
                        m.flags |= 0o100000;
                    }
                    m.turn = true;
                }
                self.runtime.chase.delta = pos;
                self.wand_runto(pos);
            }
            11 | 12 => {
                let hero = self.level.hero;
                let dest = if kind == 11 {
                    loop {
                        let p = self
                            .level
                            .find_floor(None, 0, true, &mut self.streams.game)
                            .0;
                        if p != hero {
                            break p;
                        }
                    }
                } else {
                    Coord::new(
                        hero.y + self.runtime.chase.delta.y,
                        hero.x + self.runtime.chase.delta.x,
                    )
                };
                self.level.monsters[i].dest = Some(Destination::Hero);
                self.level.monsters[i].flags |= 0o20000;
                self.relocate_monster(uid, dest)?;
            }
            13 => {
                let m = &mut self.level.monsters[i];
                m.flags = (m.flags | 8) & !(0o2000 | 1);
                m.disguise = m.kind;
                if self.level.see_monster(&self.level.monsters[i]) {
                    self.sight
                        .screen
                        .put(pos, self.level.monsters[i].disguise as char, false);
                }
            }
            _ => unreachable!(),
        }
        Ok(())
    }
}

impl Session {
    pub(crate) async fn zap(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("zap with", ItemFilter::Class('/')).await? else {
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class != b'/' {
            self.after(false);
            return self.simple("zap.bad", "you can't zap with that!");
        }
        if item.arm == 0 {
            return self.simple("zap.nothing", "nothing happens");
        }
        let kind = item.which;
        match kind {
            0 => {
                self.known(b'/', kind);
                let gone = self.with(|w| match w.level.hero_room {
                    Some(RoomId::Room(i)) => w.level.dungeon.rooms[i].flags & GONE != 0,
                    Some(RoomId::Passage(i)) => w.level.dungeon.passages[i].flags & GONE != 0,
                    None => false,
                });
                if gone {
                    self.simple("zap.light.corridor", "the corridor glows and then fades")?;
                } else {
                    self.with(|w| {
                        match w.level.hero_room {
                            Some(RoomId::Room(i)) => w.level.dungeon.rooms[i].flags &= !DARK,
                            Some(RoomId::Passage(i)) => w.level.dungeon.passages[i].flags &= !DARK,
                            None => (),
                        }
                        let pos = w.level.hero;
                        w.sight
                            .enter_room(&mut w.level, pos, &mut w.streams, &mut w.runtime)
                    })?;
                    self.append("the room is lit")?;
                    let terse = self.terse();
                    let color = if !terse {
                        let c = self.pick_color("blue");
                        self.append(&format!(" by a shimmering {c} light"))?;
                        word("color", c).into()
                    } else {
                        Value::None
                    };
                    self.with(|w| {
                        messages::end(
                            &mut w.context(),
                            Tag::Structured(
                                Record::new("zap.light.room")
                                    .arg("color", color)
                                    .arg("terse", terse),
                            ),
                        )
                    })?;
                }
            }
            1 | 5 | 7 | 8 | 11 | 12 | 13 => self.with(|w| w.context().zap_target(kind))?,
            2..=4 => {
                let n = match kind {
                    2 => "bolt",
                    3 => "flame",
                    _ => "ice",
                };
                self.with(|w| {
                    let mut dir = w.runtime.chase.delta;
                    let start = w.level.hero;
                    let r = w.context().bolt_from(start, &mut dir, n, true);
                    w.runtime.chase.delta = dir;
                    r
                })?;
                self.known(b'/', kind);
            }
            6 => {
                self.known(b'/', kind);
                self.with(|w| {
                    let mut bolt = w.runtime.zap_bolt.clone();
                    bolt.class = b'*';
                    bolt.hurled = "1x4".into();
                    bolt.hit = 100;
                    bolt.damage_bonus = 1;
                    bolt.flags = 4;
                    if w.runtime.options.fix_magic_missile {
                        bolt.launcher = -1;
                    } else if let Some(weapon) = w
                        .runtime
                        .inventory
                        .weapon
                        .and_then(|id| w.runtime.inventory.get(id))
                    {
                        bolt.launcher = weapon.which as i32;
                    }
                    let d = w.runtime.chase.delta;
                    let mut c = w.context();
                    c.motion(&mut bolt, d);
                    c.runtime.zap_bolt = bolt.clone();
                    let target = cell(bolt.pos)
                        .and_then(|i| c.level.monster_cells[i])
                        .and_then(|id| c.level.monsters.iter().find(|m| m.uid == id));
                    if target.is_some_and(|m| {
                        !crate::combat::save_throw(&mut c.streams.game, 3, m.level)
                    }) {
                        c.player_attack(bolt.pos, Some(bolt), true)?;
                    } else {
                        let terse = c.runtime.options.terse;
                        c.message(
                            if terse {
                                "missle vanishes"
                            } else {
                                "the missle vanishes with a puff of smoke"
                            },
                            Record::new("zap.missile.vanish").arg("terse", terse),
                        )?;
                    }
                    Ok::<_, Stop>(())
                })?;
            }
            9 => {
                if self.with(|w| w.runtime.player.hp < 2) {
                    return self.simple("zap.drain.weak", "you are too weak to use it");
                }
                self.with(|w| w.context().drain_life())?;
            }
            10 => (),
            _ => unreachable!(),
        }
        self.with(|w| {
            if let Some(s) = w.runtime.inventory.get_mut(uid) {
                s.arm -= 1;
            }
        });
        Ok(())
    }
}
