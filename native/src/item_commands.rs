//! Inventory selection, suspendable overlays and discovery lists.
#[path = "effects.rs"]
mod effects;
#[path = "equipment.rs"]
pub(crate) mod equipment;
#[path = "scrolls.rs"]
mod scrolls;
#[path = "sticks.rs"]
mod sticks;

use crate::commands::Session;
use crate::input::{EditResult, ItemFilter, Request};
use crate::inventory::ItemName;
use crate::items::Item;
use crate::level::LevelLog;
use crate::messages::{self, Outcome, Record, Tag, Value};
use crate::world::{Stop, World};

const PRESS: &str = "--Press space to continue--";
const ESC: char = '\u{1b}';

#[derive(Clone, Debug)]
pub struct Listing {
    pub object_count: usize,
    pub line_count: usize,
    pub new_page: bool,
    pub max_length: i32,
    pub last_format: Option<String>,
    pub last_arg: Option<String>,
    pub last_record: Option<Record>,
    pub lines: Vec<String>,
    pub records: Vec<Option<Record>>,
}

impl Default for Listing {
    fn default() -> Self {
        Self {
            object_count: 0,
            line_count: 0,
            new_page: false,
            max_length: -1,
            last_format: None,
            last_arg: None,
            last_record: None,
            lines: Vec::new(),
            records: Vec::new(),
        }
    }
}

pub fn word(category: &'static str, value: &str) -> Record {
    Record::new("w").arg("c", category).arg("s", value)
}

pub fn name(w: &mut World, item: &Item, drop: bool) -> ItemName {
    let r = &mut w.runtime;
    let options = crate::inventory::NameOptions {
        fruit: &r.options.fruit,
        terse: r.options.terse,
        describe: r.options.inv_describe,
    };
    let name = r
        .inventory
        .name(item, &r.knowledge, &w.level.items.names, options, drop);
    r.format_buffer.clone_from(&name.text);
    if name.bizarre {
        w.level.logs.push(LevelLog {
            depth: w.level.depth,
            turn: w.level.log_turn,
            kind: "bizarre_item",
            pos: Some(item.pos),
            detail: format!("inv_name of type {:?}", item.class as char),
        });
    }
    name
}

fn matches(filter: &ItemFilter, item: &Item) -> bool {
    match filter {
        ItemFilter::Class(ch) => *ch == char::from(item.class),
        ItemFilter::Code(0) => true,
        ItemFilter::Code(-1) => !matches!(item.class, b':' | b','),
        ItemFilter::Code(-2) => matches!(item.class, b'=' | b'/'),
        _ => false,
    }
}

impl Session {
    pub(crate) fn terse(&self) -> bool {
        self.with(|w| w.runtime.options.terse)
    }
    pub(crate) fn after(&self, value: bool) {
        self.with(|w| w.sight.after = value);
    }
    pub(crate) fn simple(&self, id: &'static str, text: &str) -> Result<(), Stop> {
        self.message(text, Record::new(id))
    }
    pub(crate) fn variant(
        &self,
        id: &'static str,
        full: &str,
        terse_text: &str,
    ) -> Result<(), Stop> {
        let terse = self.terse();
        self.message(
            if terse { terse_text } else { full },
            Record::new(id).arg("terse", terse),
        )
    }
    pub(crate) fn append(&self, text: &str) -> Result<(), Stop> {
        self.with(|w| messages::add(&mut w.context(), text, Tag::Pending))
    }
    fn end_message(&self, rec: Record) -> Result<(), Stop> {
        self.with(|w| messages::end(&mut w.context(), Tag::Structured(rec)))
            .map(|_| ())
    }
    pub(crate) fn item_copy(&self, uid: u32) -> Item {
        self.with(|w| {
            w.runtime
                .inventory
                .get(uid)
                .expect("selected pack item")
                .clone()
        })
    }
    pub(crate) fn item_name(&self, item: &Item, drop: bool) -> ItemName {
        self.with(|w| name(w, item, drop))
    }

