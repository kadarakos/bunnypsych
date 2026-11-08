from __future__ import annotations

import pytest

from bunnypsych.patterns import (
    TemplateError,
    match_any,
    match_title,
    normalize_title,
    parse_template,
)


def test_match_extracts_nickname_between_literals() -> None:
    fields = match_title("Session with (nickname).", "Session with Anna.")

    assert fields == {"nickname": "Anna"}


def test_match_is_case_insensitive_and_ignores_extra_whitespace() -> None:
    fields = match_title("Session with (nickname).", "  session   WITH   Nagy Béla.  ")

    assert fields == {"nickname": "Nagy Béla"}


def test_trailing_text_does_not_match() -> None:
    assert match_title("Session with (nickname).", "Session with Anna. (moved)") is None


def test_regex_metacharacters_are_literal() -> None:
    fields = match_title("[therapy] (nickname)?", "[therapy] Anna?")

    assert fields == {"nickname": "Anna"}
    assert match_title("[therapy] (nickname)?", "[therapy] Anna") is None


def test_catch_all_pattern_takes_the_whole_title() -> None:
    assert match_title("(nickname)", "Réka (online)") == {"nickname": "Réka (online)"}


def test_match_any_returns_first_matching_template() -> None:
    result = match_any(
        ["Session with (nickname).", "(nickname)"],
        "Session with Anna.",
    )

    assert result == ("Session with (nickname).", {"nickname": "Anna"})


def test_client_placeholder_alias_is_accepted() -> None:
    fields = match_title("Session with (client).", "Session with Anna.")

    assert fields == {"client": "Anna"}


def test_literal_parenthesized_text_is_allowed() -> None:
    # (online) is not an identity placeholder, so it is matched as literal text.
    fields = match_title("(nickname) (online)", "Anna (online)")

    assert fields == {"nickname": "Anna"}
    assert match_title("(nickname) (online)", "Anna") is None


def test_identity_extracts_from_allowed_alias() -> None:
    from bunnypsych.patterns import extract_identity

    assert extract_identity({"client": "Anna"}) == "Anna"
    assert extract_identity({"name": "Anna"}) == "Anna"
    assert extract_identity({"nickname": "Anna"}) == "Anna"


def test_multiple_placeholders_are_rejected() -> None:
    with pytest.raises(TemplateError, match="only one placeholder"):
        parse_template("(nickname) and (client)")


def test_non_identity_placeholder_is_not_recognized() -> None:
    # Only (nickname)/(name)/(client) are placeholders; other parens are literal.
    with pytest.raises(TemplateError, match="exactly one placeholder"):
        parse_template("Session with (type).")


def test_missing_placeholder_is_rejected() -> None:
    with pytest.raises(TemplateError, match="exactly one placeholder"):
        parse_template("Session with Anna")


def test_empty_pattern_is_rejected() -> None:
    with pytest.raises(TemplateError, match="cannot be empty"):
        parse_template("   ")


def test_normalize_title_collapses_unicode_whitespace() -> None:
    assert normalize_title("  Anna\u00a0\u2003Béla  ") == "Anna Béla"
