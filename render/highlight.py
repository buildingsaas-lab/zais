"""Syntax colours for code scenes, line by line. Small on purpose: the code on screen is a few
lines, possibly unfinished, so a forgiving pattern beats a full parser."""

import keyword
import re
from typing import Literal

from graph.schemas import CodeLanguage

Kind = Literal["keyword", "string", "number", "comment", "function", "name", "punctuation", "space"]
Token = tuple[str, Kind]

KEYWORDS: dict[CodeLanguage, frozenset[str]] = {
    "python": frozenset([*keyword.kwlist, *keyword.softkwlist]),
    "typescript": frozenset(
        ["async", "await", "break", "case", "catch", "class", "const", "continue", "default"]
        + ["delete", "do", "else", "export", "extends", "false", "finally", "for", "from"]
        + ["function", "if", "import", "in", "instanceof", "interface", "let", "new", "null"]
        + ["of", "return", "switch", "this", "throw", "true", "try", "type", "typeof"]
        + ["undefined", "var", "void", "while", "yield"]
    ),
    "bash": frozenset(
        ["if", "then", "else", "elif", "fi", "for", "in", "do", "done", "while", "case", "esac"]
        + ["function", "export"]
    ),
    "text": frozenset(),
}
COMMENT = {"python": "#", "bash": "#", "typescript": "//", "text": None}

PATTERN = re.compile(
    r"""(?P<string>"(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'?|`[^`]*`?)"""
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
    r"|(?P<word>@?[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<space>\s+)"
    r"|(?P<other>.)"
)


def highlight_line(line: str, language: CodeLanguage) -> list[Token]:
    marker = COMMENT[language]
    code, comment = line, ""
    if marker and marker in line:
        # A marker inside a string isn't a comment: only split where no quote is still open.
        at = _comment_start(line, marker)
        if at is not None:
            code, comment = line[:at], line[at:]
    tokens: list[Token] = []
    previous_word = ""
    for match in PATTERN.finditer(code):
        text, group = match.group(), match.lastgroup
        if language == "text":
            tokens.append((text, "space" if group == "space" else "name"))
            continue
        if group == "word":
            rest = code[match.end() :].lstrip()
            if text in KEYWORDS[language] or text.startswith("@"):
                kind: Kind = "keyword"
            elif rest.startswith("(") or previous_word in ("def", "class", "function"):
                kind = "function"
            else:
                kind = "name"
            previous_word = text
        elif group == "string":
            kind = "string"
        elif group == "number":
            kind = "number"
        elif group == "space":
            kind = "space"
        else:
            kind = "punctuation"
        tokens.append((text, kind))
    if comment:
        tokens.append((comment, "comment"))
    return tokens


def _comment_start(line: str, marker: str) -> int | None:
    quote = ""
    for at, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'`":
            quote = char
        elif line.startswith(marker, at):
            return at
    return None
