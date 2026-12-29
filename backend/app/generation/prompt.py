"""The answer prompt (C11, p55): fixed rules first, so a provider can cache them, then data."""

import html
import re
from datetime import date

from app.corpus.public import Context, RuleSet
from app.llm_gateway.public import ChatMessage, load_prompt
from app.retrieval.public import Cohort

# Anything that could close a passage or open a forged one.
FENCE = re.compile(r"<(?=\s*/?\s*passage)", re.IGNORECASE)


# Text from a document or a student, unable to break out of its place in the prompt.
def as_data(words: str) -> str:
    return FENCE.sub("‹", words)


# One passage between its tags; the number is what the answer cites.
def fenced(number: int, passage: Context) -> str:
    published = passage.published.isoformat() if passage.published else ""
    title, section = html.escape(passage.title), html.escape(passage.section or "")
    return (
        f'<passage n="{number}" title="{title}" section="{section}" page="{passage.page}" '
        f'published="{published}">\n{as_data(passage.text)}\n</passage>'
    )


# What code itself knows: who is asking, and the rules of theirs that no passage may show (D-058).
# An answer may repeat these without a passage that states them.
def known_facts(cohort: Cohort, rules: RuleSet | None) -> list[str]:
    known = []
    if cohort.program:
        known.append(f"programme {cohort.program}")
    if cohort.mode:
        known.append(f"mode {cohort.mode}")
    if cohort.joined:
        known.append(f"joined {date(cohort.joined // 100, cohort.joined % 100, 1):%B %Y}")
    lines = ["; ".join(known) or "not known"]
    if rules and rules.base:
        missing = "" if rules.base.version_id else " (its document is not available)"
        lines.append(f"Regulation followed: {rules.base.title}{missing}")
    for rule in rules.upcoming if rules else []:
        lines.append(f"Not yet in force: {rule.title} (from {rule.effective_from})")
    return lines


# The same facts with today's date, as the model is told them.
def student_line(cohort: Cohort, rules: RuleSet | None, today: date) -> str:
    who, *rest = known_facts(cohort, rules)
    return "\n".join([who, f"Today: {today.isoformat()}", *rest])


# The system rules, then everything about this question as one user message.
def build_messages(
    question: str, student: str, summary: str, passages: list[Context]
) -> list[ChatMessage]:
    system = load_prompt("answer", "answer", 1).render()
    blocks = "\n".join(fenced(number, passage) for number, passage in enumerate(passages, 1))
    user = (
        f"[STUDENT]\n{student}\n\n[CHAT SUMMARY]\n{as_data(summary)}\n\n"
        f"[PASSAGES]\n{blocks}\n\n[QUESTION]\n{as_data(question)}"
    )
    return [ChatMessage(role="system", content=system), ChatMessage(role="user", content=user)]
