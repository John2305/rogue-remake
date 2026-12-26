//! What in the pack could save the hero from this monster, the best tool first.
use crate::ai::{
    knowledge as k,
    model::{Mon, World},
};
pub fn out_for(w: &World, m: &Mon) -> Vec<&'static str> {
    let wand = |k| {
        w.pack.iter().any(|i| {
            i.cls == '/' && i.which == Some(k) && i.arm.is_none_or(|c| c > 0) && i.count > 0
        })
    };
    let scroll = |k| {
        w.pack
            .iter()
            .any(|i| i.cls == '?' && i.which == Some(k) && i.count > 0)
    };
    let kind = m.kind.unwrap_or(m.letter);
    let mut out = Vec::new();
    if wand(k::WS_POLYMORPH) {
        out.push("wand.poly");
    }
    if wand(k::WS_TELAWAY) {
        out.push("wand.away");
    }
    if scroll(k::S_HOLD) {
        out.push("scroll.hold");
    }
    if m.cancelled != Some(true) && (kind == 'D' || kind == 'M' && m.gazed != Some(true)) {
        if wand(k::WS_CANCEL) {
            out.push("wand.cancel");
        }
        return out;
    }
    if scroll(k::S_SCARE) {
        out.push("scroll.scare");
    }
    if wand(k::WS_SLOW_M) {
        out.push("wand.slow");
    }
    if kind == 'G' {
        return out;
    }
    if scroll(k::S_TELEP) {
        out.push("scroll.teleport");
    }
    if scroll(k::S_CONFUSE) {
        out.push("scroll.confuse");
    }
    if wand(k::WS_DRAIN) && w.me.hp >= 2 && f64::from(w.me.hp / 2) >= m.hp.hi {
        out.push("wand.drain");
    }
    out
}
