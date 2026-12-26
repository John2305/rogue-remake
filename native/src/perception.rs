//! Player sight, screen memory and wake-up rules.

use crate::combat::{Ring, save};
use crate::dungeon::{
    CELLS, Coord, DARK, GONE, HEIGHT, MAZE, PASS, PASSAGE_NUMBER, REAL, Room, RoomId, WIDTH,
};
use crate::level::{Destination, HELD, Level, LevelLog, MEAN, RUNNING};
use crate::rng::{Rng, Streams};
use crate::screen::Screen;

const BLIND: i32 = 0o4;
const LEVITATING: i32 = 0o10;
const CANCELLED: i32 = 0o10;
const FOUND: i32 = 0o20;
const GREEDY: i32 = 0o40;
const CONFUSED: i32 = 0o1000;
const INVISIBLE: i32 = 0o2000;
const HALLUCINATING: i32 = 0o4000;
const DETECT_MONSTERS: i32 = 0o40000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Gaze {
    pub extend: bool,
    pub duration: i32,
    pub seen: bool,
}

pub trait PerceptionHost {
    type Error;
    /// Called before look or enter_room resumes. The message system may reenter
    /// look(false) on these same mutable objects while processing --More--.
    fn gaze(
        &mut self,
        sight: &mut Perception,
        level: &mut Level,
        streams: &mut Streams,
        effect: Gaze,
    ) -> Result<(), Self::Error>;
}

#[derive(Debug, Clone)]
pub struct Perception {
    pub screen: Screen,
    pub old_pos: Coord,
    pub old_room: Option<RoomId>,
    pub after: bool,
    pub see_floor: bool,
    pub jump: bool,
    pub running: bool,
    pub door_stop: bool,
    pub first_move: bool,
    pub run_key: u8,
    pub stealth: bool,
    pub player_level: i32,
    pub protection: [i32; 2],
}

impl Default for Perception {
    fn default() -> Self {
        Self {
            screen: Screen::default(),
            old_pos: Coord::default(),
            old_room: None,
            after: false,
            see_floor: true,
            jump: false,
            running: false,
            door_stop: false,
            first_move: false,
            run_key: 0,
            stealth: false,
            player_level: 1,
            protection: [0; 2],
        }
    }
}

fn cell(pos: Coord) -> usize {
    pos.y as usize * WIDTH + pos.x as usize
}

fn room_at_id(lv: &Level, id: RoomId) -> &Room {
    match id {
        RoomId::Room(i) => &lv.dungeon.rooms[i],
        RoomId::Passage(i) => &lv.dungeon.passages[i],
    }
}

fn monster_at(lv: &Level, pos: Coord) -> Option<usize> {
    let id = lv.monster_cells[cell(pos)]?;
    lv.monsters.iter().position(|m| m.uid == id)
}

fn walkable(ch: u8) -> bool {
    !matches!(ch, b' ' | b'|' | b'-') && !ch.is_ascii_alphabetic()
}

fn close(a: Coord, b: Coord) -> bool {
    (a.x - b.x).pow(2) + (a.y - b.y).pow(2) < 3
}

fn open_diagonal(lv: &Level, p: Coord) -> bool {
    lv.hero.x == p.x
        || lv.hero.y == p.y
        || walkable(lv.dungeon.chars[cell(Coord::new(p.y, lv.hero.x))])
        || walkable(lv.dungeon.chars[cell(Coord::new(lv.hero.y, p.x))])
}

fn random_item(depth: i32, rng: &mut Rng) -> char {
    b"!?=/:)]%*,"[rng.rnd(if depth >= 26 { 10 } else { 9 }) as usize] as char
}

