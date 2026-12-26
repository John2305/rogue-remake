//! Direction prompts, option pages and the shared line editor.

use crate::commands::Session;
use crate::dungeon::Coord;
use crate::input::{EditResult, LineEditor, Request};
use crate::messages::{MessageRecord, Part, Record, Tag, Value};
use crate::world::{Options, Stop, World};
use pyo3::prelude::*;
use pyo3::types::PyString;

pub fn direction(c: char) -> Option<Coord> {
    Some(match c.to_ascii_lowercase() {
        'h' => Coord::new(0, -1),
        'j' => Coord::new(1, 0),
        'k' => Coord::new(-1, 0),
        'l' => Coord::new(0, 1),
        'y' => Coord::new(-1, -1),
        'u' => Coord::new(-1, 1),
        'b' => Coord::new(1, -1),
        'n' => Coord::new(1, 1),
        _ => return None,
    })
}

const OPTIONS: [(&str, &str, &str); 10] = [
    ("terse", "Terse output", "bool"),
    ("flush", "Flush typeahead during battle", "bool"),
    ("jump", "Show position only at end of run", "bool"),
    ("seefloor", "Show the lamp-illuminated floor", "sf"),
    ("passgo", "Follow turnings in passageways", "bool"),
    ("tombstone", "Print out tombstone when killed", "bool"),
    ("inven", "Inventory style", "inv"),
    ("name", "Name", "str"),
    ("fruit", "Fruit", "str"),
    ("file", "Save file", "str"),
];

fn option_request(o: &Options, index: usize) -> Request {
    let mut req = Request::new("option", String::new());
    req.cursor = index as i32;
    for (i, (name, desc, kind)) in OPTIONS.iter().copied().enumerate() {
        let (text, value) = if i < 6 {
            let b = [o.terse, o.flush, o.jump, o.see_floor, o.passgo, o.tombstone][i];
            ((if b { "True" } else { "False" }).into(), Value::Flag(b))
        } else if i == 6 {
            let (n, s) = match o.inven.as_str() {
                "slow" => (1, "Slow"),
                "clear" => (2, "Clear"),
                _ => (0, "Overwrite"),
            };
            (s.to_owned(), Value::Number(n))
        } else {
            let s = [&o.name, &o.fruit, &o.file][i - 7];
            (s.clone(), Value::Text(s.clone()))
        };
        req.lines.push(format!("{desc} (\"{name}\"): {text}"));
        req.line_records.push(Some(
            Record::new("opt")
                .arg("name", name)
                .arg("kind", kind)
                .arg("v", value),
        ));
    }
    req
}

fn input_properties(key: char) -> Result<(bool, bool), Stop> {
    if key.is_ascii() {
        return Ok(((' '..='~').contains(&key), false));
    }
    // The Python interface uses the interpreter's Unicode database for both operations.
    Python::attach(|py| -> PyResult<(bool, bool)> {
        let text = PyString::new(py, &key.to_string());
        let printable = text.call_method0("isprintable")?.extract()?;
        let width: String = py
            .import("unicodedata")?
            .call_method1("east_asian_width", (&text,))?
            .extract()?;
        Ok((printable, matches!(width.as_str(), "W" | "F")))
    })
    .map_err(|_| Stop::Unsupported("Unicode character properties"))
}

fn echo(world: &mut World, pos: Coord, s: &str, previous: &Option<(String, MessageRecord)>) {
    let sc = &mut world.sight.screen;
    let end = sc.write_wrapped(pos, s);
    sc.clear_to_end(end);
    if pos.y != 0 {
        return;
    }
    let row = sc.row(0);
    let text = row.trim_end().to_owned();
    let lit = |s: &str| Part {
        tag: Tag::Structured(Record::new("lit").arg("s", s)),
        text: s.into(),
        split: "",
    };
    world.runtime.io.row_zero = if let Some((prefix, pr)) = previous
        && row.chars().take(pos.x as usize).eq(prefix.chars())
    {
        let mut r = pr.clone();
        if !s.is_empty() {
            r.parts.push(lit(s));
        }
        Some((text, r))
    } else if text.is_empty() {
        None
    } else {
        let part = lit(&text);
        Some((
            text,
            MessageRecord {
                parts: vec![part],
                capitalize: false,
            },
        ))
    };
}

