//! Score entries, tombstone composition and the final inventory sale.
use crate::command_text::MONSTER_NAMES;
use crate::inventory::NameOptions;
use crate::item_tables::{ARM_INFO, ARMOR_CLASS, POT_INFO, SCR_INFO, WEAP_INFO, WS_INFO};
use crate::items::KNOWN;
use crate::messages::Record;
use crate::world::{Context, Stop};

#[path = "ending_text.rs"]
mod text;
pub use text::WIN_BANNER;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Sale {
    pub letter: char,
    pub worth: i32,
    pub name: String,
    pub name_record: Record,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Ending {
    pub reason: &'static str,
    pub monster: char,
    pub score: i32,
    pub flags: i32,
    pub reason_text: &'static str,
    pub level: i32,
    pub killer: String,
    pub name: String,
    pub gold: i32,
    pub screen: Vec<String>,
    pub screen_records: Vec<Option<Record>>,
    pub killer_record: Option<Record>,
    pub items: Option<Vec<Sale>>,
    pub banner: Option<Vec<String>>,
    pub banner_records: Option<Vec<Record>>,
}

fn word(category: &'static str, value: &str) -> Record {
    Record::new("w").arg("c", category).arg("s", value)
}

fn vowel(s: &str) -> &'static str {
    if s.starts_with(['a', 'e', 'i', 'o', 'u']) {
        "n"
    } else {
        ""
    }
}

pub(crate) fn killer(mon: char, with_article: bool) -> (String, Record) {
    let (name, category, article) = if mon.is_ascii_uppercase() {
        (MONSTER_NAMES[mon as usize - 'A' as usize], "monster", true)
    } else {
        let (name, art) = match mon {
            'a' => ("arrow", true),
            'b' => ("bolt", true),
            'd' => ("dart", true),
            's' => ("starvation", false),
            'h' => ("hypothermia", false),
            _ => ("Wally the Wonder Badger", false),
        };
        (name, "killer", art)
    };
    let art = with_article && article;
    let rendered = if art {
        format!("a{} {name}", vowel(name))
    } else {
        name.to_owned()
    };
    (
        rendered,
        Record::new("killer")
            .arg("monst", mon.to_string())
            .arg("art", art)
            .arg("name", word(category, name)),
    )
}

fn padded(s: &str) -> String {
    s.chars().chain(std::iter::repeat(' ')).take(80).collect()
}

fn put(row: &mut String, x: isize, s: &str) {
    let line: Vec<_> = padded(row).chars().collect();
    let slice = |i: isize| {
        if i < 0 {
            (80 + i).clamp(0, 80) as usize
        } else {
            i.min(80) as usize
        }
    };
    *row = line[..slice(x)]
        .iter()
        .copied()
        .chain(s.chars())
        .chain(
            line[slice(x + s.chars().count() as isize)..]
                .iter()
                .copied(),
        )
        .take(80)
        .collect();
}

fn centered(row: &mut String, s: &str) {
    put(row, 28 - s.chars().count().div_ceil(2) as isize, s);
}

