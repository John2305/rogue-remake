//! Reconcile glyphs in fixed screen order and apply observations in command order.
use super::*;

fn clear_sight(v: &PublicView, w: &World, p: Pos) -> bool {
    seen(&v.visible, p)
        && w.me.blind != Some(true)
        && w.me.halluc != Some(true)
        && !v.standout.contains(&p)
        && !w.map.halu_dirty.contains(&idx(p))
        && !w.map.items.contains_key(&idx(p))
        && v.waiting.kind == "command"
        && (p.0 > 1
            || !v.row0_record.as_ref().is_some_and(|row| {
                row.parts
                    .iter()
                    .map(|part| part.text.chars().count())
                    .sum::<usize>()
                    > idx(p)
            }))
}

impl MonTrack {
    // A remembered letter on a square we have just left is not evidence
    // that a monster has been sleeping there. A new glyph can also be a
    // hallucination or a replacement. Avoid a positive wake assertion.
    fn remember_steps(&mut self, w: &World, magic: bool) {
        if !w.amulet && w.depth < 13 {
            self.footprints.clear();
            return;
        }
        if magic {
            self.footprints.clear();
        }
        self.footprints
            .retain(|(t, _)| (1..=2).contains(&(w.turn - *t)));
        self.footprints.push((w.turn, w.me.pos));
    }

