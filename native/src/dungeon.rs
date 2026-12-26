//! Room layout, maze carving, corridor connections and passage numbering.

use crate::rng::Rng;

pub const WIDTH: usize = 80;
pub const HEIGHT: usize = 24;
pub const CELLS: usize = WIDTH * HEIGHT;
pub const ROOM_COUNT: usize = 9;
pub const PASSAGE_COUNT: usize = 13;

pub const DARK: u8 = 1;
pub const GONE: u8 = 2;
pub const MAZE: u8 = 4;
pub const PASS: u8 = 0x80;
pub const REAL: u8 = 0x10;
pub const PASSAGE_NUMBER: u8 = 0x0f;

#[derive(Debug, Default, Copy, Clone, PartialEq, Eq)]
pub struct Coord {
    pub y: i32,
    pub x: i32,
}

impl Coord {
    pub fn new(y: i32, x: i32) -> Self {
        Self { y, x }
    }

    fn offset(self, y: i32, x: i32) -> Self {
        Self::new(self.y + y, self.x + x)
    }

    fn index(self) -> usize {
        assert!((0..HEIGHT as i32).contains(&self.y) && (0..WIDTH as i32).contains(&self.x));
        self.y as usize * WIDTH + self.x as usize
    }
}

#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct Room {
    pub pos: Coord,
    pub size: Coord,
    pub gold: Coord,
    pub gold_value: i32,
    pub flags: u8,
    pub exits: Vec<Coord>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RoomId {
    Room(usize),
    Passage(usize),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Diagnostic {
    ExitOverflow { room: RoomId, pos: Coord },
    Connectivity { pos: Coord },
}

#[derive(Debug, Clone)]
pub struct Dungeon {
    pub chars: [u8; CELLS],
    pub flags: [u8; CELLS],
    pub rooms: [Room; ROOM_COUNT],
    pub passages: [Room; PASSAGE_COUNT],
    pub passage_number: u8,
    pub new_passage_number: bool,
    pub diagnostics: Vec<Diagnostic>,
}

impl Dungeon {
    pub fn new(fix_passage12: bool) -> Self {
        let mut passages = std::array::from_fn(|_| Room {
            flags: GONE | DARK,
            ..Room::default()
        });
        if !fix_passage12 {
            passages[PASSAGE_COUNT - 1].flags = 0;
        }
        Self {
            chars: [b' '; CELLS],
            flags: [REAL; CELLS],
            rooms: std::array::from_fn(|_| Room::default()),
            passages,
            passage_number: 0,
            new_passage_number: false,
            diagnostics: Vec::new(),
        }
    }

    pub fn clear_grid(&mut self) {
        self.chars.fill(b' ');
        self.flags.fill(REAL);
    }

    pub fn random_room(&self, rng: &mut Rng) -> usize {
        loop {
            let i = rng.rnd(ROOM_COUNT as i32) as usize;
            if self.rooms[i].flags & GONE == 0 {
                return i;
            }
        }
    }

    pub fn begin_rooms(&mut self, rng: &mut Rng) {
        for room in &mut self.rooms {
            room.gold_value = 0;
            room.exits.clear();
            room.flags = 0;
        }
        for _ in 0..rng.rnd(4) {
            let index = self.random_room(rng);
            self.rooms[index].flags |= GONE;
        }
    }

    /// Populate gold and monsters between consecutive calls, as in do_rooms.
    pub fn carve_room(&mut self, index: usize, depth: i32, rng: &mut Rng) {
        let room = &mut self.rooms[index];
        let width = WIDTH as i32 / 3;
        let height = HEIGHT as i32 / 3;
        let top = Coord::new(index as i32 / 3 * height, index as i32 % 3 * width + 1);
        if room.flags & GONE != 0 {
            loop {
                room.pos.x = top.x + rng.rnd(width - 2) + 1;
                room.pos.y = top.y + rng.rnd(height - 2) + 1;
                room.size = Coord::new(-(HEIGHT as i32), -(WIDTH as i32));
                if room.pos.y > 0 && room.pos.y < HEIGHT as i32 - 1 {
                    return;
                }
            }
        }
        if rng.rnd(10) < depth - 1 {
            room.flags |= DARK;
            if rng.rnd(15) == 0 {
                room.flags = MAZE;
            }
        }
        if room.flags & MAZE != 0 {
            room.size = Coord::new(height - 1, width - 1);
            room.pos = top;
            if room.pos.x == 1 {
                room.pos.x = 0;
            }
            if room.pos.y == 0 {
                room.pos.y = 1;
                room.size.y -= 1;
            }
        } else {
            loop {
                room.size.x = rng.rnd(width - 4) + 4;
                room.size.y = rng.rnd(height - 4) + 4;
                room.pos.x = top.x + rng.rnd(width - room.size.x);
                room.pos.y = top.y + rng.rnd(height - room.size.y);
                if room.pos.y != 0 {
                    break;
                }
            }
        }
        self.draw_room(index, depth, rng);
    }

    pub fn draw_room(&mut self, index: usize, depth: i32, rng: &mut Rng) {
        let room = &self.rooms[index];
        let (pos, size) = (room.pos, room.size);
        if room.flags & MAZE != 0 {
            let y = (rng.rnd(size.y) / 2) * 2;
            let x = (rng.rnd(size.x) / 2) * 2;
            self.put_passage(pos.offset(y, x), depth, rng);
            self.dig(pos, size, Coord::new(y, x), depth, rng);
        } else {
            for y in 0..size.y {
                for x in 0..size.x {
                    self.chars[pos.offset(y, x).index()] = if y == 0 || y == size.y - 1 {
                        b'-'
                    } else if x == 0 || x == size.x - 1 {
                        b'|'
                    } else {
                        b'.'
                    };
                }
            }
        }
    }

    fn dig(&mut self, origin: Coord, size: Coord, here: Coord, depth: i32, rng: &mut Rng) {
        loop {
            let mut chosen = None;
            let mut count = 0;
            // Right, left, down, up. The original inclusive upper bounds are intentional.
            for (dy, dx) in [(0, 2), (0, -2), (2, 0), (-2, 0)] {
                let next = here.offset(dy, dx);
                if !(0..=size.y).contains(&next.y) || !(0..=size.x).contains(&next.x) {
                    continue;
                }
                if self.flags[origin.offset(next.y, next.x).index()] & PASS != 0 {
                    continue;
                }
                count += 1;
                if rng.rnd(count) == 0 {
                    chosen = Some(next);
                }
            }
            let Some(next) = chosen else { return };
            self.put_passage(
                origin.offset((here.y + next.y) / 2, (here.x + next.x) / 2),
                depth,
                rng,
            );
            self.put_passage(origin.offset(next.y, next.x), depth, rng);
            self.dig(origin, size, next, depth, rng);
        }
    }

    fn put_passage(&mut self, pos: Coord, depth: i32, rng: &mut Rng) {
        let cell = pos.index();
        self.flags[cell] |= PASS;
        if rng.rnd(10) + 1 < depth && rng.rnd(40) == 0 {
            self.flags[cell] &= !REAL;
        } else {
            self.chars[cell] = b'#';
        }
    }

    fn add_exit(&mut self, id: RoomId, pos: Coord) {
        let room = match id {
            RoomId::Room(i) => &mut self.rooms[i],
            RoomId::Passage(i) => &mut self.passages[i],
        };
        if room.exits.len() >= 12 {
            self.diagnostics
                .push(Diagnostic::ExitOverflow { room: id, pos });
        }
        room.exits.push(pos);
    }

    fn door(&mut self, index: usize, pos: Coord, depth: i32, rng: &mut Rng) {
        self.add_exit(RoomId::Room(index), pos);
        let room = &self.rooms[index];
        if room.flags & MAZE != 0 {
            return;
        }
        let cell = pos.index();
        if rng.rnd(10) + 1 < depth && rng.rnd(5) == 0 {
            self.chars[cell] = if pos.y == room.pos.y || pos.y == room.pos.y + room.size.y - 1 {
                b'-'
            } else {
                b'|'
            };
            self.flags[cell] &= !REAL;
        } else {
            self.chars[cell] = b'+';
        }
    }

    fn endpoint(&self, index: usize, vertical: bool, start: bool, rng: &mut Rng) -> Coord {
        let room = &self.rooms[index];
        if room.flags & GONE != 0 {
            return room.pos;
        }
        let maze = room.flags & MAZE != 0;
        let mut spot = room.pos;
        if vertical && start {
            spot.y += room.size.y - 1;
        } else if !vertical && start {
            spot.x += room.size.x - 1;
        }
        // Q-10(3) widens only the southern edge of a starting maze when its
        // ordinary sampling interval has no passage. The probe consumes no RNG.
        let wide = vertical
            && start
            && maze
            && !(1..room.size.x - 1).any(|dx| self.flags[spot.offset(0, dx).index()] & PASS != 0);
        loop {
            if vertical {
                spot.x = room.pos.x
                    + if wide {
                        rng.rnd(room.size.x)
                    } else {
                        rng.rnd(room.size.x - 2) + 1
                    };
            } else {
                spot.y = room.pos.y + rng.rnd(room.size.y - 2) + 1;
            }
            if !maze || self.flags[spot.index()] & PASS != 0 {
                return spot;
            }
        }
    }

    pub fn connect(&mut self, first: usize, second: usize, depth: i32, rng: &mut Rng) {
        let (from, to) = (first.min(second), first.max(second));
        let vertical = to != from + 1;
        let start = self.endpoint(from, vertical, true, rng);
        let end = self.endpoint(to, vertical, false, rng);
        let (forward, across, mut distance, mut bend) = if vertical {
            (
                (1, 0),
                (0, if start.x < end.x { 1 } else { -1 }),
                (start.y - end.y).abs() - 1,
                (start.x - end.x).abs(),
            )
        } else {
            (
                (0, 1),
                (if start.y < end.y { 1 } else { -1 }, 0),
                (start.x - end.x).abs() - 1,
                (start.y - end.y).abs(),
            )
        };
        let turn = rng.rnd(distance - 1) + 1;
        for (index, pos) in [(from, start), (to, end)] {
            if self.rooms[index].flags & GONE != 0 {
                self.put_passage(pos, depth, rng);
            } else {
                self.door(index, pos, depth, rng);
            }
        }
        let mut pos = start;
        while distance > 0 {
            pos = pos.offset(forward.0, forward.1);
            if distance == turn {
                while bend > 0 {
                    self.put_passage(pos, depth, rng);
                    pos = pos.offset(across.0, across.1);
                    bend -= 1;
                }
            }
            self.put_passage(pos, depth, rng);
            distance -= 1;
        }
        pos = pos.offset(forward.0, forward.1);
        if pos != end {
            self.diagnostics.push(Diagnostic::Connectivity { pos });
        }
    }

    pub fn do_passages(&mut self, depth: i32, rng: &mut Rng) {
        let mut edges = [[false; ROOM_COUNT]; ROOM_COUNT];
        let mut visited = [false; ROOM_COUNT];
        let mut root = rng.rnd(ROOM_COUNT as i32) as usize;
        visited[root] = true;
        let mut count = 1;
        while count < ROOM_COUNT {
            if let Some(other) = choose_neighbour(root, &visited, rng) {
                visited[other] = true;
                self.connect(root, other, depth, rng);
                edges[root][other] = true;
                edges[other][root] = true;
                count += 1;
            } else {
                loop {
                    root = rng.rnd(ROOM_COUNT as i32) as usize;
                    if visited[root] {
                        break;
                    }
                }
            }
        }
        for _ in 0..rng.rnd(5) {
            let root = rng.rnd(ROOM_COUNT as i32) as usize;
            if let Some(other) = choose_neighbour(root, &edges[root], rng) {
                self.connect(root, other, depth, rng);
                edges[root][other] = true;
                edges[other][root] = true;
            }
        }
        self.number_passages();
    }

    pub fn number_passages(&mut self) {
        self.passage_number = 0;
        self.new_passage_number = false;
        for passage in &mut self.passages {
            passage.exits.clear();
        }
        for r in 0..ROOM_COUNT {
            for e in 0..self.rooms[r].exits.len() {
                self.new_passage_number = true;
                self.flood_passage(self.rooms[r].exits[e]);
            }
        }
    }

    fn flood_passage(&mut self, start: Coord) {
        let mut stack = vec![start];
        while let Some(pos) = stack.pop() {
            if !(0..WIDTH as i32).contains(&pos.x) || !(1..HEIGHT as i32).contains(&pos.y) {
                continue;
            }
            let cell = pos.index();
            let flags = self.flags[cell];
            if flags & PASSAGE_NUMBER != 0 {
                continue;
            }
            if self.new_passage_number {
                self.passage_number += 1;
                self.new_passage_number = false;
            }
            let ch = self.chars[cell];
            if ch == b'+' || (flags & REAL == 0 && matches!(ch, b'|' | b'-')) {
                self.add_exit(RoomId::Passage(self.passage_number as usize), pos);
            } else if flags & PASS == 0 {
                continue;
            }
            self.flags[cell] = flags | self.passage_number;
            stack.extend([
                pos.offset(0, -1),
                pos.offset(0, 1),
                pos.offset(-1, 0),
                pos.offset(1, 0),
            ]);
        }
    }
}

fn choose_neighbour(root: usize, excluded: &[bool; ROOM_COUNT], rng: &mut Rng) -> Option<usize> {
    let mut choice = None;
    let mut count = 0;
    for (other, &skip) in excluded.iter().enumerate() {
        let adjacent = (root / 3).abs_diff(other / 3) + (root % 3).abs_diff(other % 3) == 1;
        if adjacent && !skip {
            count += 1;
            if rng.rnd(count) == 0 {
                choice = Some(other);
            }
        }
    }
    choice
}