impl Perception {
    pub fn wake_monster<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        pos: Coord,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<Option<usize>, H::Error> {
        let Some(i) = monster_at(lv, pos) else {
            lv.logs.push(LevelLog {
                depth: lv.depth,
                turn: lv.log_turn,
                kind: "wake_no_monster",
                pos: Some(pos),
                detail: "wake_monster() found no monster".to_owned(),
            });
            return Ok(None);
        };
        let m = &mut lv.monsters[i];
        // Draw before checking meanness, immobilization, stealth or levitation.
        if m.flags & RUNNING == 0
            && streams.game.rnd(3) != 0
            && m.flags & MEAN != 0
            && m.flags & HELD == 0
            && !self.stealth
            && lv.player_flags & LEVITATING == 0
        {
            m.dest = Some(Destination::Hero);
            m.flags |= RUNNING;
        }
        let gaze = m.kind == b'M'
            && lv.player_flags & (BLIND | HALLUCINATING) == 0
            && m.flags & (FOUND | CANCELLED) == 0
            && m.flags & RUNNING != 0;
        if gaze
            && (lv
                .hero_room
                .is_some_and(|r| room_at_id(lv, r).flags & DARK == 0)
                || close(pos, lv.hero))
        {
            lv.monsters[i].flags |= FOUND;
            if !save(
                &mut streams.game,
                3,
                self.player_level,
                self.protection.map(Ring::Protection),
            ) {
                let extend = lv.player_flags & CONFUSED != 0;
                let duration = streams.game.spread(20);
                lv.player_flags |= CONFUSED;
                let seen =
                    lv.see_monster(&lv.monsters[i]) || lv.player_flags & DETECT_MONSTERS != 0;
                host.gaze(
                    self,
                    lv,
                    streams,
                    Gaze {
                        duration,
                        extend,
                        seen,
                    },
                )?;
            }
        }
        if lv.monsters[i].flags & GREEDY != 0 && lv.monsters[i].flags & RUNNING == 0 {
            lv.monsters[i].flags |= RUNNING;
            let dest = match lv.hero_room {
                Some(RoomId::Room(r)) if lv.dungeon.rooms[r].gold_value != 0 => {
                    Destination::Gold(r)
                }
                _ => Destination::Hero,
            };
            lv.monsters[i].dest = Some(dest);
        }
        Ok(Some(i))
    }

    pub fn door_open<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        id: RoomId,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<(), H::Error> {
        let room = room_at_id(lv, id);
        if room.flags & GONE != 0 {
            return Ok(());
        }
        let (pos, size) = (room.pos, room.size);
        for y in pos.y..pos.y + size.y {
            for x in pos.x..pos.x + size.x {
                let p = Coord::new(y, x);
                let ch = monster_at(lv, p)
                    .map_or(lv.dungeon.chars[cell(p)], |i| lv.monsters[i].disguise);
                if ch.is_ascii_uppercase() {
                    self.wake_monster(lv, p, streams, host)?;
                }
            }
        }
        Ok(())
    }

    pub fn enter_room<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        pos: Coord,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<(), H::Error> {
        lv.hero_room = lv.room_at(pos);
        let Some(id) = lv.hero_room else {
            return Ok(());
        };
        self.door_open(lv, id, streams, host)?;
        let room = room_at_id(lv, id);
        if room.flags & DARK != 0 || lv.player_flags & BLIND != 0 {
            return Ok(());
        }
        let (origin, size) = (room.pos, room.size);
        for y in origin.y..origin.y + size.y {
            for x in origin.x..origin.x + size.x {
                let p = Coord::new(y, x);
                let ground = lv.dungeon.chars[cell(p)];
                if let Some(i) = monster_at(lv, p) {
                    lv.monsters[i].old_char = ground;
                    let m = &lv.monsters[i];
                    if lv.see_monster(m) {
                        self.screen.put(p, m.disguise as char, false);
                    } else if lv.player_flags & DETECT_MONSTERS != 0 {
                        self.screen.put(p, m.disguise as char, true);
                    } else {
                        self.screen.put(p, ground as char, false);
                    }
                } else if self.screen.get(p) != ground as char {
                    self.screen.put(p, ground as char, false);
                }
            }
        }
        Ok(())
    }

