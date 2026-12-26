//! A native command runs until its next explicit input request.
//! No OS thread or event loop is needed for a paused game.

use std::cell::{Cell, RefCell};
use std::future::Future;
use std::pin::Pin;
use std::rc::Rc;
use std::task::Poll;

use crate::command_text::{HELP, MONSTER_NAMES};
use crate::input::{InputPort, Request, poll_command, unctrl};
use crate::messages::{self, QuitHost, Record, Tag, Value};
use crate::world::{Stop, World};

#[derive(Clone)]
pub struct Session {
    pub world: Rc<RefCell<World>>,
    pub input: InputPort,
    pub(crate) send_start: Rc<Cell<i32>>,
}

impl Session {
    pub fn with<T>(&self, op: impl FnOnce(&mut World) -> T) -> T {
        op(&mut self.world.borrow_mut())
    }

    pub fn message(&self, text: &str, rec: Record) -> Result<(), Stop> {
        self.with(|w| w.context().message(text, rec)).map(|_| ())
    }

    pub fn clear(&self) -> Result<(), Stop> {
        self.with(|w| messages::show(&mut w.context(), "", Tag::Raw))
            .map(|_| ())
    }

    fn prompt(&self, kind: &'static str) -> Request {
        let text = if kind == "command" {
            String::new()
        } else {
            self.with(|w| w.sight.screen.row(0).trim_end().to_owned())
        };
        Request::new(kind, text)
    }

    pub async fn read(&self, kind: &'static str) -> Result<char, Stop> {
        self.request(self.prompt(kind)).await
    }

    pub async fn request(&self, mut request: Request) -> Result<char, Stop> {
        if request.kind != "command" {
            request.prompt = self.with(|w| w.sight.screen.row(0).trim_end().to_owned());
        }
        let key = self.input.read(request).await;
        if key != '\u{3}' {
            return Ok(key);
        }
        // Each nested Ctrl-C starts another quit prompt. Returning from it
        // supplies ESC to the outer readchar, which then takes its "no" path.
        let mut depth = 1;
        loop {
            self.prompt_quit()?;
            let answer = self.input.read(self.prompt("yesno")).await;
            if answer == '\u{3}' {
                depth += 1;
                continue;
            }
            if answer == 'y' {
                return Err(Stop::Quit);
            }
            for _ in 0..depth {
                self.with(|w| w.context().quit_declined())?;
            }
            return Ok('\u{1b}');
        }
    }

    fn prompt_quit(&self) -> Result<(), Stop> {
        self.with(|w| {
            if !w.runtime.explicit_quit {
                w.runtime.io.position = 0;
            }
        });
        self.message("really quit?", Record::new("quit.really"))
    }

    pub async fn wait_for(&self, expected: char, request: Request) -> Result<(), Stop> {
        loop {
            let key = self.request(request.clone()).await?;
            if key == expected || (expected == '\n' && key == '\r') {
                return Ok(());
            }
        }
    }

