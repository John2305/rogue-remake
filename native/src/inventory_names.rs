//! The names of items as the game writes them, with the record of their parts.
use super::Inventory;
use crate::item_tables::{
    ARM_INFO, ARMOR_CLASS, POT_INFO, RING_INFO, SCR_INFO, WEAP_INFO, WS_INFO,
};
use crate::items::{Appearances, Item, KNOWN};
use crate::messages::{Record, Value};

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Identification {
    pub known: bool,
    pub guess: Option<String>,
}

#[derive(Debug, Clone, Default)]
pub struct Knowledge {
    pub potions: [Identification; 14],
    pub scrolls: [Identification; 18],
    pub rings: [Identification; 14],
    pub sticks: [Identification; 14],
    /// Dynamic fake weapon name used by dragon fire and bolts.
    pub bolt_name: Option<String>,
}

#[derive(Clone, Copy, Debug)]
pub struct NameOptions<'a> {
    pub fruit: &'a str,
    pub terse: bool,
    pub describe: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ItemName {
    pub text: String,
    pub record: Record,
    /// Log bizarre_item at the item's coordinates when this spelling is requested.
    pub bizarre: bool,
}

fn word(category: &'static str, name: &str) -> Record {
    Record::new("w").arg("c", category).arg("s", name)
}

fn article(noun: &str) -> &'static str {
    if noun
        .as_bytes()
        .first()
        .is_some_and(|ch| b"aAeEiIoOuU".contains(ch))
    {
        "An"
    } else {
        "A"
    }
}

fn unctrl(ch: u8) -> String {
    match ch {
        0..=31 => format!("^{}", char::from(ch + 64)),
        127 => "^?".into(),
        128.. => format!("M-{}", unctrl(ch - 128)),
        _ => char::from(ch).to_string(),
    }
}

impl Knowledge {
    pub fn identify_mut(&mut self, class: u8, which: usize) -> Option<&mut Identification> {
        match class {
            b'!' => self.potions.get_mut(which),
            b'?' => self.scrolls.get_mut(which),
            b'=' => self.rings.get_mut(which),
            b'/' => self.sticks.get_mut(which),
            _ => None,
        }
    }
}

