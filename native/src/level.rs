//! Level population through placement of the hero, before enter_room wakes monsters.

use crate::dungeon::{
    CELLS, Coord, DARK, Diagnostic, Dungeon, GONE, MAZE, PASS, PASSAGE_NUMBER, REAL, RoomId,
};
use crate::items::{Item, ItemGenerator, MANY};
use crate::rng::Rng;

const AMULET_LEVEL: i32 = 26;
const LEVEL_MONSTERS: &[u8; 26] = b"KEBSHIROZLCQANYFTWPXUMVGJD";
const WANDERERS: &[u8; 26] = b"KEBSH ROZ CQA Y TWP UMVGJ ";
const DISGUISES: &[u8; 10] = b"!?=/:)]%*,";

// Carry chance, flags, experience, level, armor and initial damage in A..Z order.
pub(crate) const SPECIES: [(i32, i32, i32, i32, i32, &str); 26] = [
    (0, 2048, 20, 5, 2, "0x0/0x0"),            // aquator
    (0, 16384, 1, 1, 3, "1x2"),                // bat
    (15, 0, 17, 4, 4, "1x2/1x5/1x5"),          // centaur
    (100, 2048, 5000, 10, -1, "1x8/1x8/3x10"), // dragon
    (0, 2048, 2, 1, 7, "1x2"),                 // emu
    (0, 2048, 80, 8, 3, "%%%x0"),              // venus flytrap
    (20, 22528, 2000, 13, 2, "4x3/3x5"),       // griffin
    (0, 2048, 3, 1, 5, "1x8"),                 // hobgoblin
    (0, 0, 5, 1, 9, "0x0"),                    // ice monster
    (70, 0, 3000, 15, 6, "2x12/2x4"),          // jabberwock
    (0, 18432, 1, 1, 7, "1x4"),                // kestrel
    (0, 0, 10, 3, 8, "1x1"),                   // leprechaun
    (40, 2048, 200, 8, 2, "3x4/3x4/2x5"),      // medusa
    (100, 0, 37, 3, 9, "0x0"),                 // nymph
    (15, 32, 5, 1, 6, "1x8"),                  // orc
    (0, 1024, 120, 8, 3, "4x4"),               // phantom
    (0, 2048, 15, 3, 3, "1x5/1x5"),            // quagga
    (0, 2048, 9, 2, 3, "1x6"),                 // rattlesnake
    (0, 2048, 2, 1, 5, "1x3"),                 // snake
    (50, 6144, 120, 6, 4, "1x8/1x8/2x6"),      // troll
    (0, 2048, 190, 7, -2, "1x9/1x9/2x9"),      // black unicorn
    (20, 6144, 350, 8, 1, "1x10"),             // vampire
    (0, 0, 55, 5, 4, "1x6"),                   // wraith
    (30, 0, 100, 7, 7, "4x4"),                 // xeroc
    (30, 0, 50, 4, 6, "1x6/1x6"),              // yeti
    (0, 2048, 6, 2, 8, "1x8"),                 // zombie
];

pub const RUNNING: i32 = 0o20000;
pub const HELD: i32 = 0o400;
pub const HASTED: i32 = 0o100;
pub const MEAN: i32 = 0o4000;
const BLIND: i32 = 0o4;
const CAN_SEE_INVISIBLE: i32 = 0o2;
const INVISIBLE: i32 = 0o2000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Destination {
    Hero,
    Item(u32),
    Gold(usize),
}

#[derive(Debug, Clone)]
pub struct Monster {
    pub uid: u32,
    pub kind: u8,
    pub disguise: u8,
    pub pos: Coord,
    pub old_char: u8,
    pub room: Option<RoomId>,
    pub dest: Option<Destination>,
    pub turn: bool,
    pub flags: i32,
    pub strength: i32,
    pub experience: i32,
    pub level: i32,
    pub armor: i32,
    pub hp: i32,
    pub max_hp: i32,
    pub damage: String,
    pub pack: Vec<Item>,
}

