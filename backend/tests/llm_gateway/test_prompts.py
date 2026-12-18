"""Tests for the versioned prompt loader (PR 1.2.2). Prompts are written to a temp folder."""

from pathlib import Path

import pytest

from app.llm_gateway.prompts import Prompt, PromptError, load_prompt

GOOD = """---
name: greet
version: 1
tier: small
inputs: [name, topic]
output_schema: null
---
Say hello to {{name}} and mention {{topic}}.
"""


# Write one prompt file as prompts/<feature>/<name>.v<n>.md and return the prompts root.
def write_prompt(root: Path, text: str, feature: str = "demo", file: str = "greet.v1.md") -> Path:
    folder = root / feature
    folder.mkdir(parents=True, exist_ok=True)
    (folder / file).write_text(text, encoding="utf-8")
    return root


# A correct file loads with every header field and the body.
def test_sample_prompt_loads_with_header_and_body(tmp_path) -> None:
    prompt = load_prompt("demo", "greet", 1, root=write_prompt(tmp_path, GOOD))

    assert isinstance(prompt, Prompt)
    assert (prompt.name, prompt.version, prompt.tier) == ("greet", 1, "small")
    assert prompt.inputs == ["name", "topic"]
    assert prompt.output_schema is None
    assert prompt.body.strip() == "Say hello to {{name}} and mention {{topic}}."


# Rendering fills every declared input.
def test_render_fills_the_declared_inputs(tmp_path) -> None:
    prompt = load_prompt("demo", "greet", 1, root=write_prompt(tmp_path, GOOD))

    assert prompt.render(name="Asha", topic="fees").strip() == "Say hello to Asha and mention fees."


# Missing or extra inputs are a programming error, so they fail loudly.
def test_render_rejects_missing_and_extra_inputs(tmp_path) -> None:
    prompt = load_prompt("demo", "greet", 1, root=write_prompt(tmp_path, GOOD))

    with pytest.raises(PromptError, match="topic"):
        prompt.render(name="Asha")
    with pytest.raises(PromptError, match="colour"):
        prompt.render(name="Asha", topic="fees", colour="red")


# Text from a user or a document may contain "{{...}}": it must stay plain text.
def test_values_that_look_like_placeholders_are_not_substituted_again(tmp_path) -> None:
    prompt = load_prompt("demo", "greet", 1, root=write_prompt(tmp_path, GOOD))

    rendered = prompt.render(name="{{topic}}", topic="fees")

    assert rendered.strip() == "Say hello to {{topic}} and mention fees."


# Every way a header can be wrong is rejected with a message that names the problem.
@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("no header at all\n", "header"),
        ("---\nname: [unclosed\n---\nbody {{x}}\n", "YAML"),
        (GOOD.replace("tier: small\n", ""), "tier"),
        (GOOD.replace("tier: small", "tier: huge"), "tier"),
        (GOOD.replace("name: greet", "name: other"), "name"),
        (GOOD.replace("version: 1", "version: 2"), "version"),
        (GOOD.replace("inputs: [name, topic]", "inputs: [name]"), "topic"),
        (GOOD.replace("inputs: [name, topic]", "inputs: [name, topic, extra]"), "extra"),
    ],
)
def test_bad_prompt_files_fail_with_a_clear_message(tmp_path, text, message) -> None:
    write_prompt(tmp_path, text)

    with pytest.raises(PromptError, match=message):
        load_prompt("demo", "greet", 1, root=tmp_path)


# Asking for a version that does not exist names the file that was expected.
def test_missing_prompt_file_names_the_expected_path(tmp_path) -> None:
    with pytest.raises(PromptError, match=r"greet\.v3\.md"):
        load_prompt("demo", "greet", 3, root=tmp_path)