    async fn help(&self) -> Result<(), Stop> {
        self.message(
            "character you want help for (* for all): ",
            Record::new("help.prompt"),
        )?;
        let key = self.read("char").await?;
        self.with(|w| w.runtime.io.position = 0);
        if key != '*' {
            let shown = crate::input::command_unctrl(key, 4)?;
            if let Some(&(_, desc, _)) = HELP.iter().find(|(k, _, _)| *k == key) {
                self.with(|w| w.runtime.io.lower = true);
                self.message(
                    &format!("{shown}{desc}"),
                    Record::new("help").arg("key", shown).arg("d", desc),
                )?;
                self.with(|w| w.runtime.io.lower = false);
                return Ok(());
            }
            return self.message(
                &format!("unknown character '{shown}'"),
                Record::new("help.unknown").arg("ch", shown),
            );
        }
        let list: Vec<_> = HELP.iter().filter(|entry| entry.2).collect();
        let half = list.len().div_ceil(2).min(23);
        let mut rows = vec![String::new(); 24];
        let mut records = vec![[Value::None, Value::None]; 24];
        for (i, &&(key, desc, _)) in list.iter().take(half * 2).enumerate() {
            let r = i % half;
            let second = usize::from(i >= half);
            let shown = if key == '\0' {
                String::new()
            } else {
                unctrl(key)
            };
            let col = second * 40;
            rows[r].truncate(col);
            while rows[r].len() < col {
                rows[r].push(' ');
            }
            for c in shown.chars().chain(desc.chars()) {
                if c == '\t' {
                    let spaces = 8 - rows[r].len() % 8;
                    rows[r].extend(std::iter::repeat_n(' ', spaces));
                } else {
                    rows[r].push(c);
                }
            }
            rows[r].truncate(80);
            records[r][second] = Record::new("help").arg("key", shown).arg("d", desc).into();
        }
        let mut request = self.prompt("more");
        rows[23] = "--Press space to continue--".into();
        request.lines = rows;
        request.line_records = records
            .into_iter()
            .map(|cols| {
                Some(if cols == [Value::None, Value::None] {
                    Record::new("blank")
                } else {
                    Record::new("help.row").arg("cols", Value::Tuple(Vec::from(cols)))
                })
            })
            .collect();
        request.line_records[23] = Some(Record::new("press_space"));
        self.wait_for(' ', request).await?;
        self.clear()
    }

    async fn identify(&self) -> Result<(), Stop> {
        self.message("what do you want identified? ", Record::new("what.prompt"))?;
        let key = self.read("char").await?;
        self.with(|w| w.runtime.io.position = 0);
        if key == '\u{1b}' {
            return self.clear();
        }
        let (class, desc) = if key.is_ascii_uppercase() {
            ("monster", MONSTER_NAMES[key as usize - 'A' as usize])
        } else {
            (
                "ident",
                match key {
                    '-' | '|' => "wall of a room",
                    '*' => "gold",
                    '%' => "a staircase",
                    '+' => "door",
                    '.' => "room floor",
                    '@' => "you",
                    '#' => "passage",
                    '^' => "trap",
                    '!' => "potion",
                    '?' => "scroll",
                    ':' => "food",
                    ')' => "weapon",
                    ' ' => "solid rock",
                    ']' => "armor",
                    ',' => "the Amulet of Yendor",
                    '=' => "ring",
                    '/' => "wand or staff",
                    _ => "unknown character",
                },
            )
        };
        let shown = crate::input::command_unctrl(key, 4)?;
        self.message(
            &format!("'{shown}': {desc}"),
            Record::new("what")
                .arg("ch", shown)
                .arg("desc", Record::new("w").arg("c", class).arg("s", desc)),
        )
    }

