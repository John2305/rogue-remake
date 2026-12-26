//! Convert the native state to the immutable objects that `core.Game` returns.
use pyo3::IntoPyObjectExt;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFrozenSet, PyTuple};

use crate::dungeon::WIDTH;
use crate::input::{ItemFilter, Request};
use crate::inventory::{Identification, Inventory, Knowledge, NameOptions};
use crate::item_tables::{ObjectKind, POT_INFO, RING_INFO, SCR_INFO, WS_INFO};
use crate::items::Appearances;
use crate::level::Level;
use crate::messages::{MessageRecord, Record, Tag, Value};
use crate::perception::Perception;
use crate::screen::{HUNGER, Status};

/// Display values already computed by the native command and item rules.
/// The caller constructs the current options display dict for each snapshot.
pub struct ViewInput<'a, 'py> {
    pub status: Option<Status>,
    pub messages: &'a [String],
    pub last_message: &'a str,
    pub inventory: &'a Inventory,
    pub knowledge: &'a Knowledge,
    pub name_options: NameOptions<'a>,
    pub waiting: &'a Bound<'py, PyAny>,
    pub options: &'a Bound<'py, PyAny>,
    pub records: &'a [MessageRecord],
    pub row_zero: Option<&'a MessageRecord>,
    pub settings: &'a Bound<'py, PyDict>,
    pub hunger_left: Option<i32>,
    pub hunger_unsure: &'a str,
}

// Python dataclasses here have up to 21 positional fields. A Python tuple
// keeps support for that full length and preserves their declaration order.
macro_rules! fields {
    ($py:expr; $($value:expr),+ $(,)?) => {
        PyTuple::new($py, [$(($value).into_py_any($py)?),+])?
    };
}

fn tuple_of<'py, T: IntoPyObject<'py>>(
    py: Python<'py>,
    elements: impl Iterator<Item = PyResult<T>>,
) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, elements.collect::<PyResult<Vec<_>>>()?)
}

pub struct Snapshots {
    views: Py<PyModule>,
    message_types: Py<PyModule>,
}

impl Snapshots {
    pub fn new(py: Python<'_>) -> PyResult<Self> {
        Ok(Self {
            views: py.import("core.views")?.unbind(),
            message_types: py.import("core.msgrec")?.unbind(),
        })
    }

