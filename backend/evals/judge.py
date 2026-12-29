"""A second model reads each answer: its claims, and whether each citation carries its sentence.

The judge must quote what it relies on, and code checks that the quote stands in the passage
(EVALS section 7).
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel

from app.generation.public import CITATION, cited_numbers
from app.llm_gateway.public import ChatMessage, load_prompt, parse
from app.shared.public import AppError, ErrorCode

MIN_QUOTE_WORDS = 3  # one or two words stand in almost any passage
# A stop before a capital or a Hindi letter, or a new line.
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+(?=[A-Z\u0900-\u097F])|\n+")


class Claim(BaseModel):
    claim: str
    supported: bool
    evidence: str = ""


class Claims(BaseModel):
    claims: list[Claim]


class Support(BaseModel):
    supported: bool
    evidence: str = ""


@dataclass(frozen=True)
class Judged:
    claims: list[Claim]
    citations: list[tuple[int, bool]]  # passage number, whether it carries its sentence

    @property
    def faithfulness(self) -> float:
        supported = sum(claim.supported for claim in self.claims)
        return supported / len(self.claims) if self.claims else 1.0

    @property
    def fully_supported(self) -> bool:
        return all(claim.supported for claim in self.claims)


# Each sentence with each passage it cites, the markers taken out.
def sentences_cited(answer: str) -> list[tuple[str, int]]:
    found = []
    for sentence in SENTENCE_END.split(answer):
        words = re.sub(r"\s+([.!?।])", r"\1", " ".join(CITATION.sub(" ", sentence).split()))
        found += [(words, number) for number in cited_numbers(sentence)]
    return found


def plain(text: str) -> str:
    return " ".join(text.lower().split())


# "Supported" counts only with a quote that is really there.
def backed(supported: bool, evidence: str, passages: list[str]) -> bool:
    quote = plain(evidence).strip(" .\"'")
    if not supported or len(quote.split()) < MIN_QUOTE_WORDS:
        return False
    whole_words = re.compile(rf"(?<!\w){re.escape(quote)}(?!\w)")
    return any(whole_words.search(plain(passage)) for passage in passages)


# One judge prompt, rendered and read as its schema.
async def ask(name: str, schema: type[BaseModel], **inputs: str):
    prompt = load_prompt("judge", name, 1)
    result = await parse(
        [ChatMessage(role="user", content=prompt.render(**inputs))],
        schema,
        tier=prompt.tier,
        prompt_name=name,
        prompt_version="v1",
    )
    if result.value is None:  # no JSON of the schema, after a retry
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, "The judge gave no usable reply.")
    return result.value


# The claims of an answer against the passages it cites, under the numbers the answer uses.
async def judge_claims(answer: str, cited: dict[int, str]) -> list[Claim]:
    numbered = "\n\n".join(f"[{n}] {text}" for n, text in cited.items())
    found = await ask("faithfulness", Claims, passages=numbered, answer=answer)
    passages = list(cited.values())
    return [
        claim.model_copy(update={"supported": backed(claim.supported, claim.evidence, passages)})
        for claim in found.claims
    ]


async def judge_citation(sentence: str, passage: str) -> bool:
    found = await ask("citation", Support, passage=passage, sentence=sentence)
    return backed(found.supported, found.evidence, [passage])


# None when the judge gave nothing usable: the case is then reported as unjudged.
async def judge_answer(answer: str, passages: list[str]) -> Judged | None:
    pairs = [(words, n) for words, n in sentences_cited(answer) if 1 <= n <= len(passages)]
    try:
        cited = {n: passages[n - 1] for n in sorted({n for _, n in pairs})}
        claims = await judge_claims(answer, cited)
        if not claims:  # no verdict is not a clean one
            return None
        citations = [(n, await judge_citation(words, passages[n - 1])) for words, n in pairs]
    except AppError:
        return None
    return Judged(claims, citations)