impl Monster {
    pub fn carry_chance(&self) -> i32 {
        SPECIES[(self.kind - b'A') as usize].0
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LevelLog {
    pub turn: i32,
    pub depth: i32,
    pub kind: &'static str,
    pub pos: Option<Coord>,
    pub detail: String,
}

#[derive(Debug, Clone)]
pub struct Level {
    pub log_turn: i32,
    pub dungeon: Dungeon,
    pub items: ItemGenerator,
    pub last_uid: u32,
    pub monsters: Vec<Monster>,
    pub objects: Vec<Item>,
    pub detached_item_positions: Vec<(u32, Coord)>,
    pub monster_cells: [Option<u32>; CELLS],
    pub depth: i32,
    pub max_depth: i32,
    pub hero: Coord,
    pub hero_room: Option<RoomId>,
    pub player_flags: i32,
    pub wearing_aggravation: bool,
    pub amulet: bool,
    pub stairs: Coord,
    pub seen_stairs: bool,
    pub ntraps: i32,
    pub treasure_pos: Coord,
    pub fix_treasure_overlap: bool,
    pub monster_damage: [String; 26],
    pub logs: Vec<LevelLog>,
}

fn cell(pos: Coord) -> usize {
    (pos.y * 80 + pos.x) as usize
}

fn step_ok(ch: u8) -> bool {
    !matches!(ch, b' ' | b'|' | b'-') && !ch.is_ascii_alphabetic()
}

pub fn random_species(depth: i32, wandering: bool, rng: &mut Rng) -> u8 {
    let table = if wandering { WANDERERS } else { LEVEL_MONSTERS };
    loop {
        let mut d = depth + rng.rnd(10) - 6;
        if d < 0 {
            d = rng.rnd(5);
        }
        if d > 25 {
            d = rng.rnd(5) + 21;
        }
        let species = table[d as usize];
        if species != b' ' {
            return species;
        }
    }
}

impl Level {
    pub fn new(items: ItemGenerator, last_uid: u32, fix_passage12: bool) -> Self {
        Self {
            log_turn: 0,
            dungeon: Dungeon::new(fix_passage12),
            items,
            last_uid,
            monsters: Vec::new(),
            objects: Vec::new(),
            detached_item_positions: Vec::new(),
            monster_cells: [None; CELLS],
            depth: 1,
            max_depth: 1,
            hero: Coord::default(),
            hero_room: None,
            player_flags: 0,
            wearing_aggravation: false,
            amulet: false,
            stairs: Coord::default(),
            seen_stairs: false,
            ntraps: 0,
            treasure_pos: Coord::default(),
            fix_treasure_overlap: false,
            monster_damage: std::array::from_fn(|i| SPECIES[i].5.to_owned()),
            logs: Vec::new(),
        }
    }

    /// Python retains the coordinate when a chased gold object leaves the floor.
    pub fn remember_target(&mut self, item: &Item) {
        if self
            .monsters
            .iter()
            .any(|m| m.dest == Some(Destination::Item(item.uid)))
        {
            self.detached_item_positions.push((item.uid, item.pos));
        }
    }

    pub fn allocate_uid(&mut self) -> u32 {
        self.last_uid += 1;
        self.last_uid
    }

    pub fn generate(&mut self, depth: i32, rng: &mut Rng) {
        self.depth = depth;
        self.max_depth = self.max_depth.max(depth);
        self.player_flags &= !HELD;
        self.dungeon.clear_grid();
        self.monster_cells.fill(None);
        self.monsters.clear();
        self.objects.clear();
        self.detached_item_positions.clear();
        self.dungeon.begin_rooms(rng);
        for index in 0..self.dungeon.rooms.len() {
            self.dungeon.carve_room(index, depth, rng);
            if self.dungeon.rooms[index].flags & GONE == 0 {
                self.populate_room(index, rng);
            }
        }
        self.dungeon.do_passages(depth, rng);
        for issue in self.dungeon.diagnostics.drain(..) {
            match issue {
                Diagnostic::Connectivity { pos } => self.logs.push(LevelLog {
                    depth: self.depth,
                    turn: self.log_turn,
                    kind: "connectivity",
                    pos: Some(pos),
                    detail: "conn() did not reach epos".to_owned(),
                }),
                Diagnostic::ExitOverflow { room, pos } => {
                    let (name, i) = match room {
                        RoomId::Room(i) => ("rooms", i),
                        RoomId::Passage(i) => ("passages", i),
                    };
                    self.logs.push(LevelLog {
                        depth: self.depth,
                        turn: self.log_turn,
                        kind: "exit_overflow",
                        pos: Some(pos),
                        detail: format!("{name}[{i}] r_nexits would exceed 12"),
                    });
                }
            }
        }
        self.items.no_food += 1;
        self.put_things(rng);
        self.place_traps(rng);
        self.stairs = self.find_floor(None, 0, false, rng).0;
        self.dungeon.chars[cell(self.stairs)] = b'%';
        self.seen_stairs = false;
        for i in 0..self.monsters.len() {
            self.monsters[i].room = self.record_room_at(self.monsters[i].pos);
        }
        self.hero = self.find_floor(None, 0, true, rng).0;
    }

    fn populate_room(&mut self, index: usize, rng: &mut Rng) {
        if rng.rnd(2) == 0 && (!self.amulet || self.depth >= self.max_depth) {
            let mut gold = Item::blank(self.allocate_uid());
            gold.arm = rng.rnd(50 + 10 * self.depth) + 2;
            gold.pos = self.find_floor(Some(index), 0, false, rng).0;
            gold.class = b'*';
            gold.flags = MANY;
            gold.group = 1;
            self.dungeon.rooms[index].gold_value = gold.arm;
            self.dungeon.rooms[index].gold = gold.pos;
            self.place_item(gold);
        }
        let chance = if self.dungeon.rooms[index].gold_value > 0 {
            80
        } else {
            25
        };
        if rng.rnd(100) < chance {
            let id = self.allocate_uid();
            let pos = self.find_floor(Some(index), 0, true, rng).0;
            let kind = random_species(self.depth, false, rng);
            self.add_monster(id, pos, kind, rng);
            self.give_pack(rng);
        }
    }

    pub fn find_floor(
        &self,
        in_room: Option<usize>,
        limit: usize,
        for_monster: bool,
        rng: &mut Rng,
    ) -> (Coord, bool) {
        let mut attempts = 0;
        loop {
            let room =
                &self.dungeon.rooms[in_room.unwrap_or_else(|| self.dungeon.random_room(rng))];
            let x = room.pos.x + rng.rnd(room.size.x - 2) + 1;
            let y = room.pos.y + rng.rnd(room.size.y - 2) + 1;
            let pos = Coord::new(y, x);
            let i = cell(pos);
            let ok = if for_monster {
                self.monster_cells[i].is_none() && step_ok(self.dungeon.chars[i])
            } else {
                self.dungeon.chars[i] == if room.flags & MAZE != 0 { b'#' } else { b'.' }
            };
            attempts += 1;
            if ok || attempts == limit {
                return (pos, ok);
            }
        }
    }

    pub fn room_at(&self, pos: Coord) -> Option<RoomId> {
        let flags = self.dungeon.flags[cell(pos)];
        if flags & PASS != 0 {
            return Some(RoomId::Passage((flags & PASSAGE_NUMBER) as usize));
        }
        self.dungeon
            .rooms
            .iter()
            .position(|room| {
                (room.pos.x..=room.pos.x + room.size.x).contains(&pos.x)
                    && (room.pos.y..=room.pos.y + room.size.y).contains(&pos.y)
            })
            .map(RoomId::Room)
    }

    fn record_room_at(&mut self, pos: Coord) -> Option<RoomId> {
        let id = self.room_at(pos);
        if id.is_none() {
            self.logs.push(LevelLog {
                depth: self.depth,
                turn: self.log_turn,
                kind: "bizarre_place",
                pos: Some(pos),
                detail: "roomin() found no room".to_owned(),
            });
        }
        id
    }

    pub fn see_monster(&self, monster: &Monster) -> bool {
        if self.player_flags & BLIND != 0
            || (monster.flags & INVISIBLE != 0 && self.player_flags & CAN_SEE_INVISIBLE == 0)
        {
            return false;
        }
        let p = monster.pos;
        let dy = p.y - self.hero.y;
        let dx = p.x - self.hero.x;
        if dx * dx + dy * dy < 3 {
            return dx == 0
                || dy == 0
                || step_ok(self.dungeon.chars[cell(Coord::new(p.y, self.hero.x))])
                || step_ok(self.dungeon.chars[cell(Coord::new(self.hero.y, p.x))]);
        }
        if monster.room != self.hero_room {
            return false;
        }
        let room = match monster.room {
            Some(RoomId::Room(i)) => &self.dungeon.rooms[i],
            Some(RoomId::Passage(i)) => &self.dungeon.passages[i],
            None => return false,
        };
        room.flags & DARK == 0
    }

    pub fn find_dest(&mut self, index: usize, rng: &mut Rng) -> Destination {
        let monster = &self.monsters[index];
        let chance = monster.carry_chance();
        let mut room = monster.room;
        if chance <= 0 || room == self.hero_room || self.see_monster(monster) {
            return Destination::Hero;
        }
        for i in 0..self.objects.len() {
            let obj = &self.objects[i];
            if obj.class == b'?' && obj.which == 10 {
                continue;
            }
            let dest = Destination::Item(obj.uid);
            if self.record_room_at(obj.pos) == room && rng.rnd(100) < chance {
                if let Some(other) = self.monsters.iter().find(|m| m.dest == Some(dest)) {
                    room = other.room; // Q-39: the C loop reuses tp.
                } else {
                    return dest;
                }
            }
        }
        Destination::Hero
    }

    // New level generation has just cleared the screen. Runtime spawns may set old_char to the screen glyph.
    pub fn add_monster(&mut self, uid: u32, pos: Coord, kind: u8, rng: &mut Rng) {
        let index = (kind - b'A') as usize;
        let (_, mut flags, base_exp, base_level, base_armor, _) = SPECIES[index];
        let add = (self.depth - AMULET_LEVEL).max(0);
        let level = base_level + add;
        let hp = rng.roll(level, 8) as i32;
        let hp_exp = hp / if level == 1 { 8 } else { 6 };
        let experience = base_exp
            + add * 10
            + hp_exp
                * if level > 9 {
                    20
                } else if level > 6 {
                    4
                } else {
                    1
                };
        if self.depth > 29 {
            flags |= HASTED;
        }
        let room = self.record_room_at(pos);
        if self.monster_cells[cell(pos)].replace(uid).is_some() {
            self.logs.push(LevelLog {
                depth: self.depth,
                turn: self.log_turn,
                kind: "overlap",
                pos: Some(pos),
                detail: "new_monster placed on an occupied square".to_owned(),
            });
        }
        self.monsters.insert(
            0,
            Monster {
                uid,
                kind,
                pos,
                room,
                flags,
                level,
                experience,
                hp,
                max_hp: hp,
                armor: base_armor - add,
                damage: self.monster_damage[index].clone(),
                strength: 10,
                disguise: kind,
                old_char: b' ',
                dest: None,
                turn: true,
                pack: Vec::new(),
            },
        );
        if self.wearing_aggravation {
            self.monsters[0].flags = (self.monsters[0].flags | RUNNING) & !HELD;
            self.monsters[0].dest = Some(self.find_dest(0, rng));
        }
        if kind == b'X' {
            let count = if self.depth >= AMULET_LEVEL { 10 } else { 9 };
            self.monsters[0].disguise = DISGUISES[rng.rnd(count) as usize];
        }
    }

    fn give_pack(&mut self, rng: &mut Rng) {
        if self.depth >= self.max_depth && rng.rnd(100) < self.monsters[0].carry_chance() {
            let uid = self.allocate_uid();
            let item = self.items.next(uid, rng);
            self.monsters[0].pack.insert(0, item);
        }
    }

    fn place_item(&mut self, item: Item) {
        self.dungeon.chars[cell(item.pos)] = item.class;
        self.objects.insert(0, item);
    }

    fn put_things(&mut self, rng: &mut Rng) {
        if self.amulet && self.depth < self.max_depth {
            return;
        }
        if rng.rnd(20) == 0 {
            self.treasure_room(rng);
        }
        for _ in 0..9 {
            if rng.rnd(100) < 36 {
                let uid = self.allocate_uid();
                let mut item = self.items.next(uid, rng);
                item.pos = self.find_floor(None, 0, false, rng).0;
                self.place_item(item);
            }
        }
        if self.depth >= AMULET_LEVEL && !self.amulet {
            let mut amulet = Item::blank(self.allocate_uid());
            amulet.damage = "0x0".to_owned();
            amulet.hurled = "0x0".to_owned();
            amulet.arm = 11;
            amulet.class = b',';
            amulet.pos = self.find_floor(None, 0, false, rng).0;
            self.place_item(amulet);
        }
    }

    fn treasure_room(&mut self, rng: &mut Rng) {
        let index = self.dungeon.random_room(rng);
        let size = self.dungeon.rooms[index].size;
        let area = (size.y - 2) * (size.x - 2);
        let spots = (area - 2).min(8);
        let items = rng.rnd(spots) + 2;
        for _ in 0..items {
            let (pos, found) = self.find_floor(Some(index), 20, false, rng);
            self.treasure_pos = pos;
            let uid = self.allocate_uid();
            let mut item = self.items.next(uid, rng);
            if !found {
                if self.fix_treasure_overlap {
                    self.logs.push(LevelLog {
                        depth: self.depth,
                        turn: self.log_turn,
                        kind: "treasure_skip",
                        pos: Some(pos),
                        detail: "Q-09 fix: no free floor, item dropped".to_owned(),
                    });
                    continue;
                }
                let underlying = self.dungeon.chars[cell(pos)] as char;
                self.logs.push(LevelLog {
                    depth: self.depth,
                    turn: self.log_turn,
                    kind: "treasure_overlap",
                    pos: Some(pos),
                    detail: format!("Q-09: find_floor failed, item placed on {underlying:?}"),
                });
            }
            item.pos = pos;
            self.place_item(item);
        }
        let monsters = (rng.rnd(spots) + 2).max(items + 2).min(area);
        self.depth += 1;
        for _ in 0..monsters {
            let (pos, found) = self.find_floor(Some(index), 10, true, rng);
            self.treasure_pos = pos;
            if found {
                let uid = self.allocate_uid();
                let kind = random_species(self.depth, false, rng);
                self.add_monster(uid, pos, kind, rng);
                self.monsters[0].flags |= MEAN;
                self.give_pack(rng);
            }
        }
        self.depth -= 1;
    }

    fn has_free_floor(&self) -> bool {
        self.dungeon
            .rooms
            .iter()
            .filter(|r| r.flags & (GONE | MAZE) == 0)
            .any(|room| {
                (1..room.size.y - 1).any(|y| {
                    (1..room.size.x - 1).any(|x| {
                        self.dungeon.chars[cell(Coord::new(room.pos.y + y, room.pos.x + x))] == b'.'
                    })
                })
            })
    }

    fn place_traps(&mut self, rng: &mut Rng) {
        if rng.rnd(10) >= self.depth {
            return;
        }
        if !self
            .dungeon
            .rooms
            .iter()
            .any(|r| r.flags & (GONE | MAZE) == 0)
        {
            self.logs.push(LevelLog {
                depth: self.depth,
                turn: self.log_turn,
                kind: "no_trap_room",
                pos: None,
                detail: "Q-06: no ordinary room, traps skipped".to_owned(),
            });
            return;
        }
        self.ntraps = (rng.rnd(self.depth / 4) + 1).min(10);
        for _ in 0..self.ntraps {
            if !self.has_free_floor() {
                self.logs.push(LevelLog {
                    depth: self.depth,
                    turn: self.log_turn,
                    kind: "no_trap_floor",
                    pos: None,
                    detail: "Q-70: no free floor, remaining traps skipped".to_owned(),
                });
                break;
            }
            loop {
                let pos = self.find_floor(None, 0, false, rng).0;
                if self.dungeon.chars[cell(pos)] == b'.' {
                    self.dungeon.flags[cell(pos)] =
                        (self.dungeon.flags[cell(pos)] & !REAL) | rng.rnd(8) as u8;
                    break;
                }
            }
        }
    }
}
