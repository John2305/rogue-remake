//! Reconsider one public control action just before an exploratory retreat
//! or the losing swing left by the last rescue check.
use super::*;

fn clear(w: &World) -> bool {
    let m = &w.me;
    (w.depth >= 13 || w.amulet)
        && m.hp > 0
        && m.hunger != "Faint"
        && m.frozen.unwrap_or(0) <= 0
        && ![m.blind, m.halluc, m.confused, m.held, m.hasted].contains(&Some(true))
}

fn pressing(w: &World, m: &Mon) -> bool {
    m.visible
        && !m.disguised
        && m.awake != Some(false)
        && m.held != Some(true)
        && m.slowed != Some(true)
        && m.confused != Some(true)
        && m.targets_me != Some(false)
        && nav::chebyshev(w.me.pos, m.pos) == 1
        && !matches!(m.kind, None | Some('A' | 'F' | 'I' | 'L' | 'N'))
}

fn usable(w: &World, t: &Tool, m: &Mon) -> bool {
    t.item.cls == '/'
        && t.item.count > 0
        && t.item.known == Some(true)
        && t.item.arm.is_none_or(|n| n > 0)
        && t.target == Some(m.ident)
        && t.dir.is_some()
        && t.dir == nav::dir_key(w.me.pos, m.pos)
}

/// A one-use comparison can give both actions essentially zero if
/// the second opponent still wins every simulated melee. Use a
/// second decision next turn, without promising that it will be safe.
pub(super) fn surrounded(w: &World, order: &[&Mon], tools: &[Tool]) -> Option<usize> {
    if !clear(w) || order.iter().filter(|m| pressing(w, m)).take(2).count() < 2 {
        return None;
    }
    tools
        .iter()
        .enumerate()
        .filter(|(_, t)| matches!(t.name.as_str(), "wand.away" | "wand.poly"))
        .filter(|(_, t)| order.iter().any(|m| pressing(w, m) && usable(w, t, m)))
        .min_by(|(_, a), (_, b)| {
            a.tier
                .cmp(&b.tier)
                .then_with(|| b.p1.total_cmp(&a.p1))
                .then_with(|| b.item.arm.cmp(&a.item.arm))
                .then_with(|| a.item.letter.cmp(&b.item.letter))
        })
        .map(|(i, _)| i)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pair() -> (World, Mon, Mon) {
        let mut w = World {
            depth: 18,
            ..World::default()
        };
        w.me.pos = (16, 64);
        w.me.hp = 50;
        w.me.max_hp = 50;
        let a = Mon {
            ident: 1,
            visible: true,
            kind: Some('U'),
            letter: 'U',
            pos: (15, 64),
            ..Default::default()
        };
        let b = Mon {
            ident: 2,
            pos: (17, 64),
            ..a.clone()
        };
        (w, a, b)
    }

    #[test]
    fn last_resort_requires_two_current_contacts_and_a_matching_ray() {
        let (w, a, mut b) = pair();
        let wand = PackItem {
            letter: 'h',
            which: Some(k::WS_POLYMORPH),
            known: Some(true),
            arm: Some(6),
            count: 1,
            cls: '/',
            ..Default::default()
        };
        let mut shot = Tool::new("wand.poly", 3, 0., &wand, "zap.poly");
        shot.dir = Some('k');
        shot.target = Some(1);
        let test = |x: &Mon, t: &Tool| surrounded(&w, &[&a, x], std::slice::from_ref(t));
        assert_eq!(test(&b, &shot), Some(0));
        b.visible = false;
        assert_eq!(test(&b, &shot), None);
        b.visible = true;
        shot.dir = Some('j');
        assert_eq!(test(&b, &shot), None);
        shot.dir = Some('k');
        shot.item.arm = Some(0);
        assert_eq!(test(&b, &shot), None);
        shot.item.arm = None;
        shot.item.known = None;
        assert_eq!(test(&b, &shot), None);
    }
}
