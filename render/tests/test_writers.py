"""The scene writers and the scene check, with stand-ins for Claude Code and the chat model."""

import json
import stat
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from graph.claude_code import ClaudeCode
from render.claude_code_writer import ClaudeCodeWriter
from render.model_writer import ModelSceneWriter, scene_html, summary
from render.tests.samples import brief, written_scene
from render.theme import BUILDING_SAAS
from render.title_card import title_card
from render.writer import WriterFailed, WriterUnavailable, brief_text, check_scene, task_text

pytestmark = pytest.mark.anyio

# Stands in for `claude`: answers `auth status`, or writes the scene Claude Code would and prints
# its JSON result. FAKE_CLAUDE says how: "write", "error", "limit", "nothing" or "signed-out".
FAKE_CLAUDE = """#!{python}
import json, os, sys
from pathlib import Path
mode = os.environ.get("FAKE_CLAUDE", "write")
ran = {{
    "argv": sys.argv[1:],
    "key": "ANTHROPIC_API_KEY" in os.environ,
    "quiet": os.environ.get("HYPERFRAMES_NO_TELEMETRY"),
}}
Path("argv.json").write_text(json.dumps(ran))
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({{"loggedIn": mode != "signed-out"}}))
    sys.exit(0)
if mode == "write":
    Path("compositions/s02.html").write_text({scene!r})
results = {{
    "write": {{
        "is_error": False,
        "result": "I've written `compositions/s02.html`: a graph pauses at review.",
        "total_cost_usd": 1.25,
        "usage": {{"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 40}},
    }},
    "nothing": {{"is_error": False, "result": "Done."}},
    "error": {{"is_error": True, "result": "Something broke."}},
    "limit": {{"is_error": True, "result": "Claude AI usage limit reached|1767225600"}},
}}
print(json.dumps(results[mode]))
"""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    (folder / "compositions").mkdir(parents=True)
    (folder / "compositions/s02.html").write_text(title_card("s02", "Intro", "Pause", 5.0, False))
    return folder


@pytest.fixture
def claude(tmp_path: Path) -> ClaudeCodeWriter:
    script = tmp_path / "claude"
    script.write_text(FAKE_CLAUDE.format(python=sys.executable, scene=written_scene("s02")))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return ClaudeCodeWriter("claude-opus-5-5", BUILDING_SAAS, cli=ClaudeCode(str(script)))


def test_a_written_scene_passes_the_scene_check() -> None:
    assert check_scene(written_scene("s02"), "s02").errors == []
    assert check_scene(title_card("s02", "Intro", "Pause", 5.0, False), "s02").errors == []


# Ways to break the contract, by what the check says about each.
BROKEN: dict[str, Callable[[str], str]] = {
    "Math.random": lambda html: html.replace("tl.to(", "Math.random(); tl.to(", 1),
    "Register the timeline": lambda html: html.replace('__timelines["s02"]', '__timelines["x"]'),
    "One wrapper": lambda html: html.replace('id="s02-wrap"', 'id="s02-stage"'),
    "links to nothing outside": lambda html: html.replace(
        "<svg", '<img src="https://example.com/a.png"><svg', 1
    ),
    "never ends": lambda html: html.replace("tl.to(", "tl.to(x, { repeat: -1 }); tl.to(", 1),
}


@pytest.mark.parametrize("error", BROKEN)
def test_the_scene_check_names_what_breaks_the_contract(error: str) -> None:
    found = check_scene(BROKEN[error](written_scene("s02")), "s02").errors

    assert any(error in message for message in found), found


def test_raw_colours_and_layout_exemptions_are_warnings() -> None:
    warnings = check_scene(written_scene("s02"), "s02").warnings

    assert any("raw colour" in warning for warning in warnings)
    assert any("left out of the layout check" in warning for warning in warnings)


