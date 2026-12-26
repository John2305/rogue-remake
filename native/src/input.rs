//! Suspends a native command at the same readchar boundary as the reference game.

use std::cell::RefCell;
use std::future::{Future, poll_fn};
use std::pin::Pin;
use std::rc::Rc;
use std::task::{Context, Poll, Waker};

mod request;
pub use request::{ItemFilter, Request};

#[derive(Default)]
struct PortState {
    waiting: Option<Request>,
    key: Option<char>,
}

#[derive(Clone, Default)]
pub struct InputPort(Rc<RefCell<PortState>>);

impl InputPort {
    pub async fn read(&self, request: Request) -> char {
        let mut request = Some(request);
        poll_fn(|_| {
            let mut port = self.0.borrow_mut();
            if let Some(key) = port.key.take() {
                port.waiting = None;
                Poll::Ready(key)
            } else {
                if let Some(r) = request.take() {
                    port.waiting = Some(r);
                }
                Poll::Pending
            }
        })
        .await
    }

    pub fn waiting(&self) -> Option<Request> {
        self.0.borrow().waiting.clone()
    }

    pub fn provide(&self, key: char) -> Request {
        let mut port = self.0.borrow_mut();
        assert!(port.key.is_none());
        let previous = port.waiting.take().expect("a key must answer a request");
        port.key = Some(key);
        previous
    }
}

/// There is a single driver. Only a key delivered by that driver can wake a read.
pub fn poll_command<F: Future + ?Sized>(future: Pin<&mut F>) -> Poll<F::Output> {
    future.poll(&mut Context::from_waker(Waker::noop()))
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum EditResult {
    Continue,
    Accept,
    Cancel,
    Previous,
}

#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct LineEditor {
    pub text: String,
    widths: Vec<u8>,
    width: u8,
}

impl LineEditor {
    /// The binding supplies CPython's isprintable and east_asian_width for non-ASCII input.
    pub fn key(
        &mut self,
        ch: char,
        unicode: bool,
        printable: bool,
        wide: bool,
        option: bool,
    ) -> EditResult {
        match ch {
            '\r' | '\n' => return EditResult::Accept,
            '\u{1b}' => return EditResult::Cancel,
            '\u{8}' | '\u{7f}' => {
                if let Some(width) = self.widths.pop() {
                    self.text.pop();
                    self.width -= width;
                }
            }
            '\u{15}' => {
                self.text.clear();
                self.widths.clear();
                self.width = 0;
            }
            '-' if self.text.is_empty() && option => return EditResult::Previous,
            '~' if self.text.is_empty() => {}
            _ => {
                let width = if wide { 2 } else { 1 };
                if self.width + width <= 50
                    && ((' '..='~').contains(&ch) || (!ch.is_ascii() && unicode && printable))
                {
                    self.text.push(ch);
                    self.widths.push(width);
                    self.width += width;
                }
            }
        }
        EditResult::Continue
    }

    pub fn value<'a>(&'a self, previous: &'a str) -> &'a str {
        if self.text.is_empty() {
            previous
        } else {
            &self.text
        }
    }
}

/// CPython's recursive unctrl spends one frame per high bit group plus the
/// active command/generator frames. Keep the actual encoding native; a rare
/// non-ASCII command must also respect setrecursionlimit and the caller's stack.
pub fn command_unctrl(ch: char, command_frames: u32) -> Result<String, crate::world::Stop> {
    if !ch.is_ascii() {
        use pyo3::prelude::*;
        Python::attach(|py| -> PyResult<()> {
            py.import("native._input")?
                .call_method1("check_depth", (ch as u32 / 128 + command_frames,))?;
            Ok(())
        })
        .map_err(|err| {
            Python::attach(|py| {
                let msg = err
                    .value(py)
                    .str()
                    .map_or_else(|_| err.to_string(), |s| s.to_string());
                crate::world::Stop::RecursionError(msg)
            })
        })?;
    }
    Ok(unctrl(ch))
}

pub fn unctrl(ch: char) -> String {
    let code = ch as u32;
    let mut s = "M-".repeat((code / 128) as usize);
    match (code % 128) as u8 {
        n @ 0..=31 => {
            s.push('^');
            s.push((n + 64) as char);
        }
        127 => s.push_str("^?"),
        n => s.push(n as char),
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nested_reads_suspend_and_resume_at_distinct_requests() {
        async fn direction(p: &InputPort) -> char {
            p.read(Request::new("direction", "Which direction?".into()))
                .await
        }
        let port = InputPort::default();
        let mut command = Box::pin(async {
            let command = port.read(Request::new("command", String::new())).await;
            (command, direction(&port).await)
        });
        assert!(poll_command(command.as_mut()).is_pending());
        assert_eq!(port.waiting().unwrap().kind, "command");
        port.provide('t');
        assert!(poll_command(command.as_mut()).is_pending());
        assert_eq!(port.waiting().unwrap().kind, "direction");
        port.provide('\u{1b}');
        assert_eq!(poll_command(command.as_mut()), Poll::Ready(('t', '\u{1b}')));
        assert!(port.waiting().is_none());
    }

    #[test]
    fn input_width_and_cancelled_text_match_get_str() {
        let mut s = LineEditor::default();
        for c in "~汉".chars() {
            s.key(c, true, true, !c.is_ascii(), true);
        }
        for _ in 0..49 {
            s.key('a', true, true, false, true);
        }
        assert_eq!(s.text.chars().count(), 49);
        s.key('\u{7f}', true, false, false, true);
        assert_eq!(
            s.key('\u{1b}', true, false, false, true),
            EditResult::Cancel
        );
        assert!(s.value("old").starts_with('汉'));
        s.key('\u{15}', true, false, false, true);
        assert_eq!(s.key('-', true, true, false, true), EditResult::Previous);
        assert_eq!(s.value("old"), "old");
        s.key('汉', false, true, true, false);
        assert!(s.text.is_empty());
    }
}
