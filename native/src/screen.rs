//! Curses-compatible character memory and the cached status line.
//! Each cell stores one Python character, including wide input characters.
//! Display-width limits belong to the line editor.

use crate::dungeon::{CELLS, Coord, HEIGHT, WIDTH};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Screen {
    pub chars: [char; CELLS],
    pub standout: [bool; CELLS],
}

/// The screen as text, with the highlighted cells.
pub struct PublicScreen {
    pub rows: Vec<String>,
    pub standout: Vec<(usize, usize)>,
}

impl Default for Screen {
    fn default() -> Self {
        Self {
            chars: [' '; CELLS],
            standout: [false; CELLS],
        }
    }
}

fn index(pos: Coord) -> Option<usize> {
    if (0..WIDTH as i32).contains(&pos.x) && (0..HEIGHT as i32).contains(&pos.y) {
        Some(pos.y as usize * WIDTH + pos.x as usize)
    } else {
        None
    }
}

impl Screen {
    pub fn snapshot(&self) -> PublicScreen {
        PublicScreen {
            rows: (0..HEIGHT).map(|y| self.row(y)).collect(),
            standout: self
                .standout
                .iter()
                .enumerate()
                .filter_map(|(i, &on)| on.then_some((i / WIDTH, i % WIDTH)))
                .collect(),
        }
    }

    pub fn clear(&mut self) {
        self.chars.fill(' ');
        self.standout.fill(false);
    }

    pub fn put(&mut self, pos: Coord, ch: char, standout: bool) {
        if let Some(i) = index(pos) {
            self.chars[i] = ch;
            self.standout[i] = standout;
        }
    }

    pub fn get(&self, pos: Coord) -> char {
        index(pos).map_or(' ', |i| self.chars[i])
    }

    pub fn row(&self, row: usize) -> String {
        self.chars[row * WIDTH..(row + 1) * WIDTH].iter().collect()
    }

    pub fn clear_to_end(&mut self, pos: Coord) {
        let start = Coord::new(pos.y, pos.x.max(0));
        if let Some(i) = index(start) {
            let end = (start.y as usize + 1) * WIDTH;
            self.chars[i..end].fill(' ');
            self.standout[i..end].fill(false);
        }
    }

    pub fn write(&mut self, pos: Coord, text: &str) {
        if let Some(start) = index(pos) {
            for (offset, ch) in text.chars().take(WIDTH - pos.x as usize).enumerate() {
                self.chars[start + offset] = ch;
                self.standout[start + offset] = false;
            }
        }
    }

