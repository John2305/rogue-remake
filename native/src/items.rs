//! Per-game identification appearances, item generation and initial equipment.

use crate::dungeon::Coord;
use crate::item_tables::*;
use crate::rng::Rng;

pub const CURSED: i32 = 1;
pub const KNOWN: i32 = 2;
pub const MANY: i32 = 8;
pub const FOUND: i32 = 16;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Item {
    pub uid: u32,
    pub pos: Coord,
    pub class: u8,
    pub which: usize,
    pub count: i32,
    pub hit: i32,
    pub damage_bonus: i32,
    pub arm: i32,
    pub flags: i32,
    pub group: i32,
    pub damage: String,
    pub hurled: String,
    pub launcher: i32,
    pub letter: u8,
    pub text: Option<String>,
    pub label: Option<String>,
}

impl Item {
    pub fn blank(uid: u32) -> Self {
        Self {
            uid,
            pos: Coord::default(),
            class: 0,
            which: 0,
            count: 0,
            hit: 0,
            damage_bonus: 0,
            arm: 0,
            flags: 0,
            group: 0,
            damage: String::new(),
            hurled: String::new(),
            launcher: 0,
            letter: 0,
            text: None,
            label: None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Appearances {
    pub scrolls: [String; 18],
    pub colors: [&'static str; 14],
    pub stones: [&'static str; 14],
    pub ring_worth: [i32; 14],
    pub materials: [&'static str; 14],
    pub stick_types: [&'static str; 14],
}

impl Appearances {
    pub fn draw(rng: &mut Rng) -> Self {
        let scrolls = std::array::from_fn(|_| {
            let mut title = String::new();
            for _ in 0..rng.rnd(3) + 2 {
                for _ in 0..rng.rnd(3) + 1 {
                    let syllable = SYLLS[rng.rnd(SYLLS.len() as i32) as usize];
                    if title.len() + syllable.len() > 40 {
                        break;
                    }
                    title.push_str(syllable);
                }
                title.push(' ');
            }
            title.pop();
            title
        });
        let mut used_colors = [false; RAINBOW.len()];
        let colors = std::array::from_fn(|_| RAINBOW[draw_unused(rng, &mut used_colors)]);
        let mut used_stones = [false; STONES.len()];
        let mut ring_worth = [0; 14];
        let stones = std::array::from_fn(|i| {
            let (name, worth) = STONES[draw_unused(rng, &mut used_stones)];
            ring_worth[i] = RING_INFO[i].worth + worth;
            name
        });

        let mut used_wood = [false; WOOD.len()];
        let mut used_metal = [false; METAL.len()];
        let mut stick_types = [""; 14];
        let materials = std::array::from_fn(|i| {
            loop {
                // Reroll both the material family and its index after a collision.
                let (class, choices, used): (_, &[&str], &mut [bool]) = if rng.rnd(2) == 0 {
                    ("wand", &METAL, &mut used_metal)
                } else {
                    ("staff", &WOOD, &mut used_wood)
                };
                let j = rng.rnd(choices.len() as i32) as usize;
                if !used[j] {
                    used[j] = true;
                    stick_types[i] = class;
                    break choices[j];
                }
            }
        });
        Self {
            scrolls,
            colors,
            stones,
            ring_worth,
            materials,
            stick_types,
        }
    }
}

fn draw_unused(rng: &mut Rng, used: &mut [bool]) -> usize {
    loop {
        let i = rng.rnd(used.len() as i32) as usize;
        if !used[i] {
            used[i] = true;
            return i;
        }
    }
}

fn choose(rng: &mut Rng, weights: impl Iterator<Item = i32>) -> usize {
    let draw = rng.rnd(100);
    let mut total = 0;
    for (index, weight) in weights.enumerate() {
        total += weight;
        if draw < total {
            return index;
        }
    }
    0
}

fn kind(rng: &mut Rng, table: &[ObjectKind]) -> usize {
    choose(rng, table.iter().map(|entry| entry.probability))
}

pub(crate) fn init_weapon(item: &mut Item, which: usize, group: &mut i32, rng: &mut Rng) {
    let def = &WEAPONS[which];
    item.class = b')';
    item.which = which;
    item.damage = def.damage.to_owned();
    item.hurled = def.hurled.to_owned();
    item.launcher = def.launcher;
    item.flags = def.flags;
    item.hit = 0;
    item.damage_bonus = 0;
    if which == 4 || item.flags & MANY != 0 {
        item.count = if which == 4 {
            rng.rnd(4) + 2
        } else {
            rng.rnd(8) + 8
        };
        item.group = *group;
        *group += 1;
    } else {
        item.count = 1;
        item.group = 0;
    }
}

/// Return the starting pack in list order. The player's own UID is 1.
pub fn starting_pack(group: &mut i32, rng: &mut Rng) -> Vec<Item> {
    let mut food = Item::blank(2);
    food.class = b':';
    food.count = 1;
    let mut armor = Item::blank(3);
    armor.class = b']';
    armor.which = 1;
    armor.arm = ARMOR_CLASS[1] - 1;
    armor.count = 1;
    armor.flags = KNOWN;
    let mut mace = Item::blank(4);
    init_weapon(&mut mace, 0, group, rng);
    mace.hit = 1;
    mace.damage_bonus = 1;
    let mut bow = Item::blank(5);
    init_weapon(&mut bow, 2, group, rng);
    bow.hit = 1;
    let mut arrows = Item::blank(6);
    init_weapon(&mut arrows, 3, group, rng);
    arrows.count = rng.rnd(15) + 25;
    let mut pack = vec![food, armor, mace, bow, arrows];
    for (i, item) in pack.iter_mut().enumerate() {
        item.letter = b'a' + i as u8;
        item.flags |= FOUND;
        if item.class == b')' {
            item.flags |= KNOWN;
        }
    }
    pack
}

#[derive(Debug, Clone)]
pub struct ItemGenerator {
    pub names: Appearances,
    pub no_food: i32,
    pub group: i32,
}

impl ItemGenerator {
    pub fn start(rng: &mut Rng) -> (Self, Vec<Item>) {
        let mut group = 2;
        let pack = starting_pack(&mut group, rng);
        (
            Self {
                names: Appearances::draw(rng),
                no_food: 0,
                group,
            },
            pack,
        )
    }

    pub(crate) fn fix_stick(&self, item: &mut Item, rng: &mut Rng) {
        item.damage = if self.names.stick_types[item.which] == "staff" {
            "2x3"
        } else {
            "1x1"
        }
        .to_owned();
        item.hurled = "1x1".to_owned();
        item.arm = if item.which == 0 {
            rng.rnd(10) + 10
        } else {
            rng.rnd(5) + 3
        };
    }

    pub fn next(&mut self, uid: u32, rng: &mut Rng) -> Item {
        let mut item = Item::blank(uid);
        item.damage = "0x0".to_owned();
        item.hurled = "0x0".to_owned();
        item.arm = 11;
        item.count = 1;
        let category = if self.no_food > 3 {
            2
        } else {
            choose(rng, THINGS_PROB.into_iter())
        };
        match category {
            0 => {
                item.class = b'!';
                item.which = kind(rng, &POT_INFO);
            }
            1 => {
                item.class = b'?';
                item.which = kind(rng, &SCR_INFO);
            }
            2 => {
                item.class = b':';
                self.no_food = 0;
                item.which = usize::from(rng.rnd(10) == 0);
            }
            3 => {
                let which = kind(rng, &WEAP_INFO);
                init_weapon(&mut item, which, &mut self.group, rng);
                let roll = rng.rnd(100);
                if roll < 10 {
                    item.flags |= CURSED;
                    item.hit -= rng.rnd(3) + 1;
                } else if roll < 15 {
                    item.hit += rng.rnd(3) + 1;
                }
            }
            4 => {
                item.class = b']';
                item.which = kind(rng, &ARM_INFO);
                item.arm = ARMOR_CLASS[item.which];
                let roll = rng.rnd(100);
                if roll < 20 {
                    item.flags |= CURSED;
                    item.arm += rng.rnd(3) + 1;
                } else if roll < 28 {
                    item.arm -= rng.rnd(3) + 1;
                }
            }
            5 => {
                item.class = b'=';
                item.which = kind(rng, &RING_INFO);
                match item.which {
                    0 | 1 | 7 | 8 => {
                        item.arm = rng.rnd(3);
                        if item.arm == 0 {
                            item.arm = -1;
                            item.flags |= CURSED;
                        }
                    }
                    6 | 11 => item.flags |= CURSED,
                    _ => {}
                }
            }
            6 => {
                item.class = b'/';
                item.which = kind(rng, &WS_INFO);
                self.fix_stick(&mut item, rng);
            }
            _ => unreachable!(),
        }
        item
    }
}

#[cfg(test)]
mod tests;
