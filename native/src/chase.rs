//! Monster movement and the AFTER runners daemon.

use crate::dungeon::{Coord, DARK, GONE, HEIGHT, PASSAGE_NUMBER, Room, RoomId, WIDTH};
use crate::level::{Destination, HASTED, HELD, Level, LevelLog, RUNNING};
use crate::perception::Perception;
use crate::rng::{Rng, Streams};

const FLYING: i32 = 0o40000;
const SLOW: i32 = 0o100000;
const TARGET: i32 = 0o200;
const CONFUSED: i32 = 0o1000;
const CANCELLED: i32 = 0o10;
const GREEDY: i32 = 0o40;
const BLIND: i32 = 0o4;
const DETECT_MONSTERS: i32 = 0o40000;

#[derive(Debug, Default, Clone)]
pub struct Chase {
    pub chase_this: Coord,
    pub ch_ret: Coord,
    pub delta: Coord,
    pub count: i32,
    pub quiet: i32,
    pub to_death: bool,
    pub kamikaze: bool,
    pub has_hit: bool,
    pub fix_relocate_dest: bool,
}

pub struct ChaseContext<'a> {
    pub state: &'a mut Chase,
    pub level: &'a mut Level,
    pub sight: &'a mut Perception,
    pub streams: &'a mut Streams,
}

