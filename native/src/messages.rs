//! Message assembly, screen row zero and typeahead during --More--.

use std::collections::VecDeque;
use std::mem;

use crate::dungeon::Coord;
use crate::screen::Screen;

mod data;
pub use data::{MessageRecord, Part, Record, Tag, Value};

#[derive(Debug, Clone)]
pub struct Messages {
    pub buffer: String,
    pub parts: Vec<Part>,
    pub last: String,
    pub last_parts: Vec<Part>,
    pub position: usize,
    pub new_position: usize,
    pub lower: bool,
    pub save: bool,
    pub escape: bool,
    pub cursor: Coord,
    pub row_zero: Option<(String, MessageRecord)>,
    pub pending_keys: VecDeque<char>,
    pub text: Vec<String>,
    pub records: Vec<MessageRecord>,
    pub more_points: Vec<usize>,
    pub more_esc: Vec<bool>,
    pub(crate) carry: Option<(usize, usize)>,
}

impl Default for Messages {
    fn default() -> Self {
        Self {
            buffer: String::new(),
            parts: Vec::new(),
            last: String::new(),
            last_parts: Vec::new(),
            position: 0,
            new_position: 0,
            lower: false,
            save: true,
            escape: false,
            cursor: Coord::default(),
            row_zero: None,
            pending_keys: VecDeque::new(),
            text: Vec::new(),
            records: Vec::new(),
            more_points: Vec::new(),
            more_esc: Vec::new(),
            carry: None,
        }
    }
}

fn trailing_pending(parts: &[Part]) -> usize {
    parts
        .iter()
        .rposition(|p| p.tag != Tag::Pending)
        .map_or(0, |i| i + 1)
}

fn join(parts: &[Part]) -> String {
    parts.iter().map(|part| part.text.as_str()).collect()
}

impl Messages {
    pub fn begin_chunk(&mut self, keys: &str) {
        self.text.clear();
        self.records.clear();
        self.more_points.clear();
        self.more_esc.clear();
        self.carry = None;
        self.pending_keys.clear();
        self.pending_keys.extend(keys.chars());
    }

    pub fn tag(&mut self, tag: Tag) {
        match tag {
            Tag::Raw => {
                for p in &mut self.parts {
                    if p.tag == Tag::Pending {
                        p.tag = Tag::Raw;
                    }
                }
            }
            Tag::Structured(rec) => {
                let start = trailing_pending(&self.parts);
                if start == self.parts.len() {
                    return;
                }
                let mut split = "";
                if start == 0
                    && let Some((message, part)) = self.carry.take()
                {
                    let previous = &mut self.records[message].parts;
                    let text = join(&previous[part..]);
                    previous.truncate(part);
                    previous.push(Part {
                        tag: Tag::Structured(rec.clone()),
                        text,
                        split: "head",
                    });
                    split = "tail";
                }
                let text = join(&self.parts[start..]);
                self.parts.truncate(start);
                self.parts.push(Part {
                    tag: Tag::Structured(rec),
                    text,
                    split,
                });
            }
            Tag::Pending => {}
        }
    }

    pub fn row_record(&self, screen: &Screen) -> Option<&MessageRecord> {
        self.row_zero
            .as_ref()
            .and_then(|(text, record)| (screen.row(0).trim_end() == text).then_some(record))
    }
}

