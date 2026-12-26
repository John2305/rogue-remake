//! Puts the player's reasons into words for the game log, in Chinese and English.
use super::{act::Thought, knowledge::monster_name, value::Value};
use std::collections::HashMap;
use std::sync::OnceLock;
#[path = "thoughts/catalog.rs"]
mod catalog;

fn glossary() -> &'static HashMap<(&'static str, &'static str), &'static str> {
    static TERMS: OnceLock<HashMap<(&str, &str), &str>> = OnceLock::new();
    TERMS.get_or_init(|| {
        let mut found = HashMap::new();
        let mut section = "";
        for line in include_str!("../../../docs/i18n-glossary.md").lines() {
            let trimmed = line.trim();
            if trimmed.starts_with("##") && trimmed.ends_with('）') {
                if let Some((_, cat)) = trimmed.trim_end_matches('）').rsplit_once('（') {
                    if !cat.is_empty() && cat.bytes().all(|c| c.is_ascii_lowercase() || c == b'_') {
                        section = cat;
                        continue;
                    }
                }
            }
            if section.is_empty() || !line.starts_with('|') {
                continue;
            }
            let mut cells = trimmed.trim_matches('|').split('|').map(str::trim);
            if let (Some(en), Some(zh)) = (cells.next(), cells.next()) {
                if let Some(en) = en
                    .strip_prefix('\u{60}')
                    .and_then(|v| v.strip_suffix('\u{60}'))
                {
                    if !zh.is_empty() {
                        found.insert((section, en), zh);
                    }
                }
            }
        }
        found
    })
}
fn word<'a>(cat: &str, name: &'a str, zh: bool) -> &'a str {
    if zh {
        glossary().get(&(cat, name)).copied().unwrap_or(name)
    } else {
        name
    }
}
pub fn monster_word(letter: &str, lang: &str) -> String {
    word("monster", monster_name(letter), lang == "zh").into()
}
fn item_arg(k: &str) -> bool {
    matches!(k, "pot" | "scr" | "arm" | "old" | "wp" | "oldw" | "it")
}
pub fn item_word(v: &str, lang: &str) -> String {
    let zh = lang == "zh";
    let class = match v {
        "!" => Some(("药水", "potion")),
        "?" => Some(("卷轴", "scroll")),
        "=" => Some(("戒指", "ring")),
        "/" => Some(("魔杖", "wand or staff")),
        ")" => Some(("武器", "weapon")),
        "]" => Some(("护甲", "suit of armor")),
        _ => None,
    };
    if let Some((a, b)) = class {
        return if zh { a } else { b }.into();
    }
    let cat = match v.as_bytes().first() {
        Some(b'!') => "potion",
        Some(b'?') => "scroll",
        Some(b')') => "weapon",
        Some(b']') => "armor",
        _ => return v.into(),
    };
    let base = word(cat, &v[1..], zh);
    match (zh, cat) {
        (true, "potion") => format!("{base}药水"),
        (true, "scroll") => format!("{base}卷轴"),
        (false, "potion") => format!("potion of {base}"),
        (false, "scroll") => format!("scroll of {base}"),
        _ => base.into(),
    }
}
fn quote(s: &str) -> String {
    let q = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::new();
    out.push(q);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == q => {
                out.push('\\');
                out.push(c)
            }
            c => out.push(c),
        }
    }
    out.push(q);
    out
}
fn python_str(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => if *b { "True" } else { "False" }.into(),
        Value::Int(i) => i.to_string(),
        Value::Float(f) => {
            let t = format!("{f:?}");
            if let Some((m, e)) = t.split_once('e') {
                if let Ok(e) = e.parse::<i32>() {
                    return format!("{m}e{e:+03}");
                }
            }
            t
        }
        Value::Str(s) => s.clone(),
        Value::Array(v) => format!(
            "[{}]",
            v.iter().map(python_repr).collect::<Vec<_>>().join(", ")
        ),
        Value::Object(v) => format!(
            "{{{}}}",
            v.iter()
                .map(|(k, v)| format!("{}: {}", quote(k), python_repr(v)))
                .collect::<Vec<_>>()
                .join(", ")
        ),
    }
}
fn python_repr(v: &Value) -> String {
    if let Value::Str(s) = v {
        quote(s)
    } else {
        python_str(v)
    }
}
/// The stairs of level 1 lead out of the dungeon, not to a level 0.
fn wording(th: &Thought) -> &str {
    if th.id == "stairs.ascend" && th.args.get("d").and_then(Value::as_int) == Some(0) {
        "stairs.out"
    } else {
        &th.id
    }
}
pub fn render(th: &Thought, lang: &str) -> Result<String, String> {
    let (zh, en) =
        catalog::templates(wording(th)).ok_or_else(|| format!("unknown thought {:?}", th.id))?;
    let mut template = if lang == "zh" { zh } else { en };
    let mut out = String::new();
    while let Some((prefix, after)) = template.split_once('{') {
        let (key, next) = after.split_once('}').expect("unclosed template field");
        let value = th
            .args
            .get(key)
            .ok_or_else(|| format!("missing {key} in {}", th.id))?;
        let raw = python_str(value);
        out.push_str(prefix);
        if key == "m" {
            out.push_str(&monster_word(&raw, lang));
        } else if item_arg(key) {
            out.push_str(&item_word(&raw, lang));
        } else {
            out.push_str(&raw);
        }
        template = next;
        if raw == "1"
            && let Some(rest) = template.strip_prefix(" steps")
        {
            out.push_str(" step");
            template = rest;
        }
    }
    out.push_str(template);
    Ok(out)
}
fn sorted_args(v: &Value) -> Vec<(&str, &Value)> {
    let Value::Object(fields) = v else {
        return Vec::new();
    };
    let mut fields: Vec<_> = fields.iter().map(|(k, v)| (k.as_str(), v)).collect();
    fields.sort_by_key(|(k, _)| *k);
    fields
}
pub fn tag(th: &Thought) -> String {
    let mut parts = vec![th.id.clone()];
    for (k, v) in sorted_args(&th.args) {
        let raw = python_str(v);
        let value = if k == "m" {
            monster_name(&raw).replace(' ', "_")
        } else if item_arg(k) {
            raw.chars()
                .skip(1)
                .collect::<String>()
                .replace(' ', "_")
                .replace(',', "")
        } else if k == "item" {
            v.get("id")
                .and_then(Value::as_str)
                .unwrap_or("item")
                .to_string()
        } else {
            raw
        };
        parts.push(format!("{k}={value}"));
    }
    format!("[{}]", parts.join(" "))
}
pub fn full_line(th: &Thought) -> Result<String, String> {
    Ok(format!(
        "{} {} ／ {}",
        tag(th),
        render(th, "zh")?,
        render(th, "en")?
    ))
}
#[derive(Default, Clone)]
pub struct LineWriter {
    previous: Option<(String, bool, Vec<(String, Value)>)>,
}
impl LineWriter {
    pub fn line(&mut self, th: Option<&Thought>) -> Result<String, String> {
        let Some(th) = th else {
            return Ok(String::new());
        };
        let key = (
            th.id.clone(),
            false,
            sorted_args(&th.args)
                .into_iter()
                .filter(|(k, _)| !matches!(*k, "n" | "t"))
                .map(|(k, v)| (k.into(), v.clone()))
                .collect(),
        );
        if self.previous.as_ref() == Some(&key) {
            return Ok("〃".into());
        }
        self.previous = Some(key);
        full_line(th)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn one_step_is_singular_and_the_last_stairs_lead_out() {
        let go = |n: i32| render(&Thought::new("stairs.go").with("n", n), "en").unwrap();
        assert!(go(1).ends_with("(1 step)"));
        assert!(go(11).ends_with("(11 steps)"));
        let up = |d: i32| render(&Thought::new("stairs.ascend").with("d", d), "en").unwrap();
        assert_eq!(up(3), "Carrying the Amulet up to floor 3");
        assert_eq!(up(0), "Up the last stairs and out, with the Amulet!");
    }
}