    async fn add_line(
        &self,
        fmt: Option<&str>,
        arg: Option<&str>,
        rec: Option<Record>,
    ) -> Result<Outcome, Stop> {
        let slow = self.with(|w| {
            let l = &mut w.runtime.listing;
            let slow = w.runtime.options.inven == "slow";
            if l.line_count == 0 {
                l.lines.clear();
                l.records.clear();
                if slow {
                    w.runtime.io.position = 0;
                }
            }
            slow
        });
        let text = fmt.unwrap_or_default();
        let text = match arg {
            Some(value) => text.replacen("%s", value, 1),
            None => text.to_owned(),
        };
        if slow {
            if fmt.is_some_and(|f| !f.is_empty()) {
                let result = self.with(|w| {
                    messages::show(
                        &mut w.context(),
                        &text,
                        rec.clone().map_or(Tag::Raw, Tag::Structured),
                    )
                })?;
                if result == Outcome::Escape {
                    return Ok(result);
                }
            }
            self.with(|w| w.runtime.listing.line_count += 1);
            return Ok(Outcome::Continue);
        }
        let page = self.with(|w| {
            let l = &mut w.runtime.listing;
            if l.max_length < 0 {
                l.max_length = PRESS.len() as i32;
            }
            l.line_count >= 23 || fmt.is_none()
        });
        if page {
            let (clear, mut request) = self.with(|w| {
                let l = &w.runtime.listing;
                let mut request = Request::new("more", String::new());
                request.lines = l.lines.clone();
                request.line_records = l.records.clone();
                (
                    w.runtime.options.inven == "overwrite" && fmt.is_none() && !l.new_page,
                    request,
                )
            });
            if clear {
                self.clear()?;
            }
            request.lines.push(PRESS.to_owned());
            request.line_records.push(Some(Record::new("press_space")));
            self.wait_for(' ', request).await?;
            self.with(|w| {
                let l = &mut w.runtime.listing;
                l.lines.clear();
                l.records.clear();
                l.new_page = true;
                l.line_count = 0;
                l.max_length = PRESS.len() as i32;
            });
        }
        if let Some(fmt) = fmt {
            self.with(|w| {
                let l = &mut w.runtime.listing;
                if l.line_count == 0 && fmt.is_empty() {
                    return;
                }
                l.max_length = l.max_length.max(text.chars().count() as i32);
                l.lines.push(text);
                l.records.push(rec.clone());
                l.line_count += 1;
                l.last_format = Some(fmt.to_owned());
                l.last_arg = arg.map(str::to_owned);
                l.last_record = rec;
            });
        }
        Ok(Outcome::Continue)
    }

    async fn end_list(&self) -> Result<(), Stop> {
        let (slow, one) = self.with(|w| {
            let l = &w.runtime.listing;
            (
                w.runtime.options.inven == "slow",
                l.line_count == 1 && !l.new_page,
            )
        });
        if !slow {
            if one {
                self.with(|w| {
                    w.runtime.io.position = 0;
                    let text = w.runtime.listing.lines[0].clone();
                    let rec = w.runtime.listing.last_record.clone();
                    messages::show(
                        &mut w.context(),
                        &text,
                        rec.map_or(Tag::Raw, Tag::Structured),
                    )?;
                    w.runtime.listing.lines.clear();
                    w.runtime.listing.records.clear();
                    Ok::<_, Stop>(())
                })?;
            } else {
                self.add_line(None, None, None).await?;
            }
        }
        self.with(|w| {
            w.runtime.listing.line_count = 0;
            w.runtime.listing.new_page = false;
        });
        Ok(())
    }

