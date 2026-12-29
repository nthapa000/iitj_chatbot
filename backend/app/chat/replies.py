"""What a question becomes, and the replies that code writes without a model."""

from dataclasses import dataclass, field

from app.chat import cached
from app.chat.events import Citation
from app.corpus.public import Context
from app.generation.public import Source, office_for, say
from app.llm_gateway.public import ChatMessage
from app.understanding.public import Understood

ERP_LINK = "https://erp.iitj.ac.in"


@dataclass(frozen=True)
class Reply:
    """What the student is told, and what comes with it."""

    status: str
    text: str
    citations: list[Citation] = field(default_factory=list)
    clarify: dict | None = None
    office: dict | None = None
    erp_link: str | None = None
    # What wrote the answer, for the message log.
    model: str | None = None
    tokens: dict = field(default_factory=dict)
    cost_usd: float = 0.0
    verified: bool = False  # every citation, number and date was checked (G1)
    draft: str | None = None


@dataclass(frozen=True)
class Prepared:
    """Everything known about one question before its answer is written."""

    conversation_id: str
    question: str
    understood: Understood
    lang: str
    passages: list[Context] = field(default_factory=list)
    messages: list[ChatMessage] = field(default_factory=list)
    reply: Reply | None = None  # set when no answer has to be written
    prepare_ms: int = 0
    given: str = ""  # what code knows about the student, which an answer may repeat
    signal: str | None = None  # why the input guard stopped the message
    degraded: bool = False  # part of the search was lost or left out
    level: int = 0  # how many features were given up (DESIGN section 15)
    stages: dict = field(default_factory=dict)  # milliseconds by stage
    user_id: str | None = None  # None for a guest
    asked: cached.Asked | None = None  # set when the answer may be kept for others
    cache: str | None = None  # exact or semantic, when it was given before


# Messages that are never searched for.
def without_search(understood: Understood, lang: str) -> Reply | None:
    if understood.intent == "chit_chat":
        return Reply("answered", say("chit_chat", lang))
    if understood.intent == "personal":
        return Reply("personal", say("personal", lang), erp_link=ERP_LINK)
    if understood.intent == "off_topic":
        return Reply("blocked", say("off_topic", lang))
    if understood.clarify:
        return Reply("clarify", understood.clarify["question"], clarify=understood.clarify)
    return None


# The documents do not answer: say so and name the office that can.
def not_found(understood: Understood, lang: str) -> Reply:
    office = office_for(understood.standalone, understood.cohort)
    name, email = office["name"], office["email"]
    contact = f"{name} ({email})" if email else name
    return Reply("not_found", say("not_found", lang, contact=contact), office=office)


# A citation is made by code from the passage, never by the model (AGENTS 3.3).
def citation(number: int, passage: Context) -> Citation:
    return Citation(
        n=number,
        chunk_id=str(passage.chunk_id),
        title=passage.title,
        page=passage.page,
        section=passage.section,
        published=passage.published.isoformat() if passage.published else None,
        official_url=passage.url,
    )


# Everything a passage states, as the model was shown it: its heading, its text and its date.
def source_of(passage: Context) -> Source:
    words = "\n".join(filter(None, (passage.title, passage.section, passage.text)))
    return Source(words, passage.published.isoformat() if passage.published else "")