    pub fn update(&mut self, v: &PublicView, acc: &Acc, w: &mut World) {
        if self.next_id == 0 {
            self.next_id = 1;
        }
        let recs = msg_recs(&acc.message_records);
        let ids: Vec<_> = recs.iter().map(|r| r.id).collect();
        let turn = w.turn;
        let dt = (turn - self.turn).max(1);
        self.turn = turn;
        let depth = w.depth;
        let halluc = w.me.halluc == Some(true);
        let hero = w.me.pos;
        let magic = self.last_cmd.contains(['r', 'z'])
            || ids
                .iter()
                .any(|id| id.starts_with("scr.") || id.starts_with("zap."));
        self.remember_steps(w, magic);
        self.gold_seen.extend(
            w.map
                .items
                .iter()
                .filter(|(_, c)| **c == '*')
                .map(|(&j, _)| j),
        );
        let mut obs = Vec::new();
        for y in 1..23 {
            for (x, &c) in v.screen[y].iter().enumerate() {
                if c.is_ascii_uppercase() {
                    obs.push(((y as i32, x as i32), c));
                }
            }
        }
        let d = self.cmd_dir();
        let prev = self.prev_pos.unwrap_or(hero);
        let thrown = self
            .keys
            .iter()
            .any(|(key, wait)| wait == "command" && matches!(key.as_str(), "t" | "z"));
        let zap = (self.last_cmd == "z").then(|| self.cmd_item()).flatten();
        let target = d.and_then(|dir| {
            if thrown {
                self.line_target(prev, dir, 8)
            } else {
                self.tracks
                    .values()
                    .find(|t| t.lost_at.is_none() && t.pos == (prev.0 + dir.0, prev.1 + dir.1))
                    .map(|t| t.id)
            }
        });
        let replacement = zap.and_then(|_| self.replacement(v, acc, w));
        let mut fresh_at = None;
        if let Some(id) = replacement {
            self.tracks.remove(&id);
            if let Some((dy, dx)) = d
                && let Some(&(p, c)) = obs.iter().find(|(p, _)| *p == (prev.0 + dy, prev.1 + dx))
            {
                // The redraw interrupts continuity even when an earlier
                // contact had this letter here. A neighbouring monster of
                // the same type may still be on screen in its own right.
                fresh_at = Some(p);
                self.tracks
                    .retain(|_, t| t.lost_at.is_none() || t.pos != p || t.letter != c);
            }
        } else if let Some(id) = target {
            for r in &recs {
                if matches!(r.id, "hit" | "thunk") && no_arg(r, "er") && !ids.contains(&"defeated")
                {
                    let dmg = self.damage(r.id == "thunk" || thrown);
                    let t = self.tracks.get_mut(&id).unwrap();
                    t.hp = sub_damage(&t.hp, &dmg);
                    t.hp_q = None;
                }
                let t = self.tracks.get_mut(&id).unwrap();
                if matches!(r.id, "hit" | "miss" | "thunk" | "bounce") && no_arg(r, "er") {
                    t.held = Some(false);
                    t.awake = Some(true);
                    t.still = turn;
                }
                if r.id == "fight.confused" {
                    t.conf_until = Some(turn + 20);
                }
            }
            if ids.contains(&"defeated") {
                self.tracks.remove(&id);
            }
        }
        let mut pairs = Vec::new();
        for t in self
            .tracks
            .values()
            .filter(|t| t.lost_at.is_none_or(|past| turn - past <= RELINK))
        {
            let elapsed = t.lost_at.map_or(dt, |past| dt.max(turn - past));
            let reach = self.speed(t, depth) * elapsed;
            for (n, &(p, c)) in obs.iter().enumerate() {
                if fresh_at == Some(p) {
                    continue;
                }
                if !halluc && c != t.letter {
                    continue;
                }
                let dd = chebyshev(p, t.pos);
                if dd <= reach {
                    pairs.push((dd, t.id, n));
                }
            }
        }
        pairs.sort();
        let mut nt = BTreeMap::new();
        let mut no = vec![0; obs.len()];
        let mut matched = BTreeMap::new();
        let mut taken = vec![false; obs.len()];
        let mut updates = Vec::new();
        for (_, id, n) in pairs {
            *nt.entry(id).or_insert(0) += 1;
            no[n] += 1;
            if !matched.contains_key(&id) && !taken[n] {
                matched.insert(id, n);
                taken[n] = true;
                updates.push((id, n));
            }
        }
        let mut names = BTreeSet::new();
        let mut blows: BTreeMap<String, i32> = BTreeMap::new();
        let mut unseen = 0;
        for r in &recs {
            if matches!(r.id, "hit" | "miss")
                && no_arg(r, "ee")
                && let Some(er) = sub(r, "er")
            {
                if is_unseen(er) {
                    unseen += 1;
                } else if let Some(n) = mon_name(Some(er)) {
                    names.insert(n.to_owned());
                    *blows.entry(n.to_owned()).or_default() += 1;
                }
            }
        }
        for (id, n) in updates {
            let t = self.tracks.get_mut(&id).unwrap();
            let (p, c) = obs[n];
            let ambiguous = nt[&id] > 1 || no[n] > 1;
            let moved = p != t.pos;
            if ambiguous {
                t.held = Some(false);
                t.slowed = Some(false);
                t.cancelled = Some(false);
                if depth < 30 {
                    t.hasted = Some(false);
                }
            } else if moved && t.held == Some(true) {
                t.held = Some(false);
            }
            t.on_screen = true;
            let relinked = t.lost_at.is_some();
            let reconsider = if w.amulet || depth >= k::AMULETLEVEL {
                true
            } else {
                depth >= 13
            };
            if relinked {
                if !moved && reconsider && t.still != turn {
                    // The same glyph at the same position need not be the
                    // same creature. Time spent missing is not stillness.
                    if !ambiguous && !halluc && t.letter == c && !t.hit_me && seen(&v.visible, p) {
                        if t.last + 2 == turn {
                            push_value(&mut w.extra, "reseen_square", id.into());
                        } else if (3..=16).contains(&(turn - t.last)) {
                            push_value(&mut w.extra, "revisited_edge", id.into());
                        }
                    }
                    t.still = turn;
                }
                t.lost_at = None;
                t.awake = None;
                t.held = Some(false);
                t.slowed = Some(false);
                t.cancelled = Some(false);
                if depth < 30 {
                    t.hasted = Some(false);
                }
            }
            if !halluc {
                t.letter = c;
            }
            let distance = chebyshev(p, hero);
            if moved {
                t.still = turn;
                let old = self
                    .prev_screen
                    .get(p.0 as usize)
                    .and_then(|r| r.get(p.1 as usize))
                    .copied()
                    .unwrap_or(' ');
                let empty = seen(&self.prev_vis, p) && old != ' ' && !old.is_ascii_uppercase();
                let item = w.map.items.contains_key(&idx(p));
                if !ambiguous && t.held != Some(true) && empty && !relinked {
                    t.awake = (!item).then_some(true);
                    if t.awake == Some(true)
                        && t.letter == 'O'
                        && (self.gold_seen.contains(&idx(p))
                            || t.dist.is_none_or(|prev| distance >= prev))
                    {
                        t.awake = None;
                    }
                } else if t.awake == Some(false) && reconsider {
                    // Either the old contact moved or we've linked another
                    // creature. Neither interpretation preserves stillness.
                    t.awake = None;
                } else if t.awake == Some(false)
                    && c == 'A'
                    && !w.amulet
                    && (8..=12).contains(&depth)
                    && !thrown
                    && !ambiguous
                    && !relinked
                    && t.held != Some(true)
                    && hero == prev
                    && distance == 1
                    && ids.contains(&"defeated")
                    && d == Some((p.0 - hero.0, p.1 - hero.1))
                    && w.me.confused != Some(true)
                    && clear_sight(v, w, p)
                    && seen(&self.prev_vis, p)
                    && old.is_ascii_uppercase()
                    && old != 'A'
                {
                    // A just took the place of a defeated neighbour. The
                    // occupied square defeats the usual empty-cell test,
                    // but the old stillness cannot justify dressing here.
                    t.awake = None;
                } else if t.awake == Some(true) {
                    t.awake = None;
                }
                t.away = if t.dist.is_some_and(|prev| distance > prev) && t.letter != 'B' {
                    t.away + 1
                } else {
                    0
                };
                t.dist = Some(distance);
                if t.letter == 'I' && t.awake == Some(true) && !ambiguous && !relinked {
                    self.ice_sites.remove(&t.pos);
                }
                t.pos = p;
            } else {
                t.dist = Some(distance);
                if t.letter == 'O' && t.awake == Some(true) && !halluc {
                    t.awake = None;
                }
            }
            t.last = turn;
        }
        let mut fresh = BTreeSet::new();
        for (n, &(p, c)) in obs.iter().enumerate() {
            if taken[n] {
                continue;
            }
            let kind = if halluc { typical(depth) } else { c };
            let id = self.next_id;
            self.next_id += 1;
            let mut t = Track::new(id, c, p, turn, stats(kind, depth).lvl);
            t.hasted = Some(depth >= 30);
            t.dist = Some(chebyshev(p, hero));
            // A previous, unresolved ray says nothing about the distinct
            // contact just redrawn by this one. Leave its state uncertain.
            let redrawn =
                replacement.is_some() && d.is_some_and(|(dy, dx)| p == (prev.0 + dy, prev.1 + dx));
            if !redrawn && self.pending_poly.is_some_and(|(_, past)| turn - past <= 2) {
                t.awake = Some(false);
            }
            fresh.insert(id);
            self.tracks.insert(id, t);
        }
        self.pending_poly = None;
        self.tracks.retain(|id, t| {
            if matched.contains_key(id) || fresh.contains(id) || t.lost_at.is_some() {
                return t.lost_at.is_none_or(|past| turn - past <= RELINK);
            }
            t.on_screen = false;
            let visible = seen(&v.visible, t.pos);
            if t.awake == Some(false) && !visible {
                return true;
            }
            if t.awake == Some(false) && visible {
                t.awake = Some(true);
            }
            t.lost_at = Some(turn);
            true
        });
        let mut adjacent = BTreeMap::new();
        for t in self
            .tracks
            .values()
            .filter(|t| t.on_screen && chebyshev(t.pos, hero) <= 1)
        {
            *adjacent.entry(t.letter).or_insert(0) += 1;
        }
        // While hallucinating the name in a blow is made up, but only a creature the hero can see
        // gets a name. Someone beside him is awake: do not take it for a sleeper because it stands
        // still and fights.
        let blow = w.walks_to_heal && halluc && !names.is_empty();
        for t in self
            .tracks
            .values_mut()
            .filter(|t| t.on_screen && t.lost_at.is_none())
        {
            let near = chebyshev(t.pos, hero) <= 1;
            if near && blow {
                t.awake = Some(true);
                t.hit_me = true;
                t.still = turn;
            }
            if near
                && names.contains(k::monster_name(&t.letter.to_string()))
                && adjacent.get(&t.letter) == Some(&1)
                && !halluc
            {
                t.awake = Some(true);
                t.hit_me = true;
                t.still = turn;
            }
            // Two of a kind at his side: each sends one message a turn (fight.c, attack). As many
            // as there are creatures come from all of them. With fewer nobody can tell who struck,
            // but none of them may pass for a sleeper because it kept its place.
            let same = adjacent.get(&t.letter).copied().unwrap_or(0);
            if near
                && w.walks_to_heal
                && !halluc
                && same > 1
                && let Some(&n) = blows.get(k::monster_name(&t.letter.to_string()))
            {
                if n >= same && acc.turns == 1 {
                    t.awake = Some(true);
                    t.hit_me = true;
                } else if t.awake == Some(false) {
                    t.awake = None;
                }
                t.still = turn;
            }
            if t.letter == 'M' && near && t.awake == Some(true) {
                t.gazed = Some(true);
            }
        }
        if ids.contains(&"gaze") {
            let mut ms = self
                .tracks
                .values_mut()
                .filter(|t| t.on_screen && t.letter == 'M');
            if let Some(t) = ms.next()
                && ms.next().is_none()
            {
                t.gazed = Some(true);
                t.awake = Some(true);
            }
        }
        if let Some(r) = recs.iter().find(|r| r.id == "scr.hold") {
            self.hold(w, v, r);
            // The message doesn't identify a frozen monster. A stationary
            // neighbour may also have been asleep before the scroll. Avoid
            // provoking it without assigning a confirmed hold to the track.
            if depth >= 17
                && self.last_cmd == "r"
                && acc.turns == 1
                && prev == hero
                && w.me.confused != Some(true)
                && self
                    .me_prev
                    .as_ref()
                    .is_some_and(|m| ![m.blind, m.halluc, m.confused].contains(&Some(true)))
                && !ids
                    .iter()
                    .any(|id| matches!(*id, "hit" | "miss" | "gaze" | "defeated"))
            {
                for t in self.tracks.values_mut() {
                    let p = t.pos;
                    if t.on_screen
                        && t.lost_at.is_none()
                        && t.awake.is_none()
                        && t.held != Some(true)
                        && !fresh.contains(&t.id)
                        && chebyshev(p, hero) == 1
                        && clear_sight(v, w, p)
                        && seen(&self.prev_vis, p)
                        && self
                            .prev_screen
                            .get(p.0 as usize)
                            .and_then(|row| row.get(p.1 as usize))
                            == Some(&t.letter)
                    {
                        t.awake = Some(false);
                    }
                }
            }
        }
        if replacement.is_none()
            && let (Some(letter), Some(d)) = (zap, d)
        {
            // A contact shot can change bare floor into a visible letter.
            // A lookup along the ray now would erase that new observation.
            // No old identity, sleep state or successful spell is inferred.
            let p = (prev.0 + d.0, prev.1 + d.1);
            let redrawn = w.depth >= 17
                && w.me.pos == prev
                && acc.turns == 1
                && self
                    .me_prev
                    .as_ref()
                    .is_some_and(|m| ![m.blind, m.halluc, m.confused].contains(&Some(true)))
                && self.pack_prev.iter().any(|i| {
                    i.letter == letter
                        && i.cls == '/'
                        && i.which == Some(k::WS_POLYMORPH)
                        && i.known == Some(true)
                })
                && !ids
                    .iter()
                    .any(|id| matches!(*id, "zap.bad" | "zap.nothing" | "defeated"))
                && (1..=22).contains(&p.0)
                && (0..80).contains(&p.1)
                && seen(&self.prev_vis, p)
                && clear_sight(v, w, p)
                && self
                    .prev_screen
                    .get(p.0 as usize)
                    .and_then(|r| r.get(p.1 as usize))
                    .is_some_and(|&c| matches!(c, ' ' | '.' | '#' | '+' | '%' | '^'))
                && obs
                    .iter()
                    .any(|&(cell, c)| cell == p && c.is_ascii_uppercase());
            if !redrawn {
                self.wand(w, &ids, prev, d, letter, None, &matched, &nt, &no);
            }
        }
        for t in self
            .tracks
            .values_mut()
            .filter(|t| t.lost_at.is_none() && t.on_screen)
        {
            if t.letter == 'F' {
                t.awake = t.hit_me.then_some(true);
                continue;
            }
            if !seen(&v.visible, t.pos) {
                if t.awake != Some(true) || turn - t.still >= ASLEEP_AFTER {
                    if t.held != Some(true) && self.footprints.iter().any(|(_, p)| *p == t.pos) {
                        t.awake = None;
                    } else {
                        t.awake = Some(false);
                    }
                }
            } else if turn - t.still >= ASLEEP_AFTER {
                t.awake = Some(false);
            }
        }
        // A blow from "something" cannot come from a visible sleeper next to the hero.
        let near = self.tracks.values().any(|t| {
            t.on_screen
                && t.lost_at.is_none()
                && chebyshev(t.pos, hero) <= 1
                && !(w.walks_to_heal && t.awake == Some(false))
        });
        if unseen > 0 {
            if !near {
                self.unseen_hits.extend(std::iter::repeat_n(turn, unseen));
            }
        }
        self.unseen_hits.retain(|past| turn - past <= UNSEEN_KEEP);
        for r in recs.iter().filter(|r| {
            matches!(
                r.id,
                "bolt.hit" | "bolt.byyou" | "bolt.miss" | "bolt.miss.t"
            )
        }) {
            let flame = arg_text(r, "name") == Some("flame")
                || no_arg(r, "name")
                || sub(r, "name").and_then(|s| arg_text(s, "s")) == Some("flame");
            if flame && !self.tracks.values().any(|t| t.on_screen && t.letter == 'D') {
                self.flame_at = Some(turn);
            }
        }
        self.prev_pos = Some(hero);
        self.prev_vis.clone_from(&v.visible);
        self.prev_screen.clone_from(&v.screen);
        self.publish(w, v, &recs);
        if w.depth >= 13 {
            self.filter_contradictions(w, v);
        }
    }

    /// Keep lost tracks for later association, but do not insist on a
    /// second opponent where the screen contradicts that *position*.
    fn filter_contradictions(&self, w: &mut World, v: &PublicView) {
        if w.me.held == Some(true)
            || w.me.confused == Some(true)
            || self.unseen_hits.last().is_some_and(|&t| w.turn - t <= 1)
        {
            return;
        }
        for t in self.tracks.values().filter(|t| {
            t.lost_at.is_some_and(|u| w.turn - u <= LOST_KEEP) && !matches!(t.letter, 'P' | 'X')
        }) {
            let p = t.pos;
            if !clear_sight(v, w, p) || chebyshev(p, w.me.pos) > 1 {
                continue;
            }
            let c = v.screen[p.0 as usize][p.1 as usize];
            if c.is_ascii_uppercase()
                && w.monsters
                    .iter()
                    .any(|m| m.visible && m.pos == p && m.letter == c)
            {
                w.monsters.retain(|m| m.ident != t.id);
            }
        }
    }
}