/// look(false) may redraw the map and advance the independent display stream.
/// Ctrl-C executes quit synchronously from the same chunk, even inside an inventory listing.
pub trait MessageHost {
    type End;
    fn messages(&mut self) -> &mut Messages;
    fn screen(&mut self) -> &mut Screen;
    fn look_for_more(&mut self) -> Result<(), Self::End>;
    fn quit_from_more(&mut self) -> Result<(), Self::End>;
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum Outcome {
    Continue,
    Escape,
}

pub fn add<H: MessageHost>(host: &mut H, text: &str, tag: Tag) -> Result<(), H::End> {
    if text.chars().count() + host.messages().new_position >= 71 {
        end(host, Tag::Pending)?;
    }
    let m = host.messages();
    m.buffer.push_str(text);
    m.new_position = m.buffer.chars().count();
    m.parts.push(Part {
        tag: Tag::Pending,
        text: text.to_owned(),
        split: "",
    });
    m.tag(tag);
    Ok(())
}

pub fn show<H: MessageHost>(host: &mut H, text: &str, tag: Tag) -> Result<Outcome, H::End> {
    if text.is_empty() {
        host.screen().clear_to_end(Coord::default());
        host.messages().position = 0;
        host.messages().row_zero = None;
        return Ok(Outcome::Continue);
    }
    add(host, text, tag)?;
    end(host, Tag::Pending)
}

fn wait<H: MessageHost>(host: &mut H) -> Result<Outcome, H::End> {
    loop {
        let m = host.messages();
        match m.pending_keys.front() {
            Some(' ') => {
                m.pending_keys.pop_front();
                return Ok(Outcome::Continue);
            }
            Some('\u{3}') => {
                m.pending_keys.pop_front();
                host.quit_from_more()?;
                if host.messages().escape {
                    return Ok(Outcome::Escape);
                }
            }
            Some('\u{1b}') if m.escape => {
                m.pending_keys.pop_front();
                return Ok(Outcome::Escape);
            }
            _ => return Ok(Outcome::Continue),
        }
    }
}

pub fn end<H: MessageHost>(host: &mut H, tag: Tag) -> Result<Outcome, H::End> {
    let m = host.messages();
    m.tag(tag);
    if m.save {
        m.last.clone_from(&m.buffer);
        m.last_parts.clone_from(&m.parts);
    }
    if m.position != 0 {
        host.look_for_more()?;
        let column = host.messages().position as i32;
        host.screen()
            .write_wrapped(Coord::new(0, column), "--More--");
        let m = host.messages();
        m.more_points.push(m.text.len());
        m.more_esc.push(m.escape);
        if wait(host)? == Outcome::Escape {
            let m = host.messages();
            m.buffer.clear();
            m.parts.clear();
            m.position = 0;
            m.new_position = 0;
            m.row_zero = None;
            return Ok(Outcome::Escape);
        }
    }
    let m = host.messages();
    let capitalize = !m.lower;
    let mut buf = mem::take(&mut m.buffer);
    if capitalize
        && buf.as_bytes().first().is_some_and(u8::is_ascii_lowercase)
        && buf.as_bytes().get(1) != Some(&b')')
    {
        buf[..1].make_ascii_uppercase();
    }
    let cursor = host.screen().write_wrapped(Coord::default(), &buf);
    host.screen().clear_to_end(cursor);
    let row = host.screen().row(0);
    let m = host.messages();
    m.cursor = cursor;
    m.carry = None;
    let parts = mem::take(&mut m.parts);
    if buf.is_empty() {
        m.row_zero = None;
    } else {
        let start = trailing_pending(&parts);
        if start < parts.len() {
            m.carry = Some((m.records.len(), start));
        }
        let record = MessageRecord { parts, capitalize };
        m.row_zero = Some((row.trim_end().to_owned(), record.clone()));
        m.records.push(record);
        m.text.push(buf);
    }
    m.position = mem::take(&mut m.new_position);
    Ok(Outcome::Continue)
}

pub fn repeat<H: MessageHost>(host: &mut H) -> Result<Outcome, H::End> {
    let m = host.messages();
    let text = m.last.clone();
    let parts = m.last_parts.clone();
    if text.is_empty() {
        return show(host, "", Tag::Raw);
    }
    add(host, &text, Tag::Raw)?;
    let m = host.messages();
    if !parts.is_empty() && join(&parts) == text && m.parts.last().is_some_and(|p| p.text == text) {
        m.parts.pop();
        m.parts
            .extend(parts.into_iter().map(|p| Part { split: "", ..p }));
    }
    end(host, Tag::Pending)
}

/// The quit confirmation raised while consuming typeahead cannot suspend for a future chunk.
pub trait QuitHost: MessageHost {
    fn explicit_quit_command(&self) -> bool;
    fn quit_accepted(&mut self) -> Self::End;
    fn quit_declined(&mut self) -> Result<(), Self::End>;
}

pub fn quit_sync<H: QuitHost>(host: &mut H) -> Result<(), H::End> {
    if !host.explicit_quit_command() {
        host.messages().position = 0;
    }
    show(
        host,
        "really quit?",
        Tag::Structured(Record::new("quit.really")),
    )?;
    match host.messages().pending_keys.pop_front() {
        Some('y') => Err(host.quit_accepted()),
        Some('\u{3}') => {
            quit_sync(host)?;
            host.quit_declined()
        }
        _ => host.quit_declined(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Default)]
    struct Host {
        io: Messages,
        screen: Screen,
        looks: u32,
        declined: u32,
    }

    impl MessageHost for Host {
        type End = ();
        fn messages(&mut self) -> &mut Messages {
            &mut self.io
        }
        fn screen(&mut self) -> &mut Screen {
            &mut self.screen
        }
        fn look_for_more(&mut self) -> Result<(), ()> {
            self.looks += 1;
            Ok(())
        }
        fn quit_from_more(&mut self) -> Result<(), ()> {
            quit_sync(self)
        }
    }

    impl QuitHost for Host {
        fn explicit_quit_command(&self) -> bool {
            false
        }
        fn quit_accepted(&mut self) {}
        fn quit_declined(&mut self) -> Result<(), ()> {
            self.declined += 1;
            self.io.position = 0;
            self.screen.clear_to_end(Coord::default());
            Ok(())
        }
    }

    #[test]
    fn more_consumes_only_eligible_keys_in_the_same_chunk() {
        for (input, escape, result, remaining, outcome) in [
            (" X", false, vec!["Hello", "Second"], "X", Outcome::Continue),
            ("Z", false, vec!["Hello", "Second"], "Z", Outcome::Continue),
            ("\u{1b}t", true, vec!["Hello"], "t", Outcome::Escape),
            (
                "\u{3}nz",
                true,
                vec!["Hello", "Secondreally quit?"],
                "z",
                Outcome::Escape,
            ),
        ] {
            let mut host = Host::default();
            host.io.escape = escape;
            host.io.begin_chunk(input);
            show(&mut host, "hello", Tag::Raw).unwrap();
            assert_eq!(show(&mut host, "second", Tag::Raw).unwrap(), outcome);
            assert_eq!(host.io.text, result);
            assert_eq!(host.io.more_points, [1]);
            assert_eq!(host.io.more_esc, [escape]);
            assert_eq!(host.io.pending_keys.iter().collect::<String>(), remaining);
            assert_eq!(host.looks, 1);
        }
    }

    #[test]
    fn records_across_the_71_character_boundary_and_literal_recall() {
        let mut host = Host::default();
        let tag = Tag::Structured(Record::new("joined"));
        add(&mut host, &"a".repeat(69), Tag::Pending).unwrap();
        show(&mut host, "b!", tag.clone()).unwrap();
        assert_eq!(
            host.io.text,
            [format!("A{}", "a".repeat(68)), "B!".to_owned()]
        );
        assert_eq!(host.io.records[0].parts[0].split, "head");
        assert_eq!(host.io.records[1].parts[0].split, "tail");
        assert_eq!(host.io.records[0].parts[0].tag, tag);
        assert_eq!(host.io.last, "b!");
        host.io.begin_chunk("");
        show(&mut host, "a) %s", tag.clone()).unwrap();
        repeat(&mut host).unwrap();
        assert_eq!(host.io.text, ["a) %s", "a) %s"]);
        assert_eq!(host.io.records[0].parts, host.io.records[1].parts);
        host.screen.put(Coord::default(), 'A', false);
        assert!(host.io.row_record(&host.screen).is_none());
    }
}