    pub fn write_wrapped(&mut self, mut pos: Coord, text: &str) -> Coord {
        if index(pos).is_none() {
            return pos;
        }
        for ch in text.chars() {
            if ch == '\t' {
                let next = pos.x + 8 - pos.x % 8;
                if next < WIDTH as i32 {
                    while pos.x < next {
                        self.put(pos, ' ', false);
                        pos.x += 1;
                    }
                    continue;
                }
                self.clear_to_end(pos);
            } else {
                self.put(pos, ch, false);
                if pos.x + 1 < WIDTH as i32 {
                    pos.x += 1;
                    continue;
                }
            }
            if pos.y + 1 >= HEIGHT as i32 {
                break;
            }
            pos = Coord::new(pos.y + 1, 0);
        }
        pos
    }
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub struct Status {
    pub depth: i32,
    pub gold: i32,
    pub hp: i32,
    pub max_hp: i32,
    pub strength: i32,
    pub max_strength: i32,
    pub armor_class: i32,
    pub experience_level: i32,
    pub experience: i32,
    pub hunger: usize,
}

pub const HUNGER: [&str; 4] = ["", "Hungry", "Weak", "Faint"];

impl Status {
    pub fn text(&self, width: usize) -> String {
        format!(
            "Level: {}  Gold: {:<5}  Hp: {:>width$}({:>width$})  Str: {:>2}({})  Arm: {:<2}  Exp: {}/{}  {}",
            self.depth,
            self.gold,
            self.hp,
            self.max_hp,
            self.strength,
            self.max_strength,
            10 - self.armor_class,
            self.experience_level,
            self.experience,
            HUNGER[self.hunger]
        )
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StatusCache {
    pub hp_width: usize,
    pub hunger: usize,
    pub depth: i32,
    pub gold: i32,
    pub hp: i32,
    pub armor_class: i32,
    pub strength: i32,
    pub experience: i32,
    pub shown: Option<Status>,
}

impl Default for StatusCache {
    fn default() -> Self {
        Self {
            hp_width: 0,
            hunger: 0,
            depth: 0,
            gold: -1,
            hp: 0,
            armor_class: 0,
            strength: 0,
            experience: 0,
            shown: None,
        }
    }
}

impl StatusCache {
    /// In status-message mode, return the text for the message machinery.
    /// The cached keys still advance while the visible status line stays as drawn.
    pub fn update(&mut self, status: Status, message: bool, screen: &mut Screen) -> Option<String> {
        if !message
            && self.hp == status.hp
            && self.experience == status.experience
            && self.gold == status.gold
            && self.armor_class == status.armor_class
            && self.strength == status.strength
            && self.depth == status.depth
            && self.hunger == status.hunger
        {
            return None;
        }
        // status() compares the previous current HP with the new maximum here.
        if self.hp != status.max_hp {
            let magnitude = status.max_hp.unsigned_abs();
            self.hp_width = magnitude
                .checked_ilog10()
                .map_or(0, |digits| digits as usize + 1);
        }
        self.armor_class = status.armor_class;
        self.depth = status.depth;
        self.gold = status.gold;
        self.hp = status.hp;
        self.strength = status.strength;
        self.experience = status.experience;
        self.hunger = status.hunger;
        let text = status.text(self.hp_width);
        if message {
            Some(text)
        } else {
            self.shown = Some(status);
            let row = HEIGHT as i32 - 1;
            screen.write(Coord::new(row, 0), &text);
            screen.clear_to_end(Coord::new(row, text.len().min(WIDTH) as i32));
            None
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tabs_wrapping_and_right_corner_match_screen_memory() {
        let mut sc = Screen::default();
        sc.put(Coord::new(0, 78), 'X', true);
        assert_eq!(
            sc.write_wrapped(Coord::new(0, 71), "\t猫\tA"),
            Coord::new(1, 1)
        );
        assert_eq!(
            &sc.row(0).chars().skip(71).collect::<String>(),
            " 猫       "
        );
        assert!(!sc.standout[78]);
        assert_eq!(
            sc.write_wrapped(Coord::new(23, 78), "😀AX"),
            Coord::new(23, 79)
        );
        assert_eq!(sc.get(Coord::new(23, 78)), '😀');
        assert_eq!(sc.get(Coord::new(23, 79)), 'A');
    }

    #[test]
    fn status_cache_preserves_the_previous_visible_line_in_message_mode() {
        let mut sc = Screen::default();
        let mut cache = StatusCache::default();
        let mut status = Status {
            depth: 1,
            gold: 0,
            hp: 12,
            max_hp: 12,
            strength: 16,
            max_strength: 16,
            armor_class: 6,
            experience_level: 1,
            experience: 0,
            hunger: 0,
        };
        cache.update(status, false, &mut sc);
        assert_eq!(
            sc.row(23).trim_end(),
            "Level: 1  Gold: 0      Hp: 12(12)  Str: 16(16)  Arm: 4   Exp: 1/0"
        );
        let before = sc.row(23);
        status.hp = 7;
        assert!(
            cache
                .update(status, true, &mut sc)
                .unwrap()
                .contains("Hp:  7(12)")
        );
        assert_eq!(cache.shown.unwrap().hp, 12);
        cache.update(status, false, &mut sc);
        assert_eq!(sc.row(23), before);
    }
}
