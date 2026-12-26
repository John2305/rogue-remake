//! Player movement, traps, teleportation and wandering monsters.

use crate::chase::{ChaseContext, diag_ok, rndmove};
use crate::combat::{Ring, change_strength, save_throw, swing};
use crate::dungeon::{Coord, DARK, GONE, HEIGHT, PASS, REAL, RoomId, WIDTH};
use crate::item_tables::RAINBOW;
use crate::items::{Item, init_weapon};
use crate::level::{HELD, LevelLog, RUNNING, random_species};
use crate::messages::Record;
use crate::world::{Context, Stop};

const SEEN: u8 = 0x40;
const BLIND: i32 = 0o4;
const LEVITATING: i32 = 0o10;
const CONFUSED: i32 = 0o1000;
const HALLUCINATING: i32 = 0o4000;
const DETECT: i32 = 0o40000;

const MYSTERIES: [(&str, &str); 11] = [
    ("trap.myst.0", "you are suddenly in a parallel dimension"),
    ("trap.myst.1", "the light in here suddenly seems {}"),
    ("trap.myst.2", "you feel a sting in the side of your neck"),
    (
        "trap.myst.3",
        "multi-colored lines swirl around you, then fade",
    ),
    ("trap.myst.4", "a {} light flashes in your eyes"),
    ("trap.myst.5", "a spike shoots past your ear!"),
    ("trap.myst.6", "{} sparks dance across your armor"),
    ("trap.myst.7", "you suddenly feel very thirsty"),
    ("trap.myst.8", "you feel time speed up suddenly"),
    ("trap.myst.9", "time now seems to be going slower"),
    ("trap.myst.10", "you pack turns {}!"),
];

#[derive(Debug, Default, Clone)]
pub struct Movement {
    pub nh: Coord,
    pub tele_c: Coord,
    pub wander_cp: Coord,
    pub take: u8,
}