def test_the_brief_gives_word_times_neighbours_and_the_creators_note() -> None:
    text = brief_text(brief(note="Show the code bigger."))

    assert "Calling@0.00, interrupt@0.40" in text
    assert 'The scene before: "Why agents need a check"' in text
    assert "none (this ends the video)" in text
    assert "Direction from the creator: Show the code bigger." in text


def test_a_change_asks_to_keep_what_works() -> None:
    assert "replace all of it" in task_text(brief(), [])
    assert "- Text overlaps the code" in task_text(brief(), ["Text overlaps the code"])


async def test_claude_code_writes_the_scene_on_the_plan(
    claude: ClaudeCodeWriter, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")

    written = await claude.write(brief(), project, [])

    assert written.html == written_scene("s02")
    assert written.summary == "A graph pauses at review."
    assert written.usage.input_tokens == 100 and written.usage.output_tokens == 40
    assert written.usage.model == "claude-code:claude-opus-5-5"
    assert written.list_price_usd == 1.25
    ran = json.loads((project / "argv.json").read_text())
    assert ran["key"] is False  # the API key never reaches Claude Code
    assert ran["quiet"] == "1"  # nor does HyperFrames telemetry run
    argv = ran["argv"]
    assert "--restricted" in argv and "--strict-mcp-config" in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "Bash(npx hyperframes@0.10.68 check:*)" in argv
    assert not any(arg in ("Bash", "Bash(*)") for arg in argv[argv.index("--allowedTools") :][:8])


async def test_claude_code_out_of_usage_is_unavailable_not_a_failed_scene(
    claude: ClaudeCodeWriter, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", "limit")

    with pytest.raises(WriterUnavailable, match="out of usage"):
        await claude.write(brief(), project, [])


@pytest.mark.parametrize("mode", ["error", "nothing"])
async def test_claude_code_failing_a_scene(
    claude: ClaudeCodeWriter, project: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE", mode)

    with pytest.raises(WriterFailed):
        await claude.write(brief(), project, [])


async def test_claude_code_must_be_signed_in(
    claude: ClaudeCodeWriter, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    assert await claude.available() is None
    monkeypatch.setenv("FAKE_CLAUDE", "signed-out")
    assert "isn't signed in" in (await claude.available() or "")
    missing = ClaudeCodeWriter("claude-opus-5-5", BUILDING_SAAS, cli=ClaudeCode("no-such-claude"))
    assert "isn't installed" in (await missing.available() or "")


async def test_the_model_writer_writes_the_file_from_its_html_block(project: Path) -> None:
    reply = AIMessage(
        content=f"A graph pauses.\n```html\n{written_scene('s02')}```",
        usage_metadata={"input_tokens": 2000, "output_tokens": 6000, "total_tokens": 8000},
    )
    model = FakeMessagesListChatModel(responses=[reply])
    writer = ModelSceneWriter("anthropic:claude-opus-5-5", model, BUILDING_SAAS)

    written = await writer.write(brief(), project, ["Text overlaps the code"])

    assert (project / "compositions/s02.html").read_text() == written.html
    assert written.summary == "A graph pauses."
    assert written.usage.output_tokens == 6000


async def test_the_model_writer_without_a_key_is_unavailable(project: Path) -> None:
    model = FakeMessagesListChatModel(responses=[])
    writer = ModelSceneWriter("anthropic:x", model, BUILDING_SAAS, missing="No ANTHROPIC_API_KEY.")

    assert await writer.available() == "No ANTHROPIC_API_KEY."
    with pytest.raises(WriterUnavailable):
        await writer.write(brief(), project, [])


def test_reading_the_scene_out_of_a_reply() -> None:
    assert scene_html("```html\n<template></template>\n```") == "<template></template>\n"
    assert scene_html("<template>x</template>") == "<template>x</template>\n"
    assert scene_html("Sorry, I can't.") is None
    assert summary("It shows a graph.\n```html\n<template/>```") == "It shows a graph."