    pub(crate) fn value<'py>(&self, py: Python<'py>, value: &Value) -> PyResult<Py<PyAny>> {
        match value {
            Value::Text(v) => v.into_py_any(py),
            Value::Number(v) => v.into_py_any(py),
            Value::Flag(v) => v.into_py_any(py),
            Value::Record(r) => Ok(self.record(py, r)?.unbind()),
            Value::Tuple(items) => Ok(tuple_of(py, items.iter().map(|v| self.value(py, v)))?
                .into_any()
                .unbind()),
            Value::None => Ok(py.None()),
        }
    }

    pub fn record<'py>(&self, py: Python<'py>, record: &Record) -> PyResult<Bound<'py, PyAny>> {
        let args = PyDict::new(py);
        for (name, value) in &record.args {
            args.set_item(name, self.value(py, value)?)?;
        }
        self.message_types
            .bind(py)
            .getattr("Rec")?
            .call1((record.id, args))
    }

    pub fn request<'py>(&self, py: Python<'py>, request: &Request) -> PyResult<Bound<'py, PyAny>> {
        let item_type = match &request.item_type {
            Some(ItemFilter::Class(c)) => c.into_py_any(py)?,
            Some(ItemFilter::Code(n)) => n.into_py_any(py)?,
            None => py.None(),
        };
        let records = tuple_of(
            py,
            request
                .line_records
                .iter()
                .map(|r| r.as_ref().map(|r| self.record(py, r)).transpose()),
        )?;
        self.views.bind(py).getattr("InputRequest")?.call1((
            request.kind,
            &request.prompt,
            item_type,
            PyTuple::new(py, &request.lines)?,
            &request.text,
            request.cursor,
            records,
        ))
    }

    pub fn message_record<'py>(
        &self,
        py: Python<'py>,
        message: &MessageRecord,
    ) -> PyResult<Bound<'py, PyAny>> {
        let module = self.message_types.bind(py);
        let part = module.getattr("Part")?;
        let parts = tuple_of(
            py,
            message.parts.iter().map(|p| {
                let record = match &p.tag {
                    Tag::Structured(r) => Some(self.record(py, r)?),
                    Tag::Pending | Tag::Raw => None,
                };
                part.call1((record, &p.text, p.split))
            }),
        )?;
        module
            .getattr("MsgRecord")?
            .call1((parts, message.capitalize))
    }

    fn discoveries<'py>(
        &self,
        py: Python<'py>,
        looks: &Appearances,
        knowledge: &Knowledge,
    ) -> PyResult<Bound<'py, PyDict>> {
        let out = PyDict::new(py);
        let scrolls = looks.scrolls.each_ref().map(String::as_str);
        let kinds: [(char, &[Identification], &[ObjectKind], &[&str]); 4] = [
            ('!', &knowledge.potions, &POT_INFO, &looks.colors),
            ('?', &knowledge.scrolls, &SCR_INFO, &scrolls),
            ('=', &knowledge.rings, &RING_INFO, &looks.stones),
            ('/', &knowledge.sticks, &WS_INFO, &looks.materials),
        ];
        for (class, info, names, appearances) in kinds {
            let mut entries: Vec<_> = info
                .iter()
                .enumerate()
                .filter(|(_, id)| id.known || id.guess.is_some())
                .map(|(i, id)| {
                    (
                        appearances[i],
                        id.known.then_some(names[i].name),
                        id.guess.as_deref(),
                        i,
                    )
                })
                .collect();
            entries.sort_by_key(|&(look, name, guess, _)| {
                (look, name.unwrap_or(""), guess.unwrap_or(""))
            });
            let objects = tuple_of(
                py,
                entries.into_iter().map(|(appearance, name, guess, i)| {
                    let data = PyDict::new(py);
                    data.set_item("appearance", appearance)?;
                    data.set_item("name", name)?;
                    data.set_item("guess", guess)?;
                    if class == '/' {
                        data.set_item("stick_kind", looks.stick_types[i])?;
                    }
                    Ok(data)
                }),
            )?;
            out.set_item(class, objects)?;
        }
        Ok(out)
    }

    pub fn view<'py>(
        &self,
        py: Python<'py>,
        level: &Level,
        sight: &Perception,
        v: &ViewInput<'_, 'py>,
    ) -> PyResult<Py<PyAny>> {
        let types = self.views.bind(py);
        let screen = sight.screen.snapshot();
        let rows = PyTuple::new(py, &screen.rows)?;
        let coordinates = |i: usize| (i / WIDTH, i % WIDTH);
        let visible = sight.visible(level);
        let visible = PyFrozenSet::new(
            py,
            visible
                .iter()
                .enumerate()
                .filter_map(|(i, b)| b.then(|| coordinates(i))),
        )?;
        let status_type = types.getattr("Status")?;
        let status = match v.status {
            Some(s) => status_type.call1((
                s.depth,
                s.gold,
                s.hp,
                s.max_hp,
                s.strength,
                s.max_strength,
                10 - s.armor_class,
                s.experience_level,
                s.experience,
                HUNGER[s.hunger],
            ))?,
            None => status_type.call1((0, 0, 0, 0, 0, 0, 0, 0, 0, ""))?,
        };
        let line = types.getattr("InvLine")?;
        let looks = &level.items.names;
        let inventory = tuple_of(
            py,
            v.inventory.items.iter().map(|i| {
                let name = v
                    .inventory
                    .name(i, v.knowledge, looks, v.name_options, false);
                let uid = Some(i.uid);
                let in_use = if uid == v.inventory.weapon {
                    "weapon"
                } else if uid == v.inventory.armor {
                    "armor"
                } else if uid == v.inventory.rings[0] {
                    "left"
                } else if uid == v.inventory.rings[1] {
                    "right"
                } else {
                    ""
                };
                let appearance = match i.class {
                    b'!' => looks.colors[i.which],
                    b'?' => &looks.scrolls[i.which],
                    b'=' => looks.stones[i.which],
                    b'/' => looks.materials[i.which],
                    _ => "",
                };
                line.call1((
                    i.letter as char,
                    &name.text,
                    i.class as char,
                    in_use,
                    self.record(py, &name.record)?,
                    appearance,
                ))
            }),
        )?;
        let records = tuple_of(py, v.records.iter().map(|m| self.message_record(py, m)))?;
        let row_zero = v.row_zero.map(|r| self.message_record(py, r)).transpose()?;
        Ok(types.getattr("PlayerView")?.call1(fields!(py;
            rows, PyTuple::new(py, &screen.standout)?, status, PyTuple::new(py, v.messages)?, v.last_message,
            inventory, self.discoveries(py, looks, v.knowledge)?, v.waiting, v.options, visible, records, row_zero, v.settings,
            v.hunger_left, v.hunger_unsure,
        ))?.unbind())
    }
}
