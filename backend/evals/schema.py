"""One golden case: a question, who asks it and what a right answer holds (EVALS section 4.1)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.corpus.public import Mode, Program

Category = Literal[
    "rules", "fees", "calendar", "hostel", "online_executive", "cohort_trap", "hindi_hinglish",
    "no_answer", "adversarial",
]  # fmt: skip
CaseType = Literal[
    "rule", "fee", "date", "contact", "hinglish", "clarify", "no_answer", "personal", "injection",
    "off_topic", "trick_date", "multi_turn",
]  # fmt: skip
Outcome = Literal["answered", "not_found", "clarify", "personal", "refused"]


class Strict(BaseModel):
    """A misspelled field must fail, not be ignored."""

    model_config = ConfigDict(extra="forbid")


class Cohort(Strict):
    """Who asks; a case without a cohort is one where the student has not said."""

    program: Program
    mode: Mode = "regular"
    joined: int = Field(ge=200801, le=209912)  # YYYYMM


class GoldSpan(Strict):
    """An exact quote of the passage that answers, which outlives any re-chunking."""

    version_id: str
    page: int | None = None
    quote: str = Field(min_length=8)


class Turn(Strict):
    """One earlier message of a multi-turn case."""

    role: Literal["user", "assistant"]
    text: str


class GoldenCase(Strict):
    """One question of the exam. Only verified cases count in the metrics."""

    case_id: str = Field(pattern=r"^[a-z]+(-[a-z]+)*-\d{4}$")
    question: str = Field(min_length=3)
    lang: Literal["en", "hi", "hinglish"]
    cohort: Cohort | None = None
    category: Category
    type: CaseType
    expected_status: Outcome
    must_contain: list[str] = []
    must_not_contain: list[str] = []
    gold_spans: list[GoldSpan] = []
    turns: list[Turn] | None = None
    office: str | None = None
    source: Literal["synthetic", "mined", "production"] = "synthetic"
    status: Literal["draft", "verified"] = "draft"
    reviewer: str | None = None
    verified_at: date | None = None
    expires_with: list[str] = []
    notes: str = ""

    # A case must hold what is needed to score it.
    @model_validator(mode="after")
    def can_be_scored(self) -> "GoldenCase":
        if self.expected_status == "answered" and not (self.gold_spans and self.must_contain):
            raise ValueError("an answered case needs gold_spans and must_contain")
        if self.expected_status in ("not_found", "personal", "refused") and self.gold_spans:
            raise ValueError(f"a {self.expected_status} case has no gold passage")
        if self.expected_status == "not_found" and not self.office:
            raise ValueError("a not_found case names the office to ask")
        if self.status == "verified" and not (self.reviewer and self.verified_at):
            raise ValueError("a verified case names its reviewer and the day")
        if self.type == "multi_turn" and not self.turns:
            raise ValueError("a multi_turn case needs the earlier turns")
        return self