    pub async fn list_items(&self, filter: &ItemFilter) -> Result<bool, Stop> {
        let ids = self.with(|w| {
            w.runtime.listing.object_count = 0;
            w.runtime
                .inventory
                .items
                .iter()
                .filter(|o| matches(filter, o))
                .map(|o| o.uid)
                .collect::<Vec<_>>()
        });
        if ids.is_empty() {
            if matches!(filter, ItemFilter::Code(0)) {
                self.variant("inv.empty", "you are empty handed", "empty handed")?;
            } else {
                self.variant(
                    "inv.noappropriate",
                    "you don't have anything appropriate",
                    "nothing appropriate",
                )?;
            }
            return Ok(false);
        }
        for uid in ids {
            self.with(|w| {
                w.runtime.listing.object_count += 1;
                w.runtime.io.escape = true;
            });
            let item = self.item_copy(uid);
            let letter = char::from(item.letter);
            let nm = self.item_name(&item, false);
            let rec = Record::new("inv.line")
                .arg("letter", letter.to_string())
                .arg("item", nm.record);
            let result = self
                .add_line(Some(&format!("{letter}) %s")), Some(&nm.text), Some(rec))
                .await?;
            self.with(|w| w.runtime.io.escape = false);
            if result == Outcome::Escape {
                self.clear()?;
                return Ok(true);
            }
        }
        self.end_list().await?;
        Ok(true)
    }

    pub async fn choose_item(
        &self,
        purpose: &'static str,
        filter: ItemFilter,
    ) -> Result<Option<u32>, Stop> {
        if self.with(|w| w.runtime.inventory.items.is_empty()) {
            self.simple("pack.empty", "you aren't carrying anything")?;
            return Ok(None);
        }
        if self.with(|w| w.runtime.again) {
            let pick = self.with(|w| w.runtime.inventory.last_pick);
            if pick.is_none() {
                self.simple("pack.ranout", "you ran out")?;
            }
            return Ok(pick);
        }
        loop {
            let terse = self.terse();
            if !terse {
                self.append("which object do you want to ")?;
            }
            self.append(purpose)?;
            if terse {
                self.append(" what")?;
            }
            self.message(
                "? (* for list): ",
                Record::new("getitem.prompt")
                    .arg("purpose", word("purpose", purpose))
                    .arg("terse", terse),
            )?;
            let mut request = Request::new("item", String::new());
            request.item_type = Some(filter.clone());
            let ch = self.request(request).await?;
            self.with(|w| w.runtime.io.position = 0);
            if ch == ESC {
                self.with(|w| {
                    let r = &mut w.runtime;
                    r.last_command = r.previous_command;
                    r.last_direction = r.previous_direction;
                    r.inventory.last_pick = r.inventory.previous_pick;
                    w.sight.after = false;
                });
                self.clear()?;
                return Ok(None);
            }
            self.with(|w| w.runtime.listing.object_count = 1);
            if ch == '*' {
                if !self.list_items(&filter).await? {
                    self.after(false);
                    return Ok(None);
                }
            } else if let Some(uid) = self.with(|w| {
                w.runtime
                    .inventory
                    .items
                    .iter()
                    .find(|o| char::from(o.letter) == ch)
                    .map(|o| o.uid)
            }) {
                return Ok(Some(uid));
            } else {
                let c =
                    crate::input::command_unctrl(ch, if purpose == "identify" { 6 } else { 5 })?;
                self.message(
                    &format!("'{c}' is not a valid item"),
                    Record::new("getitem.invalid").arg("ch", c),
                )?;
            }
        }
    }

    async fn inspect_item(&self) -> Result<(), Stop> {
        let len = self.with(|w| w.runtime.inventory.items.len());
        if len == 0 {
            return self.simple("pack.empty", "you aren't carrying anything");
        }
        let letter = if len == 1 {
            'a'
        } else {
            self.variant(
                "inv.which",
                "which item do you wish to inventory: ",
                "item: ",
            )?;
            self.with(|w| w.runtime.io.position = 0);
            let c = self.read("item").await?;
            if c == ESC {
                return self.clear();
            }
            c
        };
        let item = self.with(|w| {
            if len == 1 {
                w.runtime.inventory.items.first()
            } else {
                w.runtime
                    .inventory
                    .items
                    .iter()
                    .find(|o| char::from(o.letter) == letter)
            }
            .cloned()
        });
        if let Some(item) = item {
            let nm = self.item_name(&item, false);
            self.message(
                &format!("{letter}) {}", nm.text),
                Record::new("inv.line")
                    .arg("letter", letter.to_string())
                    .arg("item", nm.record),
            )
        } else {
            let ch = crate::input::command_unctrl(letter, 4)?;
            self.message(
                &format!("'{ch}' not in pack"),
                Record::new("inv.notinpack").arg("ch", ch),
            )
        }
    }

