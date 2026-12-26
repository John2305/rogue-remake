//! A possible alternating rhythm after a zap or an unanswered blow. This is a
//! short-lived combat hypothesis. It never identifies the wand or sets a
//! status on the tracked monster.
use super::*;

#[derive(Clone)]
pub(super) struct Beat {
    start: i32,
    last: i32,
    depth: i32,
    hero: Pos,
    pos: Pos,
    track: i32,
    kind: char,
    hp: i32,
    sidestep: bool,
}

fn opponent(w: &World, extended: bool, home: bool) -> Option<&Mon> {
    let m = Reply::target_in(w, home)?;
    // A griffin can cover more ground than a walker. Only continue the
    // experiment when the expected one-step reply is actually observed.
    // This makes no claim about speed based on a gap in the track.
    let griffin = extended && glyph(m) == 'G';
    if !griffin && (!matches!(glyph(m), 'T' | 'U' | 'J' | 'W' | 'V' | 'Y' | 'X') || m.flies())
        || [m.hasted, m.held, m.confused].contains(&Some(true))
        || m.slowed == Some(true) && (!extended || m.acts_next.is_some())
        || [w.me.hasted, w.me.held, w.me.can_confuse].contains(&Some(true))
        || w.me.stuck_trap.unwrap_or(0) > 0
        || w.me.hunger == "Faint"
        || w.monsters.iter().any(|x| {
            x.ident != m.ident && x.awake != Some(false) && nav::chebyshev(w.me.pos, x.pos) <= 3
        })
    {
        return None;
    }
    Some(m)
}

impl Beat {
    fn age(&self, w: &World, m: &Mon) -> Option<i32> {
        let age = w.turn - self.start;
        if w.depth != self.depth
            || w.turn != self.last + 1
            || !(1..=16).contains(&age)
            || self.hero != w.me.pos
            || m.ident != self.track
            || glyph(m) != self.kind
            || age > 1 && w.me.hp < self.hp
        {
            return None;
        }
        if self.sidestep {
            // A turn around the opponent replaced a swing. There must
            // be no reply and the opponent must still be in place.
            if !w.events.is_empty() || age % 2 != 0 || self.pos != m.pos {
                return None;
            }
        } else if age == 1 || age % 2 == 0 {
            // Exactly one combat message after the zap, then exactly one
            // after each swing. A second message may be an enemy reply.
            if m.pos != self.pos
                || w.events.len() != 1
                || !matches!(w.events[0].as_str(), "hit" | "miss")
            {
                return None;
            }
        } else if !w.events.is_empty() || m.pos == self.pos {
            // A silent follow after stepping out of reach.
            return None;
        }
        Some(age)
    }

    fn after(
        w: &World,
        intent: &Intent,
        previous: Option<Self>,
        extended: bool,
        sync: bool,
        home: bool,
    ) -> Option<Self> {
        let m = opponent(w, extended, home)?;
        let toward = nav::dir_key(w.me.pos, m.pos)?;
        let mut sidestep = false;
        let (start, hero) = match *intent {
            Intent::Zap {
                dir,
                letter,
                target,
            } if !sync
                && dir == toward
                && (target == Some(m.ident) || extended && target.is_none())
                && w.pack.iter().any(|i| {
                    i.letter == letter
                        && i.cls == '/'
                        && (i.which.is_none() || extended && i.which == Some(k::WS_SLOW_M))
                }) =>
            {
                (w.turn, w.me.pos)
            }
            Intent::Attack {
                dir,
                target: Some(id),
            } if dir == toward && id == m.ident => {
                if sync {
                    // Start at the swing phase. Only the next observation can
                    // tell us whether this swing went unanswered.
                    (w.turn - 1, w.me.pos)
                } else {
                    let prev = previous?;
                    (prev.age(w, m)? % 2 == 1).then_some((prev.start, w.me.pos))?
                }
            }
            Intent::Step(dir) => {
                let prev = previous?;
                let pos = nav::step(w.me.pos, dir)?;
                if prev.age(w, m)? % 2 == 0 {
                    if nav::chebyshev(pos, m.pos) != 2
                        && !(sync && Strategy::turn_in_passage(w, m.pos, w.me.pos, pos))
                    {
                        return None;
                    }
                } else if sync
                    && nav::can_step(w.map.nav(), pos, m.pos)
                    && w.depth >= 17
                    && !w.amulet
                    && w.depth < k::AMULETLEVEL
                {
                    sidestep = true;
                } else {
                    return None;
                }
                (prev.start, pos)
            }
            _ => return None,
        };
        Some(Self {
            start,
            last: w.turn,
            depth: w.depth,
            hero,
            pos: m.pos,
            track: m.ident,
            kind: glyph(m),
            hp: w.me.hp,
            sidestep,
        })
    }
}

