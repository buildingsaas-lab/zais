"""Syntax colours for code scenes."""

from graph.schemas import CodeLanguage
from render.highlight import highlight_line


def kinds(line: str, language: CodeLanguage = "python") -> dict[str, str]:
    return {text: kind for text, kind in highlight_line(line, language) if kind != "space"}


def test_python_keywords_strings_numbers_and_calls() -> None:
    found = kinds("def review(state): return interrupt('draft', 3)")

    assert found["def"] == "keyword" and found["return"] == "keyword"
    assert found["'draft'"] == "string"
    assert found["3"] == "number"
    assert found["interrupt"] == "function"
    assert found["state"] == "name"


def test_a_comment_runs_to_the_end_of_the_line_but_not_inside_a_string() -> None:
    tokens = highlight_line('url = "a#b"  # the anchor', "python")

    assert ('"a#b"', "string") in tokens
    assert tokens[-1] == ("# the anchor", "comment")


def test_the_text_language_has_no_keywords_or_comments() -> None:
    assert "comment" not in {kind for _, kind in highlight_line("if # not code", "text")}
    assert kinds("if this", "text")["if"] == "name"


def test_the_line_comes_back_whole() -> None:
    line = "const answer = await graph.invoke({ resume: true }) // go"

    assert "".join(text for text, _ in highlight_line(line, "typescript")) == line
