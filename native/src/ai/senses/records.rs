//! Preserve nested public message records and argument order.
use crate::ai::value::Value;
impl From<&crate::messages::Record> for Value {
    fn from(r: &crate::messages::Record) -> Self {
        let args = Self::Object(
            r.args
                .iter()
                .map(|(key, val)| ((*key).into(), val.into()))
                .collect(),
        );
        Self::fields([("id", r.id.into()), ("args", args)])
    }
}
impl From<&crate::messages::Value> for Value {
    fn from(v: &crate::messages::Value) -> Self {
        use crate::messages::Value as MessageValue;
        match v {
            MessageValue::Text(s) => s.into(),
            MessageValue::Flag(b) => (*b).into(),
            MessageValue::Number(i) => (*i).into(),
            MessageValue::Record(r) => r.into(),
            MessageValue::Tuple(t) => Self::Array(t.iter().map(Self::from).collect()),
            MessageValue::None => Self::Null,
        }
    }
}