impl Strategy {
    fn downhill(w: &World) -> bool {
        !w.amulet
            && (17..k::AMULETLEVEL).contains(&w.depth)
            && w.me.frozen.unwrap_or(0) <= 0
            && w.me.hp > 0
            && w.stairs != Some(w.me.pos)
    }

    fn read_slow_reply(&self, w: &World) -> bool {
        Self::downhill(w)
    }

    // An unidentified stick may have slowed the opponent. Using that stick
    // again on the next turn can reset the phase. Try an ordinary blow
    // instead of that exact repeat. No item type or status is assigned.
    pub(in crate::ai::strategy) fn swing_probe(
        &mut self,
        w: &World,
        d: &Decision,
    ) -> Option<Decision> {
        let Intent::Zap {
            dir,
            letter,
            target,
        } = d.intent
        else {
            return None;
        };
        if d.thought.id != "gamble.zap"
            || !(w.amulet || w.depth >= k::AMULETLEVEL)
            || Self::bow_in_hand(w)
            || w.me.frozen.unwrap_or(0) > 0
            || w.me.hp <= 0
            || !w.extra.get("last_zap")?.as_str()?.chars().eq([letter])
            || !w.pack.iter().any(|o| {
                o.cls == '/'
                    && o.letter == letter
                    && o.which.is_none()
                    && o.arm.is_none_or(|n| n > 0)
            })
        {
            return None;
        }
        let m = opponent(w, true, true)?;
        if target.is_some_and(|id| id != m.ident)
            || nav::dir_key(w.me.pos, m.pos) != Some(dir)
            || !nav::can_step(w.map.nav(), w.me.pos, m.pos)
            || self.items.trial.beat.as_ref()?.age(w, m)? != 1
        {
            return None;
        }
        Some(dec(
            Intent::Attack {
                dir,
                target: Some(m.ident),
            },
            th!("hitrun.maybe_hit", "m"=>m.kind),
            Goal::numbered("mon", m.ident),
            false,
            "fight",
            None,
        ))
    }

    pub(in crate::ai::strategy) fn note_beat(&mut self, w: &World, intent: &Intent) {
        let reply = self.read_slow_reply(w);
        let early = reply
            && matches!(intent, Intent::Zap { letter, target, .. } if w.pack.iter().any(|i| {
                i.letter == *letter && i.cls == '/' && i.arm.is_none_or(|n| n > 0)
                    && (reply && i.which == Some(k::WS_SLOW_M)
                            && target.is_some())
            }));
        let probe = early
            || (w.amulet || w.depth >= k::AMULETLEVEL)
                && matches!(intent, Intent::Zap { letter, .. } if w.pack.iter()
                .any(|i| i.cls == '/' && i.which.is_none() && i.letter == *letter));
        let state = &mut self.items.trial.beat;
        let start = matches!(intent, Intent::Attack { .. });
        if state.is_some() || start || probe {
            *state = Beat::after(w, intent, state.take(), true, !probe, true);
        }
    }

    pub(in crate::ai::strategy) fn apparent_turn(&self, w: &World, m: &Mon) -> Option<bool> {
        let beat = self.items.trial.beat.as_ref()?;
        if opponent(w, true, true)?.ident != m.ident {
            return None;
        }
        let age = beat.age(w, m)?;
        // One unambiguous reply to our identified slow is enough to
        // attempt the first swing. Normal rhythm checks take over next.
        if age == 1
            && self.read_slow_reply(w)
            && self.slow_at.get(&m.ident) == Some(&beat.start)
            && !Self::bow_in_hand(w)
            && nav::can_step(w.map.nav(), w.me.pos, m.pos)
        {
            return Some(false);
        }
        (age >= 2).then_some(age % 2 == 0)
    }
}
