//! Self cognition from status, message records, counted input and prior observations.
use super::map::{Rect, in_level, slot_of};
use super::screenmap::{arg, arg_text, mon_name, msg_recs, sub};
use crate::ai::model::{Est, Me, World};
use crate::ai::nav::{Pos, chebyshev};
use crate::ai::senses::{Acc, PublicView};
use crate::messages::{Record, Value as Arg};
mod food;

#[derive(Clone, Default)]
pub struct SelfState {
    turn: i32,
    turn_hi: i32,
    confused: bool,
    blind: bool,
    halluc: bool,
    halluc_since: Option<i32>,
    trip_start_clock: Option<i32>,
    levit: bool,
    hasted: bool,
    can_confuse: bool,
    held: bool,
    last_hp: Option<i32>,
    stuck: i32,
    running: bool,
    amulet: bool,
    food_lo: i32,
    food_hi: i32,
    pos: Option<Pos>,
    rings: Vec<Option<i32>>,
    rooms: Vec<(Rect, i32)>,
    cmd: Option<char>,
    cmd_count: i32,
}

fn nobody(r: &Record, side: &str) -> bool {
    matches!(arg(r, side), None | Some(Arg::None))
}
fn glyph(v: &PublicView, p: Pos) -> char {
    v.screen[p.0 as usize][p.1 as usize]
}
fn plant_near(v: &PublicView, (y, x): Pos) -> bool {
    (y - 1..=y + 1)
        .any(|yy| (x - 1..=x + 1).any(|xx| in_level((yy, xx)) && glyph(v, (yy, xx)) == 'F'))
}
fn timed(id: &str) -> Option<(i32, i32)> {
    Some(match id {
        "scr.sleep" => (4, 8),
        "trap.sleep" => (5, 5),
        "fight.frozen" => (2, 30),
        "hunger.faint" | "hunger.faint.halu" => (4, 11),
        "haste.faint" => (0, 7),
        _ => return None,
    })
}
const RUN_CLEAR: [&str; 10] = [
    "hunger.hungry",
    "hunger.hungry.halu",
    "hunger.weak",
    "hunger.weak.halu",
    "hunger.faint",
    "hunger.faint.halu",
    "fight.frozen",
    "trap.sleep",
    "scr.sleep",
    "haste.faint",
];