pub trait ChaseHost {
    type End;
    /// True if the attacker has left the level (attack returned -1).
    fn attack(&mut self, ctx: &mut ChaseContext<'_>, uid: u32) -> Result<bool, Self::End>;
    fn fire_bolt(&mut self, ctx: &mut ChaseContext<'_>, shooter: Coord) -> Result<(), Self::End>;
    fn end_message(&mut self, ctx: &mut ChaseContext<'_>) -> Result<(), Self::End>;
    fn bizarre(&mut self, ctx: &mut ChaseContext<'_>, pos: Coord) -> Result<(), Self::End>;
}

fn cell(p: Coord) -> usize {
    (p.y * WIDTH as i32 + p.x) as usize
}

fn room(lv: &Level, id: RoomId) -> &Room {
    match id {
        RoomId::Room(i) => &lv.dungeon.rooms[i],
        RoomId::Passage(i) => &lv.dungeon.passages[i],
    }
}

pub fn dist(a: Coord, b: Coord) -> i32 {
    (a.x - b.x).pow(2) + (a.y - b.y).pow(2)
}

fn step_ok(ch: u8) -> bool {
    !matches!(ch, b' ' | b'|' | b'-') && !ch.is_ascii_alphabetic()
}

pub fn diag_ok(lv: &Level, start: Coord, end: Coord) -> bool {
    (0..WIDTH as i32).contains(&end.x)
        && (1..HEIGHT as i32 - 1).contains(&end.y)
        && (start.x == end.x
            || start.y == end.y
            || (step_ok(lv.dungeon.chars[cell(Coord::new(end.y, start.x))])
                && step_ok(lv.dungeon.chars[cell(Coord::new(start.y, end.x))])))
}

fn monster_index(lv: &Level, uid: u32) -> Option<usize> {
    lv.monsters.iter().position(|m| m.uid == uid)
}

fn passable_for_monster(lv: &Level, pos: Coord, avoid_mimic: bool) -> bool {
    let i = cell(pos);
    let occupant = lv.monster_cells[i]
        .and_then(|id| monster_index(lv, id))
        .map(|k| &lv.monsters[k]);
    let ch = occupant.map_or(lv.dungeon.chars[i], |m| m.disguise);
    if !step_ok(ch) || (avoid_mimic && occupant.is_some_and(|m| m.kind == b'X')) {
        return false;
    }
    !(ch == b'?'
        && lv
            .objects
            .iter()
            .find(|o| o.pos == pos)
            .is_some_and(|o| o.which == 10))
}

pub fn rndmove(lv: &Level, pos: Coord, rng: &mut Rng) -> Coord {
    let dest = Coord::new(pos.y + rng.rnd(3) - 1, pos.x + rng.rnd(3) - 1);
    if dest != pos && diag_ok(lv, pos, dest) && passable_for_monster(lv, dest, false) {
        dest
    } else {
        pos
    }
}

fn target_pos(lv: &Level, dest: Destination) -> Coord {
    match dest {
        Destination::Hero => lv.hero,
        Destination::Gold(i) => lv.dungeon.rooms[i].gold,
        Destination::Item(id) => lv
            .objects
            .iter()
            .chain(lv.monsters.iter().flat_map(|m| m.pack.iter()))
            .find(|o| o.uid == id)
            .map(|o| o.pos)
            .or_else(|| {
                lv.detached_item_positions
                    .iter()
                    .find(|(uid, _)| *uid == id)
                    .map(|(_, p)| *p)
            })
            .expect("a tracked item must retain its coordinate"),
    }
}

impl ChaseContext<'_> {
    fn log(&mut self, kind: &'static str, pos: Coord, detail: impl Into<String>) {
        self.level.logs.push(LevelLog {
            depth: self.level.depth,
            turn: self.level.log_turn,
            kind,
            pos: Some(pos),
            detail: detail.into(),
        });
    }

    fn room_at<H: ChaseHost>(
        &mut self,
        pos: Coord,
        host: &mut H,
    ) -> Result<Option<RoomId>, H::End> {
        let id = self.level.room_at(pos);
        if id.is_none() {
            host.bizarre(self, pos)?;
            self.log("bizarre_place", pos, "roomin() found no room");
        }
        Ok(id)
    }

    pub fn runto(&mut self, pos: Coord) {
        if let Some(i) =
            self.level.monster_cells[cell(pos)].and_then(|uid| monster_index(self.level, uid))
        {
            self.level.monsters[i].flags = (self.level.monsters[i].flags | RUNNING) & !HELD;
            self.level.monsters[i].dest = Some(self.level.find_dest(i, &mut self.streams.game));
        } else {
            self.log("runto_no_monster", pos, "runto() found no monster");
        }
    }

    pub fn runners<H: ChaseHost>(&mut self, host: &mut H) -> Result<(), H::End> {
        let order: Vec<u32> = self.level.monsters.iter().map(|m| m.uid).collect();
        for uid in order {
            let Some(i) = monster_index(self.level, uid) else {
                continue;
            };
            let m = &self.level.monsters[i];
            if m.flags & HELD != 0 || m.flags & RUNNING == 0 {
                continue;
            }
            let original = m.pos;
            let was_target = m.flags & TARGET != 0;
            if self.move_monster(uid, host)? {
                continue;
            }
            let Some(i) = monster_index(self.level, uid) else {
                continue;
            };
            let m = &self.level.monsters[i];
            if m.flags & FLYING != 0 && dist(self.level.hero, m.pos) >= 3 {
                self.move_monster(uid, host)?;
            }
            if let Some(i) = monster_index(self.level, uid) {
                let m = &mut self.level.monsters[i];
                if was_target && original != m.pos {
                    m.flags &= !TARGET;
                    self.state.to_death = false;
                }
            }
        }
        if self.state.has_hit {
            host.end_message(self)?;
            self.state.has_hit = false;
        }
        Ok(())
    }

    pub fn move_monster<H: ChaseHost>(&mut self, uid: u32, host: &mut H) -> Result<bool, H::End> {
        self.move_with(uid, |chase, id| chase.do_chase(id, host))
    }

    pub(crate) fn move_with<E>(
        &mut self,
        uid: u32,
        mut step: impl FnMut(&mut Self, u32) -> Result<bool, E>,
    ) -> Result<bool, E> {
        let Some(i) = monster_index(self.level, uid) else {
            return Ok(true);
        };
        let m = &self.level.monsters[i];
        if (m.flags & SLOW == 0 || m.turn) && step(self, uid)? {
            return Ok(true);
        }
        let Some(i) = monster_index(self.level, uid) else {
            return Ok(true);
        };
        if self.level.monsters[i].flags & HASTED != 0 && step(self, uid)? {
            return Ok(true);
        }
        if let Some(i) = monster_index(self.level, uid) {
            self.level.monsters[i].turn = !self.level.monsters[i].turn;
        }
        Ok(false)
    }

    pub fn do_chase<H: ChaseHost>(&mut self, uid: u32, host: &mut H) -> Result<bool, H::End> {
        let Some(i) = monster_index(self.level, uid) else {
            return Ok(true);
        };
        let mut room_id = self.level.monsters[i].room;
        if room_id.is_none() {
            let pos = self.level.monsters[i].pos;
            self.log("chase_no_room", pos, "do_chase: monster has no room");
            room_id = self.room_at(pos, host)?;
            self.level.monsters[i].room = room_id;
        }
        let Some(mut current_room) = room_id else {
            return Ok(false);
        };
        if self.level.monsters[i].flags & GREEDY != 0
            && room(self.level, current_room).gold_value == 0
        {
            self.level.monsters[i].dest = Some(Destination::Hero);
        }
        let dest = self.level.monsters[i]
            .dest
            .expect("a running monster must have a target");
        let dest_pos = target_pos(self.level, dest);
        let target_room = if dest == Destination::Hero {
            self.level.hero_room
        } else {
            self.room_at(dest_pos, host)?
        };
        let pos = self.level.monsters[i].pos;
        let hero = self.level.hero;
        let mut on_door = self.level.dungeon.chars[cell(pos)] == b'+';
        let mut nearest = 32767;
        loop {
            if Some(current_room) != target_room {
                for &exit in &room(self.level, current_room).exits {
                    let d = dist(dest_pos, exit);
                    if d < nearest {
                        nearest = d;
                        self.state.chase_this = exit;
                    }
                }
                if on_door {
                    current_room = RoomId::Passage(
                        (self.level.dungeon.flags[cell(pos)] & PASSAGE_NUMBER) as usize,
                    );
                    on_door = false;
                    continue;
                }
            } else {
                self.state.chase_this = dest_pos;
                let dy = hero.y - pos.y;
                let dx = hero.x - pos.x;
                if self.level.monsters[i].kind == b'D'
                    && (dx == 0 || dy == 0 || dx.abs() == dy.abs())
                    && dist(pos, hero) <= 36
                    && self.level.monsters[i].flags & CANCELLED == 0
                    && self.streams.game.rnd(5) == 0
                {
                    self.state.delta = Coord::new(dy.signum(), dx.signum());
                    let was_target = self.level.monsters[i].flags & TARGET != 0;
                    if self.state.has_hit {
                        host.end_message(self)?;
                    }
                    host.fire_bolt(self, pos)?;
                    self.sight.running = false;
                    self.state.count = 0;
                    self.state.quiet = 0;
                    let is_target = monster_index(self.level, uid)
                        .map_or(was_target, |k| self.level.monsters[k].flags & TARGET != 0);
                    if self.state.to_death && !is_target {
                        self.state.to_death = false;
                        self.state.kamikaze = false;
                    }
                    return Ok(false);
                }
            }
            break;
        }
        let mut stop = false;
        let this = self.state.chase_this;
        if !self.chase(i, this) {
            if this == hero {
                return host.attack(self, uid);
            }
            if this == dest_pos {
                if let Destination::Item(id) = dest {
                    if let Some(at) = self.level.objects.iter().position(|o| o.uid == id) {
                        let item = self.level.objects.remove(at);
                        let flags = room(self.level, room_id.unwrap()).flags;
                        self.level.dungeon.chars[cell(item.pos)] =
                            if flags & GONE != 0 { b'#' } else { b'.' };
                        self.level.monsters[i].pack.insert(0, item);
                        self.level.monsters[i].dest =
                            Some(self.level.find_dest(i, &mut self.streams.game));
                    }
                }
                stop = self.level.monsters[i].kind != b'F';
            }
        } else if self.level.monsters[i].kind == b'F' {
            return Ok(false);
        }
        self.relocate(i, self.state.ch_ret, host)?;
        let m = &self.level.monsters[i];
        if stop && m.pos == target_pos(self.level, m.dest.unwrap()) {
            self.level.monsters[i].flags &= !RUNNING;
        }
        Ok(false)
    }

    pub fn relocate<H: ChaseHost>(
        &mut self,
        i: usize,
        dest: Coord,
        host: &mut H,
    ) -> Result<(), H::End> {
        let pos = self.level.monsters[i].pos;
        if pos != dest {
            let uid = self.level.monsters[i].uid;
            let previous_room = self.level.monsters[i].room;
            let old_ch = self.level.monsters[i].old_char;
            self.sight.screen.put(pos, old_ch as char, false);
            self.level.monsters[i].room = self.room_at(dest, host)?;
            let new_room = self.level.monsters[i].room;
            let visible_ch = self.sight.screen.get(dest) as u8;
            let mut ch = visible_ch;
            if self.level.player_flags & BLIND == 0 {
                if (old_ch == b'.' || ch == b'.')
                    && new_room.is_some_and(|r| room(self.level, r).flags & DARK != 0)
                {
                    ch = b' ';
                } else if dist(dest, self.level.hero) <= 3 && self.sight.see_floor {
                    ch = self.level.dungeon.chars[cell(dest)];
                }
            }
            self.level.monsters[i].old_char = ch;
            if self.level.monster_cells[cell(pos)] != Some(uid) {
                self.log("overlap", pos, "relocate: old square held another creature");
            }
            self.level.monster_cells[cell(pos)] = None;
            if self.state.fix_relocate_dest && previous_room != new_room {
                self.level.monsters[i].dest = Some(self.level.find_dest(i, &mut self.streams.game));
            }
            let kind = self.level.monsters[i].kind as char;
            if let Some(j) =
                self.level.monster_cells[cell(dest)].and_then(|id| monster_index(self.level, id))
                && j != i
            {
                self.log(
                    "overlap",
                    dest,
                    format!(
                        "Q-37: {kind} moved onto {}",
                        self.level.monsters[j].kind as char
                    ),
                );
            }
            if dest == self.level.hero {
                self.log("overlap", dest, format!("Q-37: {kind} moved onto the hero"));
            }
            self.level.monsters[i].pos = dest;
            self.level.monster_cells[cell(dest)] = Some(uid);
        }
        let m = &self.level.monsters[i];
        if self.level.see_monster(m) {
            self.sight.screen.put(dest, m.disguise as char, false);
        } else if self.level.player_flags & DETECT_MONSTERS != 0 {
            self.sight.screen.put(dest, m.kind as char, true);
        }
        Ok(())
    }

    pub fn chase(&mut self, i: usize, end: Coord) -> bool {
        let m = &self.level.monsters[i];
        let pos = m.pos;
        let rng = &mut self.streams.game;
        let confused = (m.flags & CONFUSED != 0 && rng.rnd(5) != 0)
            || (m.kind == b'P' && rng.rnd(5) == 0)
            || (m.kind == b'B' && rng.rnd(2) == 0);
        let mut chosen = pos;
        if confused {
            chosen = rndmove(self.level, pos, rng);
            if rng.rnd(20) == 0 {
                self.level.monsters[i].flags &= !CONFUSED;
            }
        } else {
            let mut best = dist(pos, end);
            let mut ties = 1;
            for x in (pos.x - 1).max(0)..=(pos.x + 1).min(WIDTH as i32 - 1) {
                for y in pos.y - 1..=(pos.y + 1).min(HEIGHT as i32 - 2) {
                    let p = Coord::new(y, x);
                    if !diag_ok(self.level, pos, p) || !passable_for_monster(self.level, p, true) {
                        continue;
                    }
                    let d = dist(p, end);
                    if d < best {
                        best = d;
                        ties = 1;
                        chosen = p;
                    } else if d == best {
                        ties += 1;
                        if rng.rnd(ties) == 0 {
                            chosen = p;
                        }
                    }
                }
            }
        }
        self.state.ch_ret = chosen;
        chosen != end && chosen != self.level.hero
    }
}