    async fn execute(&self, key: char) -> Result<Option<char>, Stop> {
        if " \x12\x10Q?/@!\x1bvS^<>".contains(key) {
            self.after(false);
        }
        match key {
            ' ' | '\u{12}' => {}
            '\u{1b}' => self.with(|w| {
                w.sight.door_stop = false;
                w.runtime.chase.count = 0;
                w.runtime.again = false;
            }),
            'v' => self.message(
                "version 5.4.4. (mctesq was here)",
                Record::new("version").arg("release", "5.4.4"),
            )?,
            '\u{10}' => {
                self.with(|w| messages::repeat(&mut w.context()))?;
            }
            'Q' => {
                self.with(|w| w.runtime.explicit_quit = true);
                self.prompt_quit()?;
                if self.read("yesno").await? == 'y' {
                    return Err(Stop::Quit);
                }
                self.with(|w| w.context().quit_declined())?;
                self.with(|w| w.runtime.explicit_quit = false);
            }
            '?' => self.help().await?,
            '/' => self.identify().await?,
            '!' => {
                let mut req = self.prompt("more");
                req.lines.push("[Press return to continue]".into());
                req.line_records.push(Some(Record::new("press_return")));
                self.wait_for('\n', req).await?;
            }
            'a' => {
                let last = self.with(|w| w.runtime.last_command);
                if last == '\0' {
                    self.after(false);
                    self.message("you haven't typed a command yet", Record::new("again.none"))?;
                } else {
                    self.with(|w| {
                        w.runtime.again = true;
                        w.sight.after = true;
                    });
                    return Ok(Some(last));
                }
            }
            '@' => {
                self.with(|w| {
                    w.runtime.stat_msg = true;
                    let s = w.runtime.status_input(&w.level);
                    let text = w
                        .runtime
                        .status
                        .update(s, true, &mut w.sight.screen)
                        .unwrap();
                    let rec = Record::new("status")
                        .arg("level", s.depth)
                        .arg("gold", s.gold)
                        .arg("hp", s.hp)
                        .arg("max_hp", s.max_hp)
                        .arg("str", s.strength)
                        .arg("max_str", s.max_strength)
                        .arg("arm", 10 - s.armor_class)
                        .arg("exp_level", s.experience_level)
                        .arg("exp", s.experience)
                        .arg("hunger", s.hunger as i32)
                        .arg("hpwidth", w.runtime.status.hp_width as i32);
                    let result = w.context().message(&text, rec);
                    if result.is_ok() {
                        w.runtime.stat_msg = false;
                    }
                    result
                })?;
            }
            '.' => {}
            ',' => self.manual_pickup()?,
            ch if "hjklyubn".contains(ch) => {
                let d = crate::interactive::direction(ch).unwrap();
                self.with(|w| w.command_move(d.y, d.x))?;
            }
            ch if "HJKLYUBN".contains(ch) => {
                self.with(|w| w.context().do_run(ch.to_ascii_lowercase() as u8))
            }
            ch if "\x02\x08\x0a\x0b\x0c\x0e\x15\x19".contains(ch) => {
                return Ok(Some(self.with(|w| {
                    if w.level.player_flags & 4 == 0 {
                        w.sight.door_stop = true;
                        w.sight.first_move = true;
                    }
                    if w.runtime.chase.count == 0 || w.runtime.new_count {
                        w.runtime.direction = (ch as u8 + 64) as char;
                    }
                    w.runtime.direction
                })));
            }
            'F' | 'f' => return self.fight_direction(key).await,
            't' | 'z' => {
                if self.get_dir().await? {
                    self.item_command(key).await?;
                } else {
                    self.after(false);
                }
            }
            'm' => {
                self.with(|w| w.runtime.move_on = true);
                if self.get_dir().await? {
                    return Ok(Some(self.with(|w| {
                        w.runtime.count_key = w.runtime.dir_key;
                        w.runtime.dir_key
                    })));
                }
                self.after(false);
            }
            ch if "iqIdrewWTPRcD)]=".contains(ch) => self.item_command(ch).await?,
            'o' => {
                self.options_menu().await?;
                self.after(false);
            }
            '<' | '>' => self.with(|w| w.stairs(key == '>'))?,
            '^' => self.trap_id().await?,
            's' => self.with(World::search)?,
            'S' => self.save_game().await?,
            bad => {
                self.after(false);
                self.with(|w| {
                    w.runtime.io.save = false;
                    w.runtime.chase.count = 0;
                });
                let ch = crate::input::command_unctrl(bad, 4)?;
                self.message(
                    &format!("illegal command '{ch}'"),
                    Record::new("illegal").arg("ch", ch),
                )?;
                self.with(|w| w.runtime.io.save = true);
            }
        }
        Ok(None)
    }

