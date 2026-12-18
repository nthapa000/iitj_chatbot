"""Versioned prompt files: backend/prompts/<feature>/<name>.v<n>.md with a YAML header."""

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from app.llm_gateway.models import Tier

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


# Raised when a prompt file is missing, malformed or used with the wrong inputs.
class PromptError(ValueError):
    pass


# The YAML header every prompt file must start with (AGENTS.md section 3b).
class PromptHeader(BaseModel):
    name: str
    version: int
    tier: Tier
    inputs: list[str]
    output_schema: str | None = None


# A loaded prompt: header fields plus the body with {{input}} placeholders.
class Prompt(PromptHeader):
    body: str

    # Fill every placeholder in one pass, so inserted text is never treated as a placeholder.
    def render(self, **values: str) -> str:
        missing = [name for name in self.inputs if name not in values]
        extra = [name for name in values if name not in self.inputs]
        if missing or extra:
            raise PromptError(
                f"Prompt {self.name}.v{self.version}: "
                f"missing inputs {missing}, unknown inputs {extra}."
            )
        return PLACEHOLDER.sub(lambda match: str(values[match.group(1)]), self.body)


# Split "---\nheader\n---\nbody" into the parsed header dict and the body text.
def split_header(text: str, path: Path) -> tuple[dict, str]:
    parts = text.split("\n---\n", 1)
    if not text.startswith("---\n") or len(parts) != 2:
        raise PromptError(f"{path.name}: the file must start with a --- YAML header --- block.")
    try:
        header = yaml.safe_load(parts[0][4:])
    except yaml.YAMLError as error:
        raise PromptError(f"{path.name}: the header is not valid YAML ({error}).") from error
    if not isinstance(header, dict):
        raise PromptError(f"{path.name}: the header must be a set of key: value lines.")
    return header, parts[1]


# Load and check one prompt version; every mistake raises PromptError naming the file.
def load_prompt(feature: str, name: str, version: int, root: Path = PROMPTS_DIR) -> Prompt:
    path = root / feature / f"{name}.v{version}.md"
    if not path.is_file():
        raise PromptError(f"Prompt file not found: {path}")
    header_data, body = split_header(path.read_text(encoding="utf-8"), path)
    try:
        header = PromptHeader(**header_data)
    except ValidationError as error:
        raise PromptError(f"{path.name}: bad header: {error}") from error
    if header.name != name or header.version != version:
        raise PromptError(
            f"{path.name}: header name/version ({header.name} v{header.version}) "
            f"does not match the file name."
        )
    used = set(PLACEHOLDER.findall(body))
    if used != set(header.inputs):
        raise PromptError(
            f"{path.name}: inputs {sorted(header.inputs)} do not match the placeholders "
            f"{sorted(used)} in the body."
        )
    return Prompt(**header.model_dump(), body=body)
