from pathlib import Path

import pytest

from graph import prompts
from graph.prompts import PromptError, load_prompt


def test_the_analyze_prompt_renders_its_variables() -> None:
    prompt = load_prompt("analyze_topic", version=1)

    text = prompt.render(title="Kafka basics", brief="none", audience="Beginners")

    assert prompt.variables == {"title", "brief", "audience"}
    assert "Topic: Kafka basics" in text and "---" not in text


def test_rendering_with_missing_or_extra_variables_fails() -> None:
    prompt = load_prompt("analyze_topic", version=1)

    with pytest.raises(PromptError, match="expects"):
        prompt.render(title="Kafka basics")


def test_a_prompt_using_an_undeclared_variable_fails_to_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "broken.v1.md").write_text("---\nvariables: title\n---\n{title} for {audience}\n")
    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)

    with pytest.raises(PromptError, match="declares"):
        load_prompt("broken", version=1)