impl SelfState {
    pub fn new() -> Self {
        Self {
            food_lo: 1300,
            food_hi: 1300,
            cmd_count: 1,
            ..Self::default()
        }
    }
    pub fn new_level(&mut self) {
        self.held = false;
        self.stuck = 0;
    }
    pub fn note_keys(&mut self, keys: &str, waiting: &str) {
        if waiting == "command" {
            let end = keys
                .find(|c: char| !c.is_ascii_digit())
                .unwrap_or(keys.len());
            self.cmd = keys[end..].chars().next();
            self.cmd_count = if end == 0 {
                1
            } else {
                keys[..end].parse::<i32>().unwrap_or(i32::MAX).max(1)
            };
        }
    }
    pub fn set_rooms(&mut self, w: &World) {
        self.rooms = w
            .rooms
            .iter()
            .enumerate()
            .map(|(i, &r)| {
                (
                    r,
                    w.rooms_slot
                        .get(i)
                        .copied()
                        .unwrap_or_else(|| slot_of((r.0 + 1, r.1 + 1))),
                )
            })
            .collect();
    }
    pub fn room_of(&self, (y, x): Pos) -> Option<String> {
        self.rooms.iter().find_map(|&((yy, xx, h, width), s)| {
            ((yy..yy + h).contains(&y) && (xx..xx + width).contains(&x)).then(|| format!("r{s}"))
        })
    }
    pub fn note_world(&mut self, w: &World) {
        self.rings = w.me.rings.iter().map(|r| r.which).collect();
        self.set_rooms(w);
    }
    pub fn update(&mut self, v: &PublicView, acc: &Acc, w: &mut World) {
        let prev_clock = self.turn_hi;
        let recs = msg_recs(&acc.message_records);
        let s = &v.status;
        let seen = v
            .screen
            .iter()
            .enumerate()
            .take(23)
            .skip(1)
            .find_map(|(y, row)| {
                row.iter()
                    .position(|&c| c == '@')
                    .map(|x| (y as i32, x as i32))
            });
        let jumped = self.pos.zip(seen).is_some_and(|(a, b)| chebyshev(a, b) > 2);
        let pos = seen.or(self.pos).unwrap_or((1, 1));
        let steps = acc.turns;
        let disabled: Vec<_> = recs
            .iter()
            .filter_map(|r| {
                let (min, max) = timed(r.id)?;
                Some((min, max))
            })
            .collect();
        let (lo, hi) = if disabled.is_empty() {
            (steps, steps)
        } else {
            let lo = disabled.iter().map(|r| r.0).sum();
            (
                lo,
                (disabled.iter().map(|r| r.1).sum::<i32>() + self.cmd_count + 1).max(lo),
            )
        };
        self.turn += lo;
        self.turn_hi += hi;
        for r in &recs {
            match r.id {
                "pot.confuse" | "pot.confuse.halu" | "gaze" => self.confused = true,
                "unconfuse" | "unconfuse.halu" => self.confused = false,
                "pot.blind" | "pot.blind.halu" => self.blind = true,
                "sight" | "sight.halu" | "pot.heal" | "pot.xheal" | "pot.seeinvis" => {
                    self.blind = false;
                    if r.id == "pot.xheal" {
                        self.halluc = false;
                    }
                }
                "pot.lsd" | "pot.lsd.halu" => {
                    self.halluc = true;
                    self.halluc_since = Some(self.turn);
                    self.trip_start_clock = Some(prev_clock);
                }
                "comedown" | "pot.poison" => self.halluc = false,
                "pot.levit" | "pot.levit.halu" => self.levit = true,
                "land" | "land.halu" => self.levit = false,
                "pot.haste" => self.hasted = true,
                "nohaste" | "haste.faint" => self.hasted = false,
                "scr.confuse" => self.can_confuse = true,
                "fight.hands" => self.can_confuse = false,
                "move.held" => {
                    self.held = true;
                }
                "trap.bear" => self.stuck += 3,
                "move.stuck" => self.stuck = (self.stuck - 1).max(0),
                "pack.now" | "drop.done"
                    if sub(r, "item").and_then(|r| arg_text(r, "t")) == Some(",") =>
                {
                    self.amulet = r.id == "pack.now"
                }
                "hit" if nobody(r, "ee") && !self.halluc => {
                    if mon_name(sub(r, "er")) == Some("venus flytrap") {
                        self.held = true;
                    }
                }
                _ => {}
            }
            if r.id == "move.again" {
                self.running = true;
            } else if RUN_CLEAR.contains(&r.id) {
                self.running = false;
            }
        }
        if let Some(start) = self.halluc_since.filter(|_| self.halluc) {
            let until = start + 892;
            if self.turn > until {
                self.halluc = false;
            } else if let Some(prev) = self.trip_start_clock {
                w.extra
                    .set("halluc_wait_lo", (808 - (self.turn_hi - prev)).max(0));
            }
        }
        if jumped {
            self.held = false;
            self.stuck = 0;
        }
        if self.held && !self.halluc && !plant_near(v, pos) {
            self.held = false;
        }
        self.last_hp = Some(s.hp);
        self.food(v, &recs, lo, hi);
        self.pos = Some(pos);
        w.depth = s.level;
        w.turn = self.turn;
        w.amulet = self.amulet;
        w.me = Me {
            pos,
            hp: s.hp,
            max_hp: s.max_hp,
            strength: s.strength,
            max_str: s.max_str,
            lvl: s.exp_level,
            exp: s.exp,
            gold: s.gold,
            hunger: s.hunger.clone(),
            food: Est {
                lo: self.food_lo.into(),
                hi: self.food_hi.into(),
                mean: (self.food_lo + self.food_hi) as f64 / 2.,
            },
            confused: Some(self.confused),
            blind: Some(self.blind),
            halluc: Some(self.halluc),
            levit: Some(self.levit),
            hasted: Some(self.hasted),
            held: Some(self.held),
            stuck_trap: Some(self.stuck),
            mon_plus4: Some(!self.running),
            can_confuse: Some(self.can_confuse),
            room: self.room_of(pos),
            ..Default::default()
        };
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::{events, frame};
    use crate::ai::value::Value;

    /// The lowest and highest turn number possible after one command with these messages.
    fn advance(hasted: bool, ids: &[&'static str]) -> (i32, i32) {
        let mut s = SelfState::new();
        s.turn = 3729;
        s.turn_hi = 3729;
        s.hasted = hasted;
        s.note_keys("j", "command");
        let mut w = World {
            extra: Value::object(),
            ..Default::default()
        };
        s.update(&frame((8, 8)), &events(ids), &mut w);
        (w.turn, s.turn_hi)
    }

    #[test]
    fn time_lost_to_sleep_and_ice_is_bounded_from_both_sides() {
        assert_eq!(advance(false, &["trap.sleep"]), (3734, 3736));
        assert_eq!(advance(true, &["scr.sleep"]), (3733, 3739));
        assert_eq!(advance(true, &["fight.frozen"]), (3731, 3761));
        assert_eq!(advance(true, &[]), (3730, 3730));
    }
}