impl Session {
    async fn edit_line(
        &self,
        initial: &str,
        template: Request,
        standard: bool,
    ) -> Result<(EditResult, String), Stop> {
        let (pos, prompt, unicode) = self.with(|w| {
            let io = &w.runtime.io;
            let pos = io.cursor;
            let prefix = io.row_record(&w.sight.screen).map(|r| {
                (
                    w.sight
                        .screen
                        .row(0)
                        .chars()
                        .take(pos.x as usize)
                        .collect::<String>(),
                    r.clone(),
                )
            });
            (pos, prefix, w.runtime.options.unicode_input)
        });
        let mut editor = LineEditor::default();
        loop {
            let mut req = template.clone();
            if standard {
                self.with(|w| echo(w, pos, &editor.text, &prompt));
                req.cursor = pos.x + editor.text.chars().count() as i32;
            }
            req.text.clone_from(&editor.text);
            let key = self.request(req).await?;
            let (printable, wide) = input_properties(key)?;
            let status = editor.key(key, unicode, printable, wide, !standard);
            if status != EditResult::Continue {
                let text = editor.value(initial).to_owned();
                if standard {
                    self.with(|w| {
                        echo(w, pos, &text, &prompt);
                        w.runtime.io.position += editor.text.chars().count();
                    });
                }
                return Ok((status, text));
            }
        }
    }

    pub async fn get_line_result(&self, initial: &str) -> Result<(EditResult, String), Stop> {
        self.edit_line(initial, Request::new("line", String::new()), true)
            .await
    }

    pub async fn get_line(&self, initial: &str) -> Result<Option<String>, Stop> {
        let (status, text) = self.get_line_result(initial).await?;
        Ok((status == EditResult::Accept).then_some(text))
    }

    pub async fn options_menu(&self) -> Result<(), Stop> {
        let mut index = 0;
        while index < OPTIONS.len() {
            let request = self.with(|w| option_request(&w.runtime.options, index));
            let mut state = EditResult::Accept;
            if index >= 7 {
                let initial = self.with(|w| {
                    [
                        &w.runtime.options.name,
                        &w.runtime.options.fruit,
                        &w.runtime.options.file,
                    ][index - 7]
                        .clone()
                });
                let (s, text) = self.edit_line(&initial, request, false).await?;
                state = s;
                self.with(|w| match index {
                    7 => w.runtime.options.name = text,
                    8 => w.runtime.options.fruit = text,
                    _ => w.runtime.options.file = text,
                });
            } else {
                let key = self.request(request).await?;
                match key.to_ascii_lowercase() {
                    '\r' | '\n' => {}
                    '\u{1b}' => state = EditResult::Cancel,
                    '-' if index != 3 => state = EditResult::Previous,
                    '-' => {}
                    c @ ('o' | 's' | 'c') if index == 6 => self.with(|w| {
                        w.runtime.options.inven = match c {
                            'o' => "overwrite",
                            's' => "slow",
                            _ => "clear",
                        }
                        .into()
                    }),
                    c @ ('t' | 'f') if index < 6 => {
                        let b = c == 't';
                        self.with(|w| -> Result<(), Stop> {
                            match index {
                                0 => {
                                    w.runtime.options.terse = b;
                                    w.runtime.player.terse = b;
                                }
                                1 => w.runtime.options.flush = b,
                                2 => {
                                    w.runtime.options.jump = b;
                                    w.sight.jump = b;
                                }
                                3 => {
                                    if w.sight.see_floor != b {
                                        if !b {
                                            w.sight.erase_lamp(
                                                &w.level,
                                                w.level.hero,
                                                w.level.hero_room,
                                            );
                                        }
                                        w.sight.see_floor = b;
                                        w.runtime.options.see_floor = b;
                                        if b {
                                            w.sight.look(
                                                &mut w.level,
                                                false,
                                                &mut w.streams,
                                                &mut w.runtime,
                                            )?;
                                        }
                                    }
                                }
                                4 => w.runtime.options.passgo = b,
                                _ => w.runtime.options.tombstone = b,
                            }
                            Ok(())
                        })?;
                    }
                    _ => continue,
                }
            }
            match state {
                EditResult::Cancel => break,
                EditResult::Previous => index = index.saturating_sub(1),
                _ => index += 1,
            }
        }
        let mut request = self.with(|w| option_request(&w.runtime.options, 0));
        request.kind = "more";
        request.cursor = -1;
        request.lines.push("--Press space to continue--".into());
        request.line_records.push(Some(Record::new("press_space")));
        self.wait_for(' ', request).await
    }