    async fn run(self) -> Result<(), Stop> {
        loop {
            self.with(|w| {
                w.runtime.cmd_remaining = if w.level.player_flags & 0o100 != 0 {
                    2
                } else {
                    1
                };
                w.tick(crate::daemons::BEFORE)
            })?;
            while self.with(|w| w.runtime.cmd_remaining != 0) {
                let automatic = self.with(|w| {
                    w.runtime.cmd_remaining -= 1;
                    w.prepare_input()?;
                    let r = &w.runtime;
                    Ok(if r.player.no_command != 0 {
                        Some('.')
                    } else if w.sight.running || r.chase.to_death {
                        Some(w.sight.run_key as char)
                    } else if r.chase.count != 0 {
                        Some(r.count_key)
                    } else {
                        None
                    })
                })?;
                let mut key = if let Some(k) = automatic {
                    k
                } else {
                    let k = self.read("command").await?;
                    self.with(|w| {
                        w.runtime.command_start = w.runtime.key_position;
                        w.runtime.move_on = false;
                    });
                    if self.with(|w| w.runtime.io.position != 0) {
                        self.clear()?;
                    }
                    k
                };
                if self.with(|w| w.runtime.player.no_command != 0) {
                    self.with(World::skip_command)?;
                } else {
                    self.with(|w| w.runtime.new_count = false);
                    if key.is_ascii_digit() {
                        self.with(|w| {
                            w.runtime.chase.count = 0;
                            w.runtime.new_count = true;
                        });
                        while key.is_ascii_digit() {
                            self.with(|w| {
                                w.runtime.chase.count = (w.runtime.chase.count * 10
                                    + key.to_digit(10).unwrap() as i32)
                                    .min(255)
                            });
                            key = self.read("count").await?;
                        }
                        self.with(|w| {
                            w.runtime.count_key = key;
                            if !".abhjklmnqrstuyzBCHIJKLNUY\x02\x08\x0a\x0b\x0c\x0e\x15\x19"
                                .contains(key)
                            {
                                w.runtime.chase.count = 0;
                            }
                        });
                    }
                    self.with(|w| {
                        let r = &mut w.runtime;
                        if r.chase.count != 0 && !w.sight.running {
                            r.chase.count -= 1;
                        }
                        if !matches!(key, 'a' | '\u{1b}')
                            && !w.sight.running
                            && r.chase.count == 0
                            && !r.chase.to_death
                        {
                            r.previous_command = r.last_command;
                            r.previous_direction = r.last_direction;
                            r.inventory.previous_pick = r.inventory.last_pick;
                            r.last_command = key;
                            r.last_direction = '\0';
                            r.inventory.last_pick = None;
                        }
                    });
                    let mut next = Some(key);
                    while let Some(ch) = next {
                        next = self.execute(ch).await?;
                    }
                    self.with(|w| {
                        if !w.sight.running {
                            w.sight.door_stop = false;
                        }
                    });
                }
                self.with(|w| {
                    let take = w.runtime.motion.take;
                    if take != 0 {
                        w.pickup(take)?;
                    }
                    if !w.sight.running {
                        w.sight.door_stop = false;
                    }
                    if !w.sight.after {
                        w.runtime.cmd_remaining += 1;
                    }
                    Ok(())
                })?;
            }
            self.with(|w| {
                w.tick(crate::daemons::AFTER)?;
                w.after_rings()?;
                w.runtime.turn += 1;
                w.level.log_turn = w.runtime.turn;
                if w.runtime.turn - self.send_start.get() > 200_000 {
                    w.level.logs.push(crate::level::LevelLog {
                        turn: w.runtime.turn,
                        depth: w.level.depth,
                        kind: "runaway",
                        pos: Some(w.level.hero),
                        detail: "too many turns in one send()".into(),
                    });
                    return Err(Stop::Runaway);
                }
                Ok(())
            })?;
        }
    }
}

pub struct Driver {
    pub session: Session,
    command: Pin<Box<dyn Future<Output = Result<(), Stop>>>>,
    pub ended: Option<Stop>,
    closed_request: Option<Request>,
    previous_messages: (Vec<String>, Vec<crate::messages::MessageRecord>),
    pub chunks: Vec<String>,
}

impl Driver {
    pub fn new(mut world: World) -> Result<Self, Stop> {
        world.play();
        let send_start = Rc::new(Cell::new(world.runtime.turn));
        let session = Session {
            world: Rc::new(RefCell::new(world)),
            input: InputPort::default(),
            send_start,
        };
        let command = Box::pin(session.clone().run());
        let mut driver = Self {
            session,
            command,
            ended: None,
            closed_request: None,
            previous_messages: Default::default(),
            chunks: Vec::new(),
        };
        driver.advance()?;
        Ok(driver)
    }

