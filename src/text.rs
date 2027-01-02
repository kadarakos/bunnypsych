use std::fmt;

use serde::{Deserialize, Serialize};

/// Text that isn't blank, without spaces around it.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct Text(String);

#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
#[error("this can't be empty")]
pub struct BlankText;

impl TryFrom<String> for Text {
    type Error = BlankText;

    fn try_from(text: String) -> Result<Self, BlankText> {
        match text.trim() {
            "" => Err(BlankText),
            trimmed => Ok(Self(trimmed.to_owned())),
        }
    }
}

impl From<Text> for String {
    fn from(text: Text) -> Self {
        text.0
    }
}

impl fmt::Display for Text {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trims_text_and_rejects_blanks() {
        assert_eq!(Text::try_from(" Anna \n".to_owned()).unwrap().to_string(), "Anna");
        for blank in ["", " ", "\n\t"] {
            assert_eq!(Text::try_from(blank.to_owned()), Err(BlankText));
        }
    }

    #[test]
    fn rejects_blanks_when_loading() {
        assert!(serde_json::from_str::<Text>(r#"" ""#).is_err());
        assert_eq!(serde_json::to_string(&Text("Anna".to_owned())).unwrap(), r#""Anna""#);
    }
}