    pub async fn get_dir(&self) -> Result<bool, Stop> {
        let repeat = self.with(|w| w.runtime.again && w.runtime.last_direction != '\0');
        if repeat {
            self.with(|w| {
                w.runtime.chase.delta = w.runtime.saved_delta;
                w.runtime.dir_key = w.runtime.last_direction;
            });
        } else {
            let terse = self.with(|w| w.runtime.options.terse);
            let prompt = if terse {
                "direction: "
            } else {
                "which direction? "
            };
            if !terse {
                self.message(prompt, Record::new("dir.prompt").arg("terse", false))?;
            }
            loop {
                let key = self.read("direction").await?;
                self.with(|w| w.runtime.dir_key = key);
                if let Some(d) = direction(key) {
                    self.with(|w| {
                        w.runtime.chase.delta = d;
                        w.runtime.saved_delta = d;
                        w.runtime.dir_key = key.to_ascii_lowercase();
                        w.runtime.last_direction = w.runtime.dir_key;
                    });
                    break;
                }
                if key == '\u{1b}' {
                    self.with(|w| {
                        w.runtime.last_command = w.runtime.previous_command;
                        w.runtime.last_direction = w.runtime.previous_direction;
                        w.runtime.inventory.last_pick = w.runtime.inventory.previous_pick;
                    });
                    return Ok(false);
                }
                self.with(|w| w.runtime.io.position = 0);
                self.message(prompt, Record::new("dir.prompt").arg("terse", terse))?;
            }
        }
        self.with(|w| {
            if w.level.player_flags & 0o1000 != 0 && w.streams.game.rnd(5) == 0 {
                loop {
                    let y = w.streams.game.rnd(3) - 1;
                    let x = w.streams.game.rnd(3) - 1;
                    if y != 0 || x != 0 {
                        w.runtime.chase.delta = Coord::new(y, x);
                        break;
                    }
                }
            }
            w.runtime.io.position = 0;
        });
        Ok(true)
    }
}

impl Session {
    pub async fn save_game(&self) -> Result<(), Stop> {
        self.with(|w| w.runtime.io.position = 0);
        let current = self.with(|w| w.runtime.options.file.clone());
        if !current.is_empty() {
            loop {
                self.message(
                    &format!("save file ({current})? "),
                    Record::new("save.prompt")
                        .arg("file", Record::new("lit").arg("s", current.clone())),
                )?;
                let key = self.read("yesno").await?;
                self.with(|w| w.runtime.io.position = 0);
                match key {
                    '\u{1b}' => return self.clear(),
                    'y' | 'Y' => return Err(Stop::Saved),
                    'n' | 'N' => break,
                    _ => self.message("please answer Y or N", Record::new("save.yn"))?,
                }
            }
        }
        loop {
            self.with(|w| w.runtime.io.position = 0);
            self.message("file name: ", Record::new("save.filename"))?;
            let Some(file) = self.get_line("").await? else {
                return self.clear();
            };
            let empty = file.is_empty();
            self.with(|w| {
                w.runtime.io.position = 0;
                w.runtime.options.file = file;
            });
            if !empty {
                return Err(Stop::Saved);
            }
            self.message("No such file or directory", Record::new("save.nofile"))?;
        }
    }