    fn advance(&mut self) -> Result<(), Stop> {
        if let Poll::Ready(done) = poll_command(self.command.as_mut()) {
            let end = done.expect_err("the command loop only exits on termination");
            if matches!(end, Stop::RuleError(_) | Stop::RecursionError(_)) {
                return Err(end);
            }
            self.session.with(|w| w.context().finish_ending(&end));
            self.ended = Some(end.clone());
            if matches!(end, Stop::Unsupported(_)) {
                return Err(end);
            }
        }
        Ok(())
    }

    pub fn send(&mut self, keys: &str) -> Result<(), Stop> {
        let previous = &mut self.previous_messages;
        let leftover = self.session.with(|w| {
            self.session.send_start.set(w.runtime.turn);
            let io = &mut w.runtime.io;
            std::mem::swap(&mut previous.0, &mut io.text);
            std::mem::swap(&mut previous.1, &mut io.records);
            let mut pending = std::mem::take(&mut io.pending_keys);
            io.begin_chunk("");
            pending.extend(keys.chars());
            io.pending_keys = pending;
            !io.pending_keys.is_empty()
        });
        if self.ended.is_some() {
            return Ok(());
        }
        let chunk_index = self.chunks.len();
        let len = keys.chars().count();
        self.chunks.push(keys.to_owned());
        if self.closed_request.is_some() {
            // A Python generator that propagated a rule exception raises StopIteration
            // when the next key is sent. An empty send only clears the public messages.
            if leftover {
                self.ended = Some(Stop::GeneratorEnded);
            }
            self.session.with(|w| w.runtime.io.pending_keys.clear());
            return Ok(());
        }
        while self.ended.is_none() {
            let key = self.session.with(|w| {
                let r = &mut w.runtime;
                if r.io.pending_keys.is_empty() {
                    return None;
                }
                // Restored interrupted commands may retain input from the previous chunk.
                // Python only copies a partial save chunk for positive positions.
                r.key_position = (chunk_index, len.saturating_sub(r.io.pending_keys.len()));
                r.io.pending_keys.pop_front()
            });
            let Some(key) = key else {
                break;
            };
            let request = self.session.input.provide(key);
            if let Err(error) = self.advance() {
                if matches!(error, Stop::RuleError(_) | Stop::RecursionError(_)) {
                    self.closed_request = Some(request);
                    let previous = &mut self.previous_messages;
                    self.session.with(|w| {
                        std::mem::swap(&mut previous.0, &mut w.runtime.io.text);
                        std::mem::swap(&mut previous.1, &mut w.runtime.io.records);
                    });
                }
                return Err(error);
            }
        }
        self.session.with(|w| w.runtime.io.pending_keys.clear());
        Ok(())
    }

    pub fn waiting(&self) -> Request {
        if let Some(end) = &self.ended {
            return Request::new(
                "game_over",
                match end {
                    Stop::Quit => "quit",
                    Stop::Killed(_) => "killed",
                    Stop::Saved => "saved",
                    Stop::Won => "won",
                    Stop::Runaway | Stop::GeneratorEnded | Stop::Unsupported(_) => "anomaly",
                    Stop::RuleError(_) | Stop::RecursionError(_) => {
                        unreachable!("rule errors leave the last prompt visible")
                    }
                }
                .into(),
            );
        }
        self.closed_request
            .clone()
            .or_else(|| self.session.input.waiting())
            .expect("a live game waits for an input request")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn interrupts_only_after_more_than_200000_turns_in_one_chunk() {
        let mut d = Driver::new(World::new(1, Default::default()).unwrap()).unwrap();
        d.session.send_start.set(-199_999);
        d.session.input.provide('.');
        d.advance().unwrap();
        assert!(d.ended.is_none());
        d.session.input.provide('.');
        d.advance().unwrap();
        assert_eq!(d.ended, Some(Stop::Runaway));
        d.session.with(|w| {
            let event = w.level.logs.last().unwrap();
            assert_eq!(
                (event.kind, event.pos, event.turn),
                ("runaway", Some(w.level.hero), 2)
            );
        });
    }
}
