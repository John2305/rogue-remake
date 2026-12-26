//! Ordered pack entries, equipment identity and splitting.
use crate::items::{CURSED, FOUND, Item};

#[path = "inventory_names.rs"]
mod names;
pub use names::{Identification, ItemName, Knowledge, NameOptions};

pub const MAX_PACK: i32 = 23;

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Inventory {
    pub items: Vec<Item>,
    pub armor: Option<u32>,
    pub weapon: Option<u32>,
    pub rings: [Option<u32>; 2],
    pub used: [bool; 26],
    pub slots: i32,
    pub last_pick: Option<u32>,
    pub previous_pick: Option<u32>,
    pub amulet: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Added {
    /// Remove the original floor object if this was a pickup. Monsters targeting either UID now pursue the hero.
    Packed {
        survivor: u32,
        source: u32,
    },
    /// Retain the floor entry; the caller writes pack.noroom and (for pickups) pack.movedonto.
    Full(Item),
    LettersExhausted,
    /// Remove the previously handled scare scroll from the map and report pack.dust.
    Dust(u32),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Taken {
    /// leave_pack(newobj=False) returns the still-live source object after decrementing it.
    StillInPack(u32),
    Detached(Item),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DropEffect {
    Cursed,
    WasteTime,
    ChangeStrength(i32),
    RemoveSeeInvisible,
}

impl Inventory {
    pub fn starting(items: Vec<Item>) -> Self {
        let mut pack = Self {
            slots: items.len() as i32,
            items,
            armor: Some(3),
            weapon: Some(4),
            ..Default::default()
        };
        for item in &pack.items {
            pack.used[(item.letter - b'a') as usize] = true;
        }
        pack
    }

    pub fn get(&self, uid: u32) -> Option<&Item> {
        self.items.iter().find(|o| o.uid == uid)
    }
    pub fn get_mut(&mut self, uid: u32) -> Option<&mut Item> {
        self.items.iter_mut().find(|o| o.uid == uid)
    }

    fn equipped(&self, uid: u32) -> bool {
        self.armor == Some(uid) || self.weapon == Some(uid) || self.rings.contains(&Some(uid))
    }

    pub fn add(&mut self, mut item: Item) -> Added {
        let source = item.uid;
        if item.class == b'?' && item.which == 10 && item.flags & FOUND != 0 {
            return Added::Dust(source);
        }
        let mut insert_at = self.items.len();
        let mut merge_at = None;
        if let Some(first) = self.items.iter().position(|o| o.class == item.class) {
            let mut i = first;
            while i < self.items.len()
                && self.items[i].class == item.class
                && self.items[i].which != item.which
            {
                i += 1;
            }
            insert_at = i;
            if let Some(o) = self
                .items
                .get(i)
                .filter(|o| o.class == item.class && o.which == item.which)
            {
                if matches!(o.class, b'!' | b'?' | b':') {
                    merge_at = Some(i);
                } else if item.group != 0 {
                    while i < self.items.len()
                        && self.items[i].class == item.class
                        && self.items[i].which == item.which
                        && self.items[i].group != item.group
                    {
                        i += 1;
                    }
                    insert_at = i;
                    if self.items.get(i).is_some_and(|o| {
                        o.class == item.class && o.which == item.which && o.group == item.group
                    }) {
                        merge_at = Some(i);
                    }
                } else {
                    insert_at = i + 1;
                }
            }
        }
        let group_merge = merge_at.is_some() && !matches!(item.class, b'!' | b'?' | b':');
        if !group_merge && !self.items.is_empty() && self.slots >= MAX_PACK {
            self.slots = MAX_PACK;
            return Added::Full(item);
        }
        if !group_merge {
            self.slots += 1;
        }
        let survivor = if let Some(i) = merge_at {
            let existing = &mut self.items[i];
            existing.count += if group_merge { item.count } else { 1 };
            existing.flags |= FOUND;
            existing.uid
        } else {
            let Some(i) = self.used.iter().position(|used| !used) else {
                if self.items.is_empty() {
                    self.items.push(item);
                }
                return Added::LettersExhausted;
            };
            self.used[i] = true;
            item.letter = b'a' + i as u8;
            item.flags |= FOUND;
            self.items.insert(insert_at, item);
            source
        };
        if self.get(survivor).unwrap().class == b',' {
            self.amulet = true;
        }
        Added::Packed { survivor, source }
    }

    pub fn leave(
        &mut self,
        uid: u32,
        new_object: bool,
        all: bool,
        last_uid: &mut u32,
    ) -> Option<Taken> {
        let i = self.items.iter().position(|o| o.uid == uid)?;
        self.slots -= 1;
        let item = &mut self.items[i];
        if item.count > 1 && !all {
            item.count -= 1;
            self.last_pick = Some(uid);
            if item.group != 0 {
                self.slots += 1;
            }
            if new_object {
                *last_uid += 1;
                let mut copy = item.clone();
                copy.uid = *last_uid;
                copy.count = 1;
                return Some(Taken::Detached(copy));
            }
            return Some(Taken::StillInPack(uid));
        }
        self.last_pick = None;
        self.used[(item.letter - b'a') as usize] = false;
        Some(Taken::Detached(self.items.remove(i)))
    }

    /// Takes effects synchronously. Armor remains equipped while waste_time runs.
    /// preserve_see is fix_seeinvis && an active unsee fuse; the caller's RemoveSeeInvisible
    /// effect runs unsee and then extinguishes that fuse.
    pub fn drop_check<E>(
        &mut self,
        uid: u32,
        preserve_see: bool,
        mut effect: impl FnMut(DropEffect, &mut Self) -> Result<(), E>,
    ) -> Result<bool, E> {
        if !self.equipped(uid) {
            return Ok(true);
        }
        let Some(item) = self.get(uid) else {
            return Ok(true);
        };
        if item.flags & CURSED != 0 {
            effect(DropEffect::Cursed, self)?;
            return Ok(false);
        }
        let (kind, arm) = (item.which, item.arm);
        if self.weapon == Some(uid) {
            self.weapon = None;
        } else if self.armor == Some(uid) {
            effect(DropEffect::WasteTime, self)?;
            self.armor = None;
        } else {
            let hand = usize::from(self.rings[0] != Some(uid));
            self.rings[hand] = None;
            match kind {
                1 => effect(DropEffect::ChangeStrength(-arm), self)?,
                4 if !preserve_see => effect(DropEffect::RemoveSeeInvisible, self)?,
                _ => (),
            }
        }
        Ok(true)
    }
}
