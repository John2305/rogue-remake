//! Which tool to use: the best chance, but the strong tools are saved while weaker ones will do.
use super::*;

fn pick<'a>(
    tools: impl Iterator<Item = (usize, &'a Tool)>,
    p0: f64,
    gain: f64,
    slack: f64,
) -> Option<usize> {
    let cand: Vec<_> = tools.filter(|(_, t)| t.p1 >= p0 + gain).collect();
    let top = cand.iter().map(|(_, t)| t.p1).reduce(f64::max)?;
    cand.into_iter()
        .filter(|(_, t)| top - t.p1 < slack)
        .min_by(|(_, a), (_, b)| {
            a.tier
                .cmp(&b.tier)
                .then_with(|| b.p1.total_cmp(&a.p1))
                .then(a.item.letter.cmp(&b.item.letter))
        })
        .map(|(i, _)| i)
}
impl Strategy {
    pub(in crate::ai::strategy::items) fn items_choose(
        &mut self,
        w: &World,
        order: &[&Mon],
        p0: f64,
        adjacent: bool,
        mut tools: Vec<Tool>,
        gain: f64,
        stage: i32,
    ) -> (Option<usize>, Vec<Tool>) {
        let mut wands = self.items_wand_tools(w, order);
        for t in &mut wands {
            t.p1 *= self.items.wand_scale;
        }
        tools.extend(wands);
        tools.extend(self.items_gamble(w, order, p0, adjacent));
        tools = self.deep_carry_filter(w, order, stage, tools, |t| &t.name);
        tools = self.kit_adjust(w, order, tools, stage);
        if let Some(allow) = &self.items.allow {
            tools.retain(|t| allow.contains(&t.name));
        }
        tools.retain(|t| {
            let weak = matches!(t.name.as_str(), "wand.bolt" | "wand.missile")
                && t.p1 < p0 + gain.max(self.params.tool_gain);
            let bounce = t.name == "wand.bolt"
                && t.back
                && w.me.hp <= self.params.bounce_hp
                && p0 >= self.params.bounce_p;
            !(weak || bounce)
        });
        if self.items.min_p1 != 0. {
            tools.retain(|t| t.p1 >= self.items.min_p1);
        }
        let mut eff = tools.clone();
        let zero = self.items.stay || self.deep_keep_zero(w, order);
        for (i, t) in tools.iter().enumerate() {
            let v = if zero {
                0.
            } else {
                self.deep_keep_value(w, &t.name, stage, &HARD_TOOLS)
            };
            eff[i].p1 -= v;
        }
        if eff
            .iter()
            .any(|t| HARD_TOOLS.contains(&t.name.as_str()) && t.p1 >= p0 + gain)
        {
            for (i, t) in tools.iter().enumerate() {
                if !HARD_TOOLS.contains(&t.name.as_str())
                    && !(t.name == "wand.drain" && t.p1 >= 0.8
                        || t.name == "scroll.confuse" && order.len() == 1 && !order[0].flies())
                {
                    eff[i].p1 = eff[i].p1.min(self.params.soft_tool_cap);
                }
            }
        }
        let mut chosen = pick(
            eff.iter().enumerate(),
            p0,
            gain,
            self.params.tool_tier_slack,
        );
        if let Some(i) = self.kit_order_pick(w, order, &eff, p0, gain) {
            chosen = Some(i);
        }
        if chosen.is_none()
            && stage == 2
            && adjacent
            && p0 < 0.03
            && self.items.allow.is_none()
            && !self.items.stay
        {
            chosen = super::corner::surrounded(w, order, &tools);
        }
        (chosen, tools)
    }
}