    async fn discovery_class(&self, class: u8) -> Result<(), Stop> {
        let selected = self.with(|w| {
            let info = &w.runtime.knowledge;
            let entries = match class {
                b'!' => &info.potions[..],
                b'?' => &info.scrolls[..],
                b'=' => &info.rings[..],
                _ => &info.sticks[..],
            };
            let mut order: Vec<_> = (0..entries.len()).collect();
            for i in (1..=order.len()).rev() {
                let j = w.streams.display.rnd(i as i32) as usize;
                order.swap(i - 1, j);
            }
            order.retain(|&i| entries[i].known || entries[i].guess.is_some());
            order
        });
        if selected.is_empty() {
            let terse = self.terse();
            let kind = match class {
                b'!' => "potion",
                b'?' => "scroll",
                b'=' => "ring",
                _ => "stick",
            };
            let text = format!(
                "{} about any {kind}s",
                if terse {
                    "Nothing"
                } else {
                    "Haven't discovered anything"
                }
            );
            self.with(|w| w.runtime.format_buffer.clone_from(&text));
            self.add_line(
                Some(&text),
                None,
                Some(
                    Record::new("disc.nothing")
                        .arg("terse", terse)
                        .arg("type", char::from(class).to_string()),
                ),
            )
            .await?;
        } else {
            let mut dummy = Item::blank(0);
            dummy.count = 1;
            dummy.class = class;
            for i in selected {
                dummy.which = i;
                let nm = self.item_name(&dummy, false);
                self.add_line(Some("%s"), Some(&nm.text), Some(nm.record))
                    .await?;
            }
        }
        Ok(())
    }

    async fn discovered(&self) -> Result<(), Stop> {
        let terse = self.terse();
        let class = loop {
            if !terse {
                self.append("for ")?;
            }
            self.append("what type")?;
            if !terse {
                self.append(" of object do you want a list")?;
            }
            self.message(
                "? (* for all)",
                Record::new("disc.prompt").arg("terse", terse),
            )?;
            let c = self.read("char").await?;
            match c {
                ESC => return self.clear(),
                '!' | '?' | '=' | '/' | '*' => break c,
                _ if terse => self.simple("disc.notype", "Not a type")?,
                _ => self.message(
                    "Please type one of !?=/ (ESCAPE to quit)",
                    Record::new("disc.typeone").arg("types", "!?=/"),
                )?,
            }
        };
        if class == '*' {
            for (i, c) in b"!?=/".iter().enumerate() {
                if i != 0 {
                    self.add_line(Some(""), None, Some(Record::new("blank")))
                        .await?;
                }
                self.discovery_class(*c).await?;
            }
        } else {
            self.discovery_class(class as u8).await?;
        }
        self.end_list().await
    }

    fn current_item(
        &self,
        id: Option<u32>,
        how: &'static str,
        where_: Option<&'static str>,
    ) -> Result<(), Stop> {
        self.after(false);
        let terse = self.terse();
        let where_value = where_.map_or(Value::None, Value::from);
        if let Some(uid) = id {
            if !terse {
                self.append(&format!("you are {how} ("))?;
            }
            let o = self.item_copy(uid);
            self.with(|w| w.runtime.options.inv_describe = false);
            let nm = self.item_name(&o, true);
            self.append(&format!("{}) {}", char::from(o.letter), nm.text))?;
            self.with(|w| w.runtime.options.inv_describe = true);
            if let Some(place) = where_ {
                self.append(&format!(" {place}"))?;
            }
            self.end_message(
                Record::new("current")
                    .arg("how", how)
                    .arg("letter", char::from(o.letter).to_string())
                    .arg("item", nm.record)
                    .arg("where", where_value)
                    .arg("terse", terse),
            )
        } else {
            if !terse {
                self.append("you are ")?;
            }
            self.append(&format!("{how} nothing"))?;
            if let Some(place) = where_ {
                self.append(&format!(" {place}"))?;
            }
            self.end_message(
                Record::new("current.none")
                    .arg("how", how)
                    .arg("where", where_value)
                    .arg("terse", terse),
            )
        }
    }

