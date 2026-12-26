//! Floor pickup and money, preserving the message and removal order.
use super::{index, room_flags};
use crate::dungeon::{DARK, GONE, RoomId};
use crate::inventory::{Added, MAX_PACK};
use crate::item_commands::name;
use crate::items::Item;
use crate::level::{Destination, LevelLog};
use crate::messages::{self, Record, Tag};
use crate::world::{Stop, World};

impl World {
    fn restore_ground(&mut self) {
        let flags = room_flags(&self.level);
        let pass = flags & GONE != 0;
        let terrain = if pass { b'#' } else { b'.' };
        let screen = if !pass
            && flags & DARK != 0
            && self.level.player_flags & 4 == 0
            && !self.sight.see_floor
        {
            ' '
        } else {
            terrain as char
        };
        let hero = self.level.hero;
        self.sight.screen.put(hero, screen, false);
        self.level.dungeon.chars[index(hero)] = terrain;
    }

    fn moved_onto(&mut self, item: &Item) -> Result<(), Stop> {
        let terse = self.runtime.options.terse;
        if !terse {
            messages::add(&mut self.context(), "you ", Tag::Pending)?;
        }
        let item_name = name(self, item, true);
        self.context().message(
            &format!("moved onto {}", item_name.text),
            Record::new("pack.movedonto")
                .arg("item", item_name.record)
                .arg("terse", terse),
        )?;
        Ok(())
    }

    pub fn pickup(&mut self, ch: u8) -> Result<(), Stop> {
        if self.level.player_flags & 0o10 != 0 {
            return Ok(());
        }
        let hero = self.level.hero;
        let Some(i) = self.level.objects.iter().position(|o| o.pos == hero) else {
            if self.runtime.move_on {
                self.level.logs.push(LevelLog {
                    depth: self.level.depth,
                    turn: self.level.log_turn,
                    kind: "pickup_nothing",
                    pos: Some(hero),
                    detail: "move_on with no object under hero".into(),
                });
            }
            return Ok(());
        };
        let item = self.level.objects[i].clone();
        if self.runtime.move_on {
            return self.moved_onto(&item);
        }
        let terse = self.runtime.options.terse;
        if ch == b'*' {
            self.runtime.gold += item.arm;
            self.restore_ground();
            if item.arm > 0 {
                if !terse {
                    messages::add(&mut self.context(), "you found ", Tag::Pending)?;
                }
                self.context().message(
                    &format!("{} gold pieces", item.arm),
                    Record::new("gold.found")
                        .arg("n", item.arm)
                        .arg("terse", terse),
                )?;
            }
            self.level.remember_target(&item);
            self.level.objects.remove(i);
            match self.level.hero_room {
                Some(RoomId::Room(r)) => self.level.dungeon.rooms[r].gold_value = 0,
                Some(RoomId::Passage(r)) => self.level.dungeon.passages[r].gold_value = 0,
                None => (),
            }
            return Ok(());
        }
        match self.runtime.inventory.add(item) {
            Added::Dust(_) => {
                self.level.objects.remove(i);
                self.restore_ground();
                self.context().message(
                    "the scroll turns to dust as you pick it up",
                    Record::new("pack.dust"),
                )?;
            }
            Added::Full(o) => {
                self.runtime.inventory.slots = MAX_PACK + 1;
                let mut ctx = self.context();
                if !terse {
                    messages::add(&mut ctx, "there's ", Tag::Pending)?;
                }
                messages::add(&mut ctx, "no room", Tag::Pending)?;
                if !terse {
                    messages::add(&mut ctx, " in your pack", Tag::Pending)?;
                }
                messages::end(
                    &mut ctx,
                    Tag::Structured(Record::new("pack.noroom").arg("terse", terse)),
                )?;
                self.moved_onto(&o)?;
                self.runtime.inventory.slots = MAX_PACK;
            }
            Added::Packed { survivor, source } => {
                self.level.objects.remove(i);
                self.restore_ground();
                for m in &mut self.level.monsters {
                    if matches!(m.dest,Some(Destination::Item(id)) if id == source || id == survivor)
                    {
                        m.dest = Some(Destination::Hero);
                    }
                }
                self.level.amulet = self.runtime.inventory.amulet;
                self.runtime.player.amulet = self.level.amulet;
                if !terse {
                    messages::add(&mut self.context(), "you now have ", Tag::Pending)?;
                }
                let item = self.runtime.inventory.get(survivor).unwrap().clone();
                let item_name = name(self, &item, !terse);
                let ch = item.letter as char;
                self.context().message(
                    &format!("{} ({ch})", item_name.text),
                    Record::new("pack.now")
                        .arg("item", item_name.record)
                        .arg("letter", ch.to_string())
                        .arg("terse", terse),
                )?;
            }
            Added::LettersExhausted => {
                let removed = self.level.objects.remove(i);
                self.level.remember_target(&removed);
                self.restore_ground();
                return Err(Stop::RuleError("pack letters exhausted"));
            }
        }
        Ok(())
    }
}
