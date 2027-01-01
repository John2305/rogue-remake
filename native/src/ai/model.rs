//! The player's estimate of the game, as the rules see it. Nothing here reaches the engine.
pub use super::cognition::map::LevelMap;
use super::knowledge::{AMULETLEVEL, FLYERS, Fighter, Foe};
use super::nav::Pos;
use super::value::Value;
use crate::messages::Record;
use std::rc::Rc;

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Est {
    pub lo: f64,
    pub hi: f64,
    pub mean: f64,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct PackItem {
    pub letter: char,
    pub cls: char,
    pub name: String,
    pub name_rec: Option<Record>,
    pub in_use: String,
    pub count: i32,
    pub which: Option<i32>,
    pub hplus: Option<i32>,
    pub dplus: Option<i32>,
    pub arm: Option<i32>,
    pub dmg: Option<String>,
    pub cursed: Option<bool>,
    pub known: Option<bool>,
    pub prot: Option<bool>,
    pub found: Option<bool>,
    pub hurl: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct FloorItem {
    pub pos: Pos,
    pub cls: char,
    pub which: Option<i32>,
    pub count: i32,
    pub hplus: Option<i32>,
    pub dplus: Option<i32>,
    pub arm: Option<i32>,
    pub cursed: Option<bool>,
    pub found: Option<bool>,
    pub known: Option<bool>,
    pub dmg: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Mon {
    pub ident: i32,
    pub letter: char,
    pub kind: Option<char>,
    pub pos: Pos,
    pub visible: bool,
    pub awake: Option<bool>,
    pub held: Option<bool>,
    pub slowed: Option<bool>,
    pub hasted: Option<bool>,
    pub confused: Option<bool>,
    pub cancelled: Option<bool>,
    pub invisible: Option<bool>,
    pub hp: Est,
    pub max_hp: Option<i32>,
    pub lvl: i32,
    pub ac: i32,
    pub dmg: String,
    pub targets_me: Option<bool>,
    pub disguised: bool,
    pub mean: Option<bool>,
    pub gazed: Option<bool>,
    pub acts_next: Option<bool>,
    pub room: Option<String>,
}

impl Mon {
    pub fn flies(&self) -> bool {
        FLYERS.contains(self.kind.unwrap_or(self.letter))
    }
    pub fn foe(&self) -> Foe {
        Foe {
            kind: self.kind.unwrap_or(self.letter),
            hp: (self.hp.mean.round_ties_even() as i32).max(1),
            lvl: self.lvl,
            arm: self.ac,
            dmg: self.dmg.clone(),
        }
    }
}
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Me {
    pub pos: Pos,
    pub hp: i32,
    pub max_hp: i32,
    pub strength: i32,
    pub max_str: i32,
    pub ac: i32,
    pub lvl: i32,
    pub exp: i32,
    pub gold: i32,
    pub hunger: String,
    pub food: Est,
    pub confused: Option<bool>,
    pub blind: Option<bool>,
    pub halluc: Option<bool>,
    pub levit: Option<bool>,
    pub hasted: Option<bool>,
    pub held: Option<bool>,
    pub stuck_trap: Option<i32>,
    pub mon_plus4: Option<bool>,
    pub weapon: Option<PackItem>,
    pub armor: Option<PackItem>,
    pub rings: Vec<PackItem>,
    pub w_dmg: String,
    pub w_hplus: i32,
    pub w_dplus: i32,
    pub can_confuse: Option<bool>,
    pub rust_safe: Option<bool>,
    pub ring_ac: i32,
    pub frozen: Option<i32>,
    pub room: Option<String>,
}

impl Me {
    pub fn fighter(&self, hp: Option<i32>) -> Fighter {
        Fighter {
            hp: hp.unwrap_or(self.hp),
            lvl: self.lvl,
            strength: self.strength,
            dmg: self.w_dmg.clone(),
            hplus: self.w_hplus,
            dplus: self.w_dplus,
            arm: self.ac,
            plus4: self.mon_plus4.unwrap_or(true),
            rustable: true,
        }
    }
}

#[derive(Clone, Default)]
pub struct World {
    pub turn: i32,
    pub depth: i32,
    pub max_depth: i32,
    pub level_turns: i32,
    pub me: Me,
    pub map: Rc<LevelMap>,
    pub monsters: Vec<Mon>,
    pub items: Vec<FloorItem>,
    pub pack: Vec<PackItem>,
    pub stairs: Option<Pos>,
    pub events: Vec<String>,
    pub amulet: bool,
    pub pack_count: i32,
    pub kills: i32,
    pub extra: Value,
    pub amulet_carrier: Option<(i32, char)>,
    pub unseen: bool,
    pub rooms: Vec<(i32, i32, i32, i32)>,
    pub room_dark: Vec<bool>,
    pub rooms_slot: Vec<i32>,
    pub item_odds: Vec<(char, Vec<(i32, f64)>)>,
    /// `Final` only: gets more out of what lies about and what is in the pack: better armour and
    /// weapons at once (`items/equip.rs`), things next to him first (`turn/peacetime.rs`), a slow
    /// wand (`kit/dance.rs`), no unknown potions on the way home, and no pulling at a cursed weapon
    /// (`turn/combat.rs`).
    pub handy: bool,
    /// Not in `FirstWin`: the rules around walking on to heal (`strategy/turn/heal.rs`) are in force.
    /// They start with the first arrival on level 17 and stay for the way home. On the levels
    /// above, fewer heroes got through with them than without.
    pub walks_to_heal: bool,
}

impl World {
    /// Levels on which the player waits a turn after an unknown wand to see what it did.
    pub fn pause_window(&self) -> bool {
        !self.amulet && (1..AMULETLEVEL).contains(&self.depth)
    }
    /// Levels on which a blow from something unseen is worth a guess where it came from.
    pub fn sound_window(&self) -> bool {
        !self.amulet && (15..AMULETLEVEL).contains(&self.depth)
    }
    /// Levels on which a monster that vanished after a wand is no longer aimed at.
    pub fn fade_window(&self) -> bool {
        !self.amulet && (13..AMULETLEVEL).contains(&self.depth)
    }
    pub fn mon_at(&self, pos: Pos) -> Option<&Mon> {
        self.monsters.iter().find(|m| m.pos == pos)
    }
    pub fn food_items(&self) -> impl Iterator<Item = &PackItem> {
        self.pack.iter().filter(|item| item.cls == ':')
    }
    pub fn kind_odds(&self, item: &PackItem) -> Vec<(i32, f64)> {
        if let Some(k) = item.which {
            return vec![(k, 1.0)];
        }
        self.item_odds
            .iter()
            .find(|(letter, _)| *letter == item.letter)
            .map_or_else(Vec::new, |(_, odds)| odds.clone())
    }
}