    pub fn leave_room<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        pos: Coord,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<(), H::Error> {
        let Some(id) = lv.hero_room else {
            return Ok(());
        };
        let room = room_at_id(lv, id);
        if room.flags & MAZE != 0 {
            return Ok(());
        }
        let (origin, size) = (room.pos, room.size);
        let floor = if room.flags & GONE != 0 {
            '#'
        } else if room.flags & DARK == 0 || lv.player_flags & BLIND != 0 {
            '.'
        } else {
            ' '
        };
        lv.hero_room = Some(RoomId::Passage(
            (lv.dungeon.flags[cell(pos)] & PASSAGE_NUMBER) as usize,
        ));
        for y in origin.y..origin.y + size.y {
            for x in origin.x..origin.x + size.x {
                let p = Coord::new(y, x);
                match self.screen.get(p) {
                    '.' if floor == ' ' => self.screen.put(p, floor, false),
                    ch if ch.is_ascii_uppercase() => {
                        if lv.player_flags & DETECT_MONSTERS != 0 {
                            self.screen.put(p, ch, true);
                        } else {
                            let new_ch = if lv.dungeon.chars[cell(p)] == b'+' {
                                '+'
                            } else {
                                floor
                            };
                            self.screen.put(p, new_ch, false);
                        }
                    }
                    _ => {}
                }
            }
        }
        self.door_open(lv, id, streams, host)?;
        Ok(())
    }

    pub fn erase_lamp(&mut self, lv: &Level, pos: Coord, id: Option<RoomId>) {
        let Some(room) = id.map(|r| room_at_id(lv, r)) else {
            return;
        };
        if !self.see_floor || room.flags & (GONE | DARK) != DARK || lv.player_flags & BLIND != 0 {
            return;
        }
        for x in pos.x - 1..=pos.x + 1 {
            for y in pos.y - 1..=pos.y + 1 {
                let p = Coord::new(y, x);
                if p != lv.hero && self.screen.get(p) == '.' {
                    self.screen.put(p, ' ', false);
                }
            }
        }
    }

    pub fn trip_ch(&self, lv: &Level, pos: Coord, ch: char, ui: &mut Rng) -> char {
        if lv.player_flags & HALLUCINATING != 0
            && self.after
            && !matches!(ch, '.' | ' ' | '#' | '-' | '|' | '+' | '^')
            && (pos != lv.stairs || !lv.seen_stairs)
        {
            random_item(lv.depth, ui)
        } else {
            ch
        }
    }

    pub fn look<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        wake: bool,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<(), H::Error> {
        let hero = lv.hero;
        if self.old_pos != hero {
            self.erase_lamp(lv, self.old_pos, self.old_room);
            self.old_pos = hero;
            self.old_room = lv.hero_room;
        }
        let pc = lv.dungeon.chars[cell(hero)];
        let pf = lv.dungeon.flags[cell(hero)];
        let mut passages = 0;
        for y in (hero.y - 1).max(1)..=(hero.y + 1).min(HEIGHT as i32 - 2) {
            for x in (hero.x - 1).max(0)..=(hero.x + 1).min(WIDTH as i32 - 1) {
                let pos = Coord::new(y, x);
                if pos == hero && lv.player_flags & BLIND == 0 {
                    continue;
                }
                let i = cell(pos);
                let ground = lv.dungeon.chars[i];
                let f = lv.dungeon.flags[i];
                if ground == b' ' || (pc != b'+' && ground != b'+' && pf & PASS != f & PASS) {
                    continue;
                }
                if (f & PASS != 0 || ground == b'+')
                    && (pf & PASS != 0 || pc == b'+')
                    && !open_diagonal(lv, pos)
                {
                    continue;
                }
                let mut ch = ground as char;
                let m = monster_at(lv, pos);
                if let Some(mon) = m {
                    if lv.player_flags & DETECT_MONSTERS != 0
                        && lv.monsters[mon].flags & INVISIBLE != 0
                    {
                        if self.door_stop && !self.first_move {
                            self.running = false;
                        }
                        continue;
                    }
                    if wake {
                        self.wake_monster(lv, pos, streams, host)?;
                    }
                    if lv.see_monster(&lv.monsters[mon]) {
                        ch = if lv.player_flags & HALLUCINATING != 0 {
                            (b'A' + streams.display.rnd(26) as u8) as char
                        } else {
                            lv.monsters[mon].disguise as char
                        };
                    }
                } else {
                    ch = self.trip_ch(lv, pos, ch, &mut streams.display);
                }
                if lv.player_flags & BLIND != 0 && pos != hero {
                    continue;
                }
                if ch == '.'
                    && !self.see_floor
                    && lv
                        .hero_room
                        .is_some_and(|r| room_at_id(lv, r).flags & DARK != 0)
                {
                    ch = ' ';
                }
                if m.is_some() || ch != self.screen.chars[i] {
                    self.screen.put(pos, ch, false);
                }
                if self.door_stop
                    && !self.first_move
                    && self.running
                    && self.in_run_direction(pos, hero)
                {
                    let cardinal = x == hero.x || y == hero.y;
                    match ch {
                        '+' if cardinal => self.running = false,
                        '#' if cardinal => passages += 1,
                        '+' | '#' | '.' | '|' | '-' | ' ' => {}
                        _ => self.running = false,
                    }
                }
            }
        }
        if self.door_stop && !self.first_move && passages > 1 {
            self.running = false;
        }
        if !self.running || !self.jump {
            self.screen.put(hero, '@', false);
        }
        Ok(())
    }