impl Inventory {
    /// This is a pure snapshot operation. A command that calls inv_name stores text in its
    /// prbuf; Game.view can use the same spelling without mutating that buffer.
    pub fn name(
        &self,
        item: &Item,
        knowledge: &Knowledge,
        looks: &Appearances,
        options: NameOptions<'_>,
        drop: bool,
    ) -> ItemName {
        let i = item.which;
        let n = item.count;
        let known = item.flags & KNOWN != 0;
        let mut bizarre = false;
        let mut rec = Record::new("item")
            .arg("t", char::from(item.class).to_string())
            .arg("n", n)
            .arg("drop", drop);
        let mut text = match item.class {
            b'!' | b'=' | b'/' => {
                let (id, name, appearance, category, look_category, noun) = match item.class {
                    b'!' => (
                        &knowledge.potions[i],
                        POT_INFO[i].name,
                        looks.colors[i],
                        "potion",
                        "color",
                        "potion",
                    ),
                    b'=' => (
                        &knowledge.rings[i],
                        RING_INFO[i].name,
                        looks.stones[i],
                        "ring",
                        "stone",
                        "ring",
                    ),
                    _ => (
                        &knowledge.sticks[i],
                        WS_INFO[i].name,
                        looks.materials[i],
                        "stick",
                        if looks.stick_types[i] == "staff" {
                            "wood"
                        } else {
                            "metal"
                        },
                        looks.stick_types[i],
                    ),
                };
                rec = rec
                    .arg("look", word(look_category, appearance))
                    .arg("kind", noun);
                let extra = if item.class == b'=' && known && matches!(i, 0 | 1 | 7 | 8) {
                    rec = rec.arg("bonus", item.arm);
                    format!(" [{:+}]", item.arm)
                } else if item.class == b'/' && known {
                    rec = rec.arg("charges", item.arm).arg("terse", options.terse);
                    if options.terse {
                        format!(" [{}]", item.arm)
                    } else {
                        format!(" [{} charges]", item.arm)
                    }
                } else {
                    String::new()
                };
                let prefix = if n == 1 {
                    format!("A {noun}")
                } else {
                    format!("{n} {noun}s")
                };
                if id.known {
                    rec = rec.arg("real", word(category, name));
                    format!("{prefix} of {name}{extra}({appearance})")
                } else if let Some(guess) = &id.guess {
                    rec = rec.arg("guess", guess.as_str());
                    format!("{prefix} called {guess}{extra}({appearance})")
                } else if n == 1 {
                    format!("{} {appearance} {noun}", article(appearance))
                } else {
                    format!("{n} {appearance} {noun}s")
                }
            }
            b'?' => {
                let prefix = if n == 1 {
                    "A scroll".to_owned()
                } else {
                    format!("{n} scrolls")
                };
                let info = &knowledge.scrolls[i];
                if info.known {
                    let name = SCR_INFO[i].name;
                    rec = rec.arg("real", word("scroll", name));
                    format!("{prefix} of {name}")
                } else if let Some(guess) = &info.guess {
                    rec = rec.arg("guess", guess.as_str());
                    format!("{prefix} called {guess}")
                } else {
                    let title = &looks.scrolls[i];
                    rec = rec.arg("title", title.as_str());
                    format!("{prefix} titled '{title}'")
                }
            }
            b':' if i == 1 => {
                rec = rec.arg("fruit", word("fruit", options.fruit));
                if n == 1 {
                    format!("{} {}", article(options.fruit), options.fruit)
                } else {
                    format!("{n} {}s", options.fruit)
                }
            }
            b':' if n == 1 => "Some food".to_owned(),
            b':' => format!("{n} rations of food"),
            b')' => {
                let name = if i == 9 {
                    knowledge.bolt_name.as_deref().unwrap_or("")
                } else {
                    WEAP_INFO[i].name
                };
                rec = rec.arg("name", word("weapon", name));
                let prefix = if n > 1 {
                    n.to_string()
                } else {
                    article(name).to_owned()
                };
                let bonus = if known {
                    rec = rec.arg(
                        "plus",
                        Value::Tuple(vec![item.hit.into(), item.damage_bonus.into()]),
                    );
                    format!("{:+},{:+} ", item.hit, item.damage_bonus)
                } else {
                    String::new()
                };
                format!("{prefix} {bonus}{name}{}", if n > 1 { "s" } else { "" })
            }
            b']' => {
                let name = ARM_INFO[i].name;
                rec = rec.arg("name", word("armor", name));
                if known {
                    let plus = ARMOR_CLASS[i] - item.arm;
                    let ac = 10 - item.arm;
                    rec = rec
                        .arg("plus", plus)
                        .arg("ac", ac)
                        .arg("terse", options.terse);
                    format!(
                        "{plus:+} {name} [{}{ac}]",
                        if options.terse { "" } else { "protection " }
                    )
                } else {
                    name.to_owned()
                }
            }
            b',' => "The Amulet of Yendor".to_owned(),
            b'*' => {
                rec = rec.arg("gold", item.arm);
                format!("{} Gold pieces", item.arm)
            }
            ch => {
                bizarre = true;
                rec.args[0].1 = "bizarre".into();
                let label = unctrl(ch);
                rec = rec.arg("ch", label.as_str());
                format!("Something bizarre {label}")
            }
        };
        if matches!(item.class, b')' | b']') {
            if let Some(label) = &item.label {
                rec = rec.arg("label", label.as_str());
                text.push_str(" called ");
                text.push_str(label);
            }
        }
        if options.describe {
            let uid = Some(item.uid);
            let mut used = Vec::new();
            if self.armor == uid {
                text.push_str(" (being worn)");
                used.push("worn".into());
            }
            if self.weapon == uid {
                text.push_str(" (weapon in hand)");
                used.push("wield".into());
            }
            if self.rings[0] == uid {
                text.push_str(" (on left hand)");
                used.push("left".into());
            } else if self.rings[1] == uid {
                text.push_str(" (on right hand)");
                used.push("right".into());
            }
            if !used.is_empty() {
                rec = rec.arg("use", Value::Tuple(used));
            }
        }
        if let Some(first) = text.get_mut(..1) {
            if drop {
                first.make_ascii_lowercase();
            } else {
                first.make_ascii_uppercase();
            }
        }
        if let Some((cut, _)) = text.char_indices().nth(1023) {
            text.truncate(cut);
        }
        ItemName {
            text,
            record: rec,
            bizarre,
        }
    }
}