impl Context<'_> {
    /// Call once when Stop escapes the command loop, before publishing the terminal view.
    pub fn finish_ending(&mut self, stop: &Stop) {
        if self.runtime.ending.is_some() {
            return;
        }
        let (reason, monster, flags) = match *stop {
            Stop::Quit => ("quit", '\0', 1),
            Stop::Killed(ch) => (
                "killed",
                ch,
                if self.runtime.inventory.amulet { 3 } else { 0 },
            ),
            Stop::Won => ("won", ' ', 2),
            _ => return,
        };
        let mut e = Ending {
            reason,
            monster,
            flags,
            reason_text: ["killed", "quit", "A total winner", "killed with Amulet"][flags as usize],
            level: if flags == 2 {
                self.level.max_depth
            } else {
                self.level.depth
            },
            score: self.runtime.gold,
            killer: String::new(),
            name: self.runtime.options.name.clone(),
            gold: self.runtime.gold,
            screen: vec![String::new(); 24],
            screen_records: vec![None; 24],
            killer_record: None,
            items: None,
            banner: None,
            banner_records: None,
        };
        match *stop {
            Stop::Quit => {
                e.screen[22] = format!("You quit with {} gold pieces", e.gold);
                e.screen_records[22] = Some(Record::new("rip.quit").arg("gold", e.gold));
            }
            Stop::Killed(ch) => {
                self.runtime.gold -= self.runtime.gold.div_euclid(10);
                e.gold = self.runtime.gold;
                let (name, name_rec) = killer(ch, false);
                let art = !matches!(ch, 's' | 'h');
                if self.runtime.options.tombstone {
                    for (i, &row) in text::RIP.iter().enumerate() {
                        e.screen[i + 8] = row.into();
                        e.screen_records[i + 8] = Some(Record::new("rip.art").arg("i", i as i32));
                    }
                    centered(&mut e.screen[17], &name);
                    e.screen_records[17] =
                        Some(Record::new("rip.tomb.killer").arg("killer", name_rec));
                    let mut by = Record::new("rip.tomb.by").arg("art", art);
                    if art {
                        let n = vowel(&name);
                        put(&mut e.screen[16], 33, n);
                        by = by.arg("n", n);
                    } else {
                        put(&mut e.screen[16], 32, " ");
                    }
                    e.screen_records[16] = Some(by);
                    centered(&mut e.screen[14], &e.name);
                    e.screen_records[14] =
                        Some(Record::new("rip.tomb.name").arg("name", e.name.as_str()));
                    centered(&mut e.screen[15], &format!("{} Au", e.gold));
                    e.screen_records[15] = Some(Record::new("rip.tomb.gold").arg("gold", e.gold));
                } else {
                    let a = if art {
                        format!("a{} ", vowel(&name))
                    } else {
                        String::new()
                    };
                    e.screen[22] = format!("Killed by {a}{name} with {} gold", e.gold);
                    e.screen_records[22] = Some(
                        Record::new("rip.killedby")
                            .arg("killer", name_rec)
                            .arg("art", art)
                            .arg("gold", e.gold),
                    );
                }
                let (name, rec) = killer(ch, true);
                self.runtime.format_buffer = name.clone();
                e.killer = name;
                e.killer_record = Some(rec);
            }
            Stop::Won => {
                self.sell_pack(&mut e);
                // The sale identifies worn rings before the terminal hunger estimate is displayed.
                self.sync_equipment();
            }
            _ => unreachable!(),
        }
        e.score = self.runtime.gold;
        for row in &mut e.screen {
            *row = padded(row);
        }
        self.runtime.ending = Some(e);
    }

    fn sell_pack(&mut self, e: &mut Ending) {
        let mut sales = Vec::new();
        e.screen[0] = "   Worth  Item".into();
        e.screen_records[0] = Some(Record::new("win.header"));
        for i in 0..self.runtime.inventory.items.len() {
            let obj = &mut self.runtime.inventory.items[i];
            let w = obj.which;
            let mut worth = match obj.class {
                b':' => 2 * obj.count,
                b')' => {
                    obj.flags |= KNOWN;
                    WEAP_INFO.get(w).map_or(0, |o| o.worth)
                        * (3 * (obj.hit + obj.damage_bonus) + obj.count)
                }
                b']' => {
                    obj.flags |= KNOWN;
                    ARM_INFO[w].worth + (9 - obj.arm) * 100 + 10 * (ARMOR_CLASS[w] - obj.arm)
                }
                b'!' | b'?' => {
                    let id = self.runtime.knowledge.identify_mut(obj.class, w).unwrap();
                    let mut worth = if obj.class == b'!' {
                        POT_INFO[w].worth
                    } else {
                        SCR_INFO[w].worth
                    } * obj.count;
                    if !id.known {
                        worth /= 2;
                    }
                    id.known = true;
                    worth
                }
                b'=' | b'/' => {
                    let id = self.runtime.knowledge.identify_mut(obj.class, w).unwrap();
                    let mut worth = if obj.class == b'/' {
                        WS_INFO[w].worth + 20 * obj.arm
                    } else {
                        let base = self.level.items.names.ring_worth[w];
                        if matches!(w, 0 | 1 | 7 | 8) {
                            if obj.arm > 0 {
                                base + obj.arm * 100
                            } else {
                                10
                            }
                        } else {
                            base
                        }
                    };
                    if obj.flags & KNOWN == 0 {
                        worth /= 2;
                    }
                    obj.flags |= KNOWN;
                    id.known = true;
                    worth
                }
                b',' => 1000,
                _ => 0,
            };
            worth = worth.max(0);
            let obj = &self.runtime.inventory.items[i];
            let name = self.runtime.inventory.name(
                obj,
                &self.runtime.knowledge,
                &self.level.items.names,
                NameOptions {
                    fruit: &self.runtime.options.fruit,
                    terse: self.runtime.options.terse,
                    describe: self.runtime.options.inv_describe,
                },
                false,
            );
            self.runtime.format_buffer = name.text.clone();
            let letter = char::from(obj.letter);
            if i + 1 < 24 {
                e.screen[i + 1] = format!("{letter}) {worth:5}  {}", name.text);
                e.screen_records[i + 1] = Some(
                    Record::new("win.item")
                        .arg("letter", letter.to_string())
                        .arg("worth", worth)
                        .arg("item", name.record.clone()),
                );
            }
            sales.push(Sale {
                letter,
                worth,
                name: name.text,
                name_record: name.record,
            });
            self.runtime.gold += worth;
        }
        let last = 1 + sales.len();
        if last < 24 {
            e.screen[last] = format!("   {:5}  Gold Pieces          ", e.gold);
            e.screen_records[last] = Some(Record::new("win.gold").arg("gold", e.gold));
        }
        e.items = Some(sales);
        e.banner = Some(WIN_BANNER.iter().map(|s| s.to_string()).collect());
        e.banner_records = Some(
            (0..WIN_BANNER.len())
                .map(|i| Record::new("win.banner").arg("i", i as i32))
                .collect(),
        );
    }
}