    fn in_run_direction(&self, p: Coord, hero: Coord) -> bool {
        let (dy, dx) = (p.y - hero.y, p.x - hero.x);
        match self.run_key {
            b'h' => dx != 1,
            b'j' => dy != -1,
            b'k' => dy != 1,
            b'l' => dx != -1,
            b'y' => dy + dx < 1,
            b'u' => dy - dx < 1,
            b'n' => dy + dx > -1,
            b'b' => dy - dx > -1,
            _ => true,
        }
    }

    pub fn can_see(&self, lv: &Level, pos: Coord) -> bool {
        if lv.player_flags & BLIND != 0 {
            return false;
        }
        if close(lv.hero, pos) {
            return lv.dungeon.flags[cell(pos)] & PASS == 0 || open_diagonal(lv, pos);
        }
        lv.hero_room
            .is_some_and(|r| lv.room_at(pos) == Some(r) && room_at_id(lv, r).flags & DARK == 0)
    }

    pub fn visible(&self, lv: &Level) -> [bool; CELLS] {
        let mut result = [false; CELLS];
        let h = lv.hero;
        result[cell(h)] = true;
        if lv.player_flags & BLIND != 0 {
            return result;
        }
        let known_pass = |i: usize| {
            lv.dungeon.flags[i] & (PASS | REAL) == PASS | REAL && self.screen.chars[i] != ' '
        };
        let known_ch = |p: Coord| {
            let i = cell(p);
            if lv.dungeon.flags[i] & PASS != 0 && self.screen.chars[i] == ' ' {
                b' '
            } else {
                lv.dungeon.chars[i]
            }
        };
        for y in (h.y - 1).max(1)..=(h.y + 1).min(HEIGHT as i32 - 2) {
            for x in (h.x - 1).max(0)..=(h.x + 1).min(WIDTH as i32 - 1) {
                let i = cell(Coord::new(y, x));
                if known_pass(i)
                    && y != h.y
                    && x != h.x
                    && !walkable(known_ch(Coord::new(y, h.x)))
                    && !walkable(known_ch(Coord::new(h.y, x)))
                {
                    continue;
                }
                result[i] = true;
            }
        }
        if let Some(RoomId::Room(r)) = lv.hero_room {
            let room = &lv.dungeon.rooms[r];
            if room.flags & DARK == 0 {
                for y in room.pos.y.max(1)..=(room.pos.y + room.size.y).min(HEIGHT as i32 - 2) {
                    for x in room.pos.x.max(0)..=(room.pos.x + room.size.x).min(WIDTH as i32 - 1) {
                        let i = cell(Coord::new(y, x));
                        if !known_pass(i)
                            && !lv.dungeon.rooms[..r].iter().any(|earlier| {
                                (earlier.pos.x..=earlier.pos.x + earlier.size.x).contains(&x)
                                    && (earlier.pos.y..=earlier.pos.y + earlier.size.y).contains(&y)
                            })
                        {
                            result[i] = true;
                        }
                    }
                }
            }
        }
        result
    }

    pub fn turn_see(&mut self, lv: &mut Level, off: bool, ui: &mut Rng) -> bool {
        let mut added = false;
        for m in &lv.monsters {
            let visible = lv.see_monster(m);
            if off {
                if !visible {
                    self.screen.put(m.pos, m.old_char as char, false);
                }
            } else {
                let ch = if lv.player_flags & HALLUCINATING != 0 {
                    b'A' + ui.rnd(26) as u8
                } else {
                    m.kind
                };
                self.screen.put(m.pos, ch as char, !visible);
                added |= !visible;
            }
        }
        if off {
            lv.player_flags &= !DETECT_MONSTERS;
        } else {
            lv.player_flags |= DETECT_MONSTERS;
        }
        added
    }