    pub async fn trap_id(&self) -> Result<(), Stop> {
        if !self.get_dir().await? {
            return Ok(());
        }
        self.with(|w| {
            let r = &mut w.runtime;
            r.chase.delta.y += w.level.hero.y;
            r.chase.delta.x += w.level.hero.x;
            let p = r.chase.delta;
            let terse = r.options.terse;
            let cell = (p.y * crate::dungeon::WIDTH as i32 + p.x) as usize;
            let trap = (1..crate::dungeon::HEIGHT as i32 - 1).contains(&p.y)
                && (0..crate::dungeon::WIDTH as i32).contains(&p.x)
                && w.level.dungeon.chars[cell] == b'^';
            if !terse {
                crate::messages::add(&mut w.context(), "You have found ", Tag::Pending)?;
            }
            if !trap {
                w.context().message(
                    "no trap there",
                    Record::new("trapid.none").arg("terse", terse),
                )?;
            } else {
                let hallu = w.level.player_flags & 0o4000 != 0;
                let i = if hallu {
                    w.streams.display.rnd(8) as usize
                } else {
                    (w.level.dungeon.flags[cell] & 7) as usize
                };
                let t = crate::command_text::TRAP_NAMES[i];
                w.context().message(
                    t,
                    Record::new("trapid")
                        .arg("trap", Record::new("w").arg("c", "trap").arg("s", t))
                        .arg("terse", terse),
                )?;
                if !hallu {
                    w.level.dungeon.flags[cell] |= 0x40;
                }
            }
            Ok(())
        })
    }

    pub async fn fight_direction(&self, key: char) -> Result<Option<char>, Stop> {
        if key == 'F' {
            self.with(|w| w.runtime.chase.kamikaze = true);
        }
        if !self.get_dir().await? {
            self.with(|w| {
                w.sight.after = false;
                if w.runtime.options.fix_kamikaze {
                    w.runtime.chase.kamikaze = false;
                }
            });
            return Ok(None);
        }
        self.with(|w| {
            w.runtime.chase.delta.y += w.level.hero.y;
            w.runtime.chase.delta.x += w.level.hero.x;
            let target = w.runtime.chase.delta;
            let monster = w.level.monsters.iter().position(|m| {
                m.pos == target && (w.level.see_monster(m) || w.level.player_flags & 0o40000 != 0)
            });
            if let Some(i) = monster {
                if crate::chase::diag_ok(&w.level, w.level.hero, target) {
                    w.runtime.chase.to_death = true;
                    w.runtime.battle.max_hit = 0;
                    w.level.monsters[i].flags |= 0o200;
                    w.sight.run_key = w.runtime.dir_key as u8;
                    return Ok(Some(w.runtime.dir_key));
                }
            } else {
                let terse = w.runtime.options.terse;
                if !terse {
                    crate::messages::add(&mut w.context(), "I see ", Tag::Pending)?;
                }
                w.context().message(
                    "no monster there",
                    Record::new("fight.nomonster").arg("terse", terse),
                )?;
                w.sight.after = false;
            }
            if w.runtime.options.fix_kamikaze {
                w.runtime.chase.kamikaze = false;
            }
            Ok(None)
        })
    }

    pub fn manual_pickup(&self) -> Result<(), Stop> {
        self.with(|w| {
            if let Some(ch) = w
                .level
                .objects
                .iter()
                .find(|o| o.pos == w.level.hero)
                .map(|o| o.class)
            {
                if w.level.player_flags & 0o10 != 0 {
                    w.context().message(
                        "You can't.  You're floating off the ground!",
                        Record::new("levit"),
                    )?;
                } else {
                    w.pickup(ch)?;
                }
            } else {
                let terse = w.runtime.options.terse;
                let ctx = &mut w.context();
                if !terse {
                    crate::messages::add(ctx, "there is ", Tag::Pending)?;
                }
                crate::messages::add(ctx, "nothing here", Tag::Pending)?;
                if !terse {
                    crate::messages::add(ctx, " to pick up", Tag::Pending)?;
                }
                crate::messages::end(
                    ctx,
                    Tag::Structured(Record::new("pickup.nothing").arg("terse", terse)),
                )?;
            }
            Ok(())
        })
    }
}
