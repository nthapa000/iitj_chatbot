"""What goes into a model's trace for Langfuse: what was asked and said, masked (AGENTS 3.7)."""

import json

from opentelemetry.trace import Span

from app.llm_gateway.models import ChatMessage, Usage
from app.shared.public import mask


# A chat call. `messages` are those the model was sent, masked already.
def note_generation(
    current: Span,
    *,
    prompt: tuple[str, str],
    model: str,
    messages: list[ChatMessage],
    output: str,
    usage: Usage,
    cost_usd: float,
) -> None:
    if not current.is_recording():
        return
    asked = [{"role": message.role, "content": message.content} for message in messages]
    tokens = {
        "input": usage.tokens_in,
        "output": usage.tokens_out,
        "cache_read_input_tokens": usage.cached_tokens,
    }
    current.set_attributes(
        {
            "langfuse.observation.type": "generation",
            "langfuse.observation.model.name": model,
            "langfuse.observation.input": json.dumps(asked, ensure_ascii=False),
            "langfuse.observation.output": mask(output),
            "langfuse.observation.usage_details": json.dumps(tokens),
            "langfuse.observation.cost_details": json.dumps({"total": cost_usd}),
            "langfuse.observation.metadata.prompt_name": prompt[0],
            "langfuse.observation.metadata.prompt_version": prompt[1],
        }
    )


# A rerank call: the scores of the passages, in the order they were sent.
def note_rerank(current: Span, model: str, query: str, scores: list[float]) -> None:
    if current.is_recording():
        current.set_attributes(
            {
                "langfuse.observation.model.name": model,
                "langfuse.observation.input": query,
                "langfuse.observation.output": json.dumps(scores),
            }
        )