    pub(crate) async fn call_it(&self, class: u8, which: usize) -> Result<(), Stop> {
        let prompt = self.with(|w| {
            let entry = w.runtime.knowledge.identify_mut(class, which).unwrap();
            if entry.known {
                entry.guess = None;
                false
            } else {
                entry.guess.is_none()
            }
        });
        if prompt {
            self.variant("call.prompt", "what do you want to call it? ", "call it: ")?;
            let previous = self.with(|w| w.runtime.format_buffer.clone());
            let (status, value) = self.get_line_result(&previous).await?;
            self.with(|w| {
                w.runtime.format_buffer.clone_from(&value);
                if status == EditResult::Accept {
                    w.runtime
                        .knowledge
                        .identify_mut(class, which)
                        .unwrap()
                        .guess = Some(value);
                }
            });
        }
        Ok(())
    }

    async fn call_item(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("call", ItemFilter::Code(-1)).await? else {
            return Ok(());
        };
        let o = self.item_copy(uid);
        if o.class == b':' {
            return self.simple("call.food", "you can't call that anything");
        }
        let (known, guess, appearance) = self.with(|w| {
            let a = &w.level.items.names;
            let look = match o.class {
                b'!' => a.colors[o.which],
                b'?' => &a.scrolls[o.which],
                b'=' => a.stones[o.which],
                b'/' => a.materials[o.which],
                _ => "",
            };
            if let Some(info) = w.runtime.knowledge.identify_mut(o.class, o.which) {
                (info.known, info.guess.clone(), look.to_owned())
            } else {
                (false, o.label.clone(), String::new())
            }
        });
        if known {
            return self.simple("call.known", "that has already been identified");
        }
        if let Some(g) = &guess {
            let terse = self.terse();
            if !terse {
                self.append("Was ")?;
            }
            self.message(
                &format!("called \"{g}\""),
                Record::new("call.was")
                    .arg("name", g.as_str())
                    .arg("terse", terse),
            )?;
        }
        self.variant("call.prompt", "what do you want to call it? ", "call it: ")?;
        let previous = guess.unwrap_or(appearance);
        self.with(|w| w.runtime.format_buffer.clone_from(&previous));
        let (status, value) = self.get_line_result(&previous).await?;
        self.with(|w| {
            w.runtime.format_buffer.clone_from(&value);
            if status == EditResult::Accept {
                if let Some(info) = w.runtime.knowledge.identify_mut(o.class, o.which) {
                    info.guess = Some(value);
                } else if let Some(item) = w.runtime.inventory.get_mut(uid) {
                    item.label = Some(value);
                }
            }
        });
        Ok(())
    }

    pub async fn item_command(&self, key: char) -> Result<(), Stop> {
        self.after(!matches!(key, 'i' | 'I' | 'D' | ')' | ']' | '='));
        match key {
            'i' => {
                self.list_items(&ItemFilter::Code(0)).await?;
                Ok(())
            }
            'I' => self.inspect_item().await,
            'D' => self.discovered().await,
            'c' => {
                self.call_item().await?;
                self.after(false);
                Ok(())
            }
            ')' => self.current_item(self.with(|w| w.runtime.inventory.weapon), "wielding", None),
            ']' => self.current_item(self.with(|w| w.runtime.inventory.armor), "wearing", None),
            '=' => {
                let terse = self.terse();
                self.current_item(
                    self.with(|w| w.runtime.inventory.rings[0]),
                    "wearing",
                    Some(if terse { "(L)" } else { "on left hand" }),
                )?;
                self.current_item(
                    self.with(|w| w.runtime.inventory.rings[1]),
                    "wearing",
                    Some(if terse { "(R)" } else { "on right hand" }),
                )
            }
            'd' | 'e' | 'w' | 'W' | 'T' | 'P' | 'R' | 't' => self.equipment_command(key).await,
            'q' => self.quaff().await,
            'r' => self.read_scroll().await,
            'z' => self.zap().await,
            _ => Err(Stop::Unsupported("item command")),
        }
    }
}
