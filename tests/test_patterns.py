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


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(TemplateError, match="Unknown field"):
        parse_template("Session with (client).")


def test_duplicate_nickname_is_rejected() -> None:
    with pytest.raises(TemplateError, match="only appear once"):
        parse_template("(nickname) and (nickname)")


def test_missing_nickname_is_rejected() -> None:
    with pytest.raises(TemplateError, match="must contain"):
        parse_template("Session with Anna")


def test_empty_pattern_is_rejected() -> None:
    with pytest.raises(TemplateError, match="cannot be empty"):
        parse_template("   ")


def test_normalize_title_collapses_unicode_whitespace() -> None:
    assert normalize_title("  Anna\u00a0\u2003Béla  ") == "Anna Béla"