pub trait MoveHost {
    fn fight(&mut self, ctx: &mut Context<'_>, target: Coord) -> Result<(), Stop>;
    fn death(&mut self, ctx: &mut Context<'_>, killer: char) -> Stop;
}

fn cell(p: Coord) -> usize {
    (p.y * WIDTH as i32 + p.x) as usize
}

fn in_bounds(p: Coord) -> bool {
    (0..WIDTH as i32).contains(&p.x) && (1..HEIGHT as i32 - 1).contains(&p.y)
}

impl Context<'_> {
    fn trap_message(&mut self, id: &'static str, text: &str) -> Result<(), Stop> {
        self.message(text, Record::new(id))?;
        Ok(())
    }

    fn ring_bonus(&self, left: usize, which: usize) -> Option<i32> {
        let ring =
            self.runtime.inventory.rings[left].and_then(|uid| self.runtime.inventory.get(uid))?;
        (ring.which == which).then_some(ring.arm)
    }

    fn wearing(&self, which: usize) -> bool {
        self.ring_bonus(0, which).is_some() || self.ring_bonus(1, which).is_some()
    }

    pub fn floor_at(&self) -> char {
        let lv = &self.level;
        let ch = lv.dungeon.chars[cell(lv.hero)] as char;
        if ch != '.' {
            return ch;
        }
        let flags = match lv.hero_room {
            Some(RoomId::Room(i)) => lv.dungeon.rooms[i].flags,
            Some(RoomId::Passage(i)) => lv.dungeon.passages[i].flags,
            None => 0,
        };
        if flags & GONE != 0 {
            '#'
        } else if flags & DARK != 0 && lv.player_flags & BLIND == 0 && !self.sight.see_floor {
            ' '
        } else {
            '.'
        }
    }

    fn turn_ok(&self, p: Coord) -> bool {
        let i = cell(p);
        self.level.dungeon.chars[i] == b'+'
            || self.level.dungeon.flags[i] & (REAL | PASS) == (REAL | PASS)
    }

    pub fn do_run(&mut self, dir: u8) {
        self.sight.running = true;
        self.sight.after = false;
        self.sight.run_key = dir;
    }

    pub fn do_move<H: MoveHost>(&mut self, dy: i32, dx: i32, host: &mut H) -> Result<(), Stop> {
        self.sight.first_move = false;
        if self.runtime.no_move != 0 {
            self.runtime.no_move -= 1;
            return self.trap_message("move.stuck", "you are still stuck in the bear trap");
        }
        let hero = self.level.hero;
        let mut nh = if self.level.player_flags & CONFUSED != 0 && self.streams.game.rnd(5) != 0 {
            let p = rndmove(self.level, hero, &mut self.streams.game);
            if p == hero {
                self.runtime.motion.nh = p;
                self.sight.after = false;
                self.sight.running = false;
                self.runtime.chase.to_death = false;
                return Ok(());
            }
            p
        } else {
            Coord::new(hero.y + dy, hero.x + dx)
        };
        let mut flags: u8;
        let mut ch: u8;
        loop {
            self.runtime.motion.nh = nh;
            if in_bounds(nh) {
                if !diag_ok(self.level, hero, nh) {
                    self.sight.after = false;
                    self.sight.running = false;
                    return Ok(());
                }
                if self.sight.running && nh == hero {
                    self.sight.after = false;
                    self.sight.running = false;
                }
                let i = cell(nh);
                flags = self.level.dungeon.flags[i];
                ch = self.level.monster_cells[i]
                    .and_then(|id| self.level.monsters.iter().find(|m| m.uid == id))
                    .map_or(self.level.dungeon.chars[i], |m| m.disguise);
                if flags & REAL == 0 && ch == b'.' {
                    if self.level.player_flags & LEVITATING == 0 {
                        ch = b'^';
                        self.level.dungeon.chars[i] = ch;
                        self.level.dungeon.flags[i] |= REAL;
                    }
                } else if self.level.player_flags & HELD != 0 && ch != b'F' {
                    return self.trap_message("move.held", "you are being held");
                }
                if !matches!(ch, b' ' | b'|' | b'-') {
                    break;
                }
            }
            let gone = match self.level.hero_room {
                Some(RoomId::Room(i)) => self.level.dungeon.rooms[i].flags & GONE != 0,
                Some(RoomId::Passage(i)) => self.level.dungeon.passages[i].flags & GONE != 0,
                None => false,
            };
            if self.runtime.options.passgo
                && self.sight.running
                && gone
                && self.level.player_flags & BLIND == 0
            {
                let (a, b, dirs) = match self.sight.run_key {
                    b'h' | b'l' => (
                        Coord::new(hero.y - 1, hero.x),
                        Coord::new(hero.y + 1, hero.x),
                        [b'k', b'j'],
                    ),
                    b'j' | b'k' => (
                        Coord::new(hero.y, hero.x - 1),
                        Coord::new(hero.y, hero.x + 1),
                        [b'h', b'l'],
                    ),
                    _ => (Coord::default(), Coord::default(), [0, 0]),
                };
                let first = in_bounds(a) && self.turn_ok(a);
                let second = in_bounds(b) && self.turn_ok(b);
                if first != second {
                    nh = if first { a } else { b };
                    self.sight.run_key = dirs[usize::from(second)];
                    self.level.dungeon.flags[cell(hero)] |= SEEN;
                    continue;
                }
            }
            self.sight.running = false;
            self.sight.after = false;
            return Ok(());
        }
        match ch {
            b'+' => {
                self.sight.running = false;
                if self.level.dungeon.flags[cell(hero)] & PASS != 0 {
                    self.sight
                        .enter_room(self.level, nh, self.streams, self.runtime)?;
                }
            }
            b'^' => {
                let tr = self.be_trapped(nh, host)?;
                if tr == 0 || tr == 4 {
                    return Ok(());
                }
            }
            b'#' => self.level.hero_room = self.level.room_at(hero),
            b'.' => {
                if flags & REAL == 0 {
                    self.be_trapped(hero, host)?;
                }
            }
            _ => {
                if ch == b'%' {
                    self.level.seen_stairs = true;
                }
                self.sight.running = false;
                if ch.is_ascii_uppercase() || self.level.monster_cells[cell(nh)].is_some() {
                    return host.fight(self, nh);
                }
                if ch != b'%' {
                    self.runtime.motion.take = ch;
                }
            }
        }
        self.sight.screen.put(hero, self.floor_at(), false);
        if flags & PASS != 0 && self.level.dungeon.chars[cell(self.sight.old_pos)] == b'+' {
            self.sight
                .leave_room(self.level, nh, self.streams, self.runtime)?;
        }
        self.level.hero = nh;
        Ok(())
    }

    pub fn teleport(&mut self) -> Result<(), Stop> {
        let old = self.level.hero;
        self.sight.screen.put(old, self.floor_at(), false);
        let dest = self
            .level
            .find_floor(None, 0, true, &mut self.streams.game)
            .0;
        self.runtime.motion.tele_c = dest;
        if self.level.room_at(dest) != self.level.hero_room {
            self.sight
                .leave_room(self.level, old, self.streams, self.runtime)?;
            self.level.hero = dest;
            self.sight
                .enter_room(self.level, dest, self.streams, self.runtime)?;
        } else {
            self.level.hero = dest;
            self.sight
                .look(self.level, true, self.streams, self.runtime)?;
        }
        self.sight.screen.put(dest, '@', false);
        if self.level.player_flags & HELD != 0 {
            self.level.player_flags &= !HELD;
            self.runtime.battle.vf_hit = 0;
            self.level.monster_damage[5] = "000x0".into();
        }
        self.runtime.no_move = 0;
        self.runtime.chase.count = 0;
        self.sight.running = false;
        self.runtime.io.pending_keys.clear();
        Ok(())
    }

    pub fn fallpos(&mut self, pos: Coord, prior: Coord) -> (Coord, bool) {
        let mut count = 0;
        let mut out = prior;
        for y in pos.y - 1..=pos.y + 1 {
            for x in pos.x - 1..=pos.x + 1 {
                let p = Coord::new(y, x);
                if p == self.level.hero
                    || !(0..HEIGHT as i32).contains(&y)
                    || !(0..WIDTH as i32).contains(&x)
                {
                    continue;
                }
                if matches!(self.level.dungeon.chars[cell(p)], b'.' | b'#') {
                    count += 1;
                    if self.streams.game.rnd(count) == 0 {
                        out = p;
                    }
                }
            }
        }
        (out, count != 0)
    }

    /// Return the item on failure, allowing the caller to emit fall.vanish when requested.
    pub fn fall(&mut self, mut item: Item) -> Option<Item> {
        let (pos, success) = self.fallpos(item.pos, self.runtime.battle.fall_pos);
        self.runtime.battle.fall_pos = pos;
        if !success {
            return Some(item);
        }
        let i = cell(pos);
        self.level.dungeon.chars[i] = item.class;
        item.pos = pos;
        if self.sight.can_see(self.level, pos) {
            if let Some(m) = self.level.monster_cells[i]
                .and_then(|id| self.level.monsters.iter_mut().find(|m| m.uid == id))
            {
                m.old_char = item.class;
            } else {
                self.sight.screen.put(pos, item.class as char, false);
            }
        }
        self.level.objects.insert(0, item);
        None
    }

    pub fn rust_armor(&mut self) -> Result<(), Stop> {
        let Some(id) = self.runtime.inventory.armor else {
            return Ok(());
        };
        let Some(arm) = self.runtime.inventory.get(id) else {
            return Ok(());
        };
        if arm.class != b']' || arm.which == 0 || arm.arm >= 9 {
            return Ok(());
        }
        if arm.flags & 0o40 != 0 || self.wearing(13) {
            if !self.runtime.chase.to_death {
                self.trap_message("rust.vanish", "the rust vanishes instantly")?;
            }
        } else {
            self.runtime.inventory.get_mut(id).unwrap().arm += 1;
            let terse = self.runtime.options.terse;
            let text = if terse {
                "your armor weakens"
            } else {
                "your armor appears to be weaker now. Oh my!"
            };
            self.message(text, Record::new("rust.weaker").arg("terse", terse))?;
        }
        Ok(())
    }

    pub fn be_trapped<H: MoveHost>(&mut self, pos: Coord, host: &mut H) -> Result<u8, Stop> {
        if self.level.player_flags & LEVITATING != 0 {
            return Ok(6);
        }
        self.sight.running = false;
        self.runtime.chase.count = 0;
        let i = cell(pos);
        self.level.dungeon.chars[i] = b'^';
        let trap = self.level.dungeon.flags[i] & 7;
        self.level.dungeon.flags[i] |= SEEN;
        let lvl = self.runtime.player.level;
        match trap {
            0 => {
                self.level
                    .generate(self.level.depth + 1, &mut self.streams.game);
                self.sight
                    .finish_level(self.level, self.streams, self.runtime)?;
                self.trap_message("trap.door", "you fell into a trap!")?;
            }
            3 => {
                self.runtime.no_move += 3;
                self.trap_message("trap.bear", "you are caught in a bear trap")?;
            }
            7 => {
                let (id, format) = MYSTERIES[self.streams.display.rnd(11) as usize];
                if format.contains("{}") {
                    let color = RAINBOW[self.streams.display.rnd(RAINBOW.len() as i32) as usize];
                    self.message(
                        &format.replace("{}", color),
                        Record::new(id)
                            .arg("color", Record::new("w").arg("c", "color").arg("s", color)),
                    )?;
                } else {
                    self.trap_message(id, format)?;
                }
            }
            2 => {
                self.runtime.player.no_command += 5;
                self.level.player_flags &= !RUNNING;
                self.trap_message(
                    "trap.sleep",
                    "a strange white mist envelops you and you fall asleep",
                )?;
            }
            1 => {
                if swing(&mut self.streams.game, lvl - 1, self.runtime.armor, 1) {
                    self.runtime.player.hp -= self.streams.game.roll(1, 6);
                    if self.runtime.player.hp <= 0 {
                        self.trap_message("trap.arrow.kill", "an arrow killed you")?;
                        return Err(host.death(self, 'a'));
                    }
                    self.trap_message("trap.arrow.hit", "oh no! An arrow shot you")?;
                } else {
                    let mut arrow = Item::blank(self.level.allocate_uid());
                    init_weapon(
                        &mut arrow,
                        3,
                        &mut self.level.items.group,
                        &mut self.streams.game,
                    );
                    arrow.count = 1;
                    arrow.pos = self.level.hero;
                    self.fall(arrow);
                    self.trap_message("trap.arrow.miss", "an arrow shoots past you")?;
                }
            }
            4 => {
                self.teleport()?;
                self.sight.screen.put(pos, '^', false);
            }
            5 => {
                if !swing(&mut self.streams.game, lvl + 1, self.runtime.armor, 1) {
                    self.trap_message(
                        "trap.dart.miss",
                        "a small dart whizzes by your ear and vanishes",
                    )?;
                } else {
                    self.runtime.player.hp -= self.streams.game.roll(1, 4);
                    if self.runtime.player.hp <= 0 {
                        self.trap_message("trap.dart.kill", "a poisoned dart killed you")?;
                        return Err(host.death(self, 'd'));
                    }
                    if !self.wearing(2) && !save_throw(&mut self.streams.game, 0, lvl) {
                        let rings = [0, 1].map(|hand| {
                            self.ring_bonus(hand, 1).map_or(Ring::Other, Ring::Strength)
                        });
                        (self.runtime.strength, self.runtime.max_strength) = change_strength(
                            self.runtime.strength,
                            self.runtime.max_strength,
                            -1,
                            rings,
                        );
                    }
                    self.trap_message(
                        "trap.dart.hit",
                        "a small dart just hit you in the shoulder",
                    )?;
                }
            }
            6 => {
                self.trap_message("trap.rust", "a gush of water hits you on the head")?;
                self.rust_armor()?;
            }
            _ => unreachable!(),
        }
        self.runtime.io.pending_keys.clear();
        Ok(trap)
    }

    pub(crate) fn wander_spot_exists(&self) -> bool {
        self.level
            .dungeon
            .rooms
            .iter()
            .filter(|r| r.flags & GONE == 0)
            .any(|r| {
                (r.pos.y + 1..r.pos.y + r.size.y - 1).any(|y| {
                    (r.pos.x + 1..r.pos.x + r.size.x - 1).any(|x| {
                        let p = Coord::new(y, x);
                        let i = cell(p);
                        let ch = self.level.dungeon.chars[i];
                        self.level.monster_cells[i].is_none()
                            && !matches!(ch, b' ' | b'-' | b'|')
                            && !ch.is_ascii_alphabetic()
                            && self.level.room_at(p) != self.level.hero_room
                    })
                })
            })
    }

    pub fn wanderer(&mut self) {
        let id = self.level.allocate_uid();
        let mut tries = 0;
        let pos = loop {
            let (p, ok) = self
                .level
                .find_floor(None, 100000, true, &mut self.streams.game);
            self.runtime.motion.wander_cp = p;
            if !ok {
                self.level.logs.push(LevelLog {
                    depth: self.level.depth,
                    turn: self.level.log_turn,
                    kind: "no_wander_spot",
                    pos: None,
                    detail: "Q-73: no free spot in any room after 100000 tries, wanderer skipped"
                        .into(),
                });
                return;
            }
            if self.level.room_at(p) != self.level.hero_room {
                break p;
            }
            tries += 1;
            if tries == 1000 && !self.wander_spot_exists() {
                self.level.logs.push(LevelLog {
                    depth: self.level.depth,
                    turn: self.level.log_turn,
                    kind: "no_wander_spot",
                    pos: None,
                    detail: "Q-73: no free spot outside proom, wanderer skipped".into(),
                });
                return;
            }
        };
        let kind = random_species(self.level.depth, true, &mut self.streams.game);
        self.level
            .add_monster(id, pos, kind, &mut self.streams.game);
        self.level.monsters[0].old_char = self.sight.screen.get(pos) as u8;
        if self.level.player_flags & DETECT != 0 {
            let ch = if self.level.player_flags & HALLUCINATING == 0 {
                kind
            } else {
                b'A' + self.streams.display.rnd(26) as u8
            };
            self.sight.screen.put(pos, ch as char, true);
        }
        ChaseContext {
            level: self.level,
            state: &mut self.runtime.chase,
            sight: self.sight,
            streams: self.streams,
        }
        .runto(pos);
    }
}