    pub fn visuals(&mut self, lv: &Level, ui: &mut Rng) {
        if !self.after || (self.running && self.jump) {
            return;
        }
        for o in &lv.objects {
            if self.can_see(lv, o.pos) {
                self.screen.put(o.pos, random_item(lv.depth, ui), false);
            }
        }
        if !lv.seen_stairs && self.can_see(lv, lv.stairs) {
            self.screen.put(lv.stairs, random_item(lv.depth, ui), false);
        }
        for m in &lv.monsters {
            if lv.see_monster(m) {
                let ch = if m.kind == b'X' && m.disguise != b'X' {
                    random_item(lv.depth, ui)
                } else {
                    (b'A' + ui.rnd(26) as u8) as char
                };
                self.screen.put(m.pos, ch, false);
            } else if lv.player_flags & DETECT_MONSTERS != 0 {
                self.screen
                    .put(m.pos, (b'A' + ui.rnd(26) as u8) as char, true);
            }
        }
    }

    /// Call after Level::generate. A freshly generated level has a cleared screen.
    pub fn finish_level<H: PerceptionHost + ?Sized>(
        &mut self,
        lv: &mut Level,
        streams: &mut Streams,
        host: &mut H,
    ) -> Result<(), H::Error> {
        self.screen.clear();
        self.enter_room(lv, lv.hero, streams, host)?;
        self.screen.put(lv.hero, '@', false);
        if lv.player_flags & DETECT_MONSTERS != 0 {
            self.turn_see(lv, false, &mut streams.display);
        }
        if lv.player_flags & HALLUCINATING != 0 {
            self.visuals(lv, &mut streams.display);
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::items::ItemGenerator;

    struct Reentrant {
        abort: bool,
        effect: Option<Gaze>,
    }

    impl PerceptionHost for Reentrant {
        type Error = &'static str;
        fn gaze(
            &mut self,
            p: &mut Perception,
            lv: &mut Level,
            rng: &mut Streams,
            effect: Gaze,
        ) -> Result<(), Self::Error> {
            self.effect = Some(effect);
            assert_eq!(rng.game.state(), 153862390);
            assert_eq!(lv.player_flags, 512);
            assert_eq!(lv.monsters[0].flags, 8208);
            assert_eq!(p.screen.get(Coord::new(9, 39)), ' ');
            assert_eq!(p.screen.get(Coord::new(11, 41)), ' ');
            assert_eq!(p.screen.get(lv.hero), ' ');
            p.look(lv, false, rng, self)?;
            p.screen.put(Coord::new(11, 41), '~', false);
            if self.abort { Err("quit") } else { Ok(()) }
        }
    }

    #[test]
    fn gaze_reenters_at_the_trigger_cell_and_propagates_quit() {
        for abort in [false, true] {
            let mut streams = Streams::new(1);
            let (items, _) = ItemGenerator::start(&mut streams.game);
            let mut lv = Level::new(items, 6, false);
            lv.hero = Coord::new(10, 40);
            lv.hero_room = Some(RoomId::Room(4));
            lv.player_flags = if abort { CONFUSED } else { 0 };
            for y in 9..=11 {
                for x in 39..=41 {
                    lv.dungeon.chars[cell(Coord::new(y, x))] = b'.';
                }
            }
            let pos = Coord::new(9, 39);
            lv.add_monster(777, pos, b'M', &mut streams.game);
            lv.monsters[0].room = lv.hero_room;
            lv.monsters[0].flags = RUNNING;
            streams.game = Rng::new(0);
            let mut p = Perception {
                old_pos: lv.hero,
                old_room: lv.hero_room,
                ..Default::default()
            };
            let mut host = Reentrant {
                abort,
                effect: None,
            };
            let result = p.look(&mut lv, true, &mut streams, &mut host);
            assert_eq!(
                host.effect,
                Some(Gaze {
                    extend: abort,
                    duration: 20,
                    seen: true
                })
            );
            assert_eq!(result, if abort { Err("quit") } else { Ok(()) });
            assert_eq!(p.screen.get(pos), 'M');
            assert_eq!(
                p.screen.get(Coord::new(11, 41)),
                if abort { '~' } else { '.' }
            );
            assert_eq!(streams.game.state(), 153862390);
        }
    }
}
