"""Which regulation and amendments a student follows (D-058).

`data/sources/rule_register.yaml` says who each rule is for. `make sources` copies its rules to the
table `rules`, and `resolve_rules` finds the document of each rule in the index.
"""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.index_choice import INDEXABLE_RULES
from app.corpus.sources import check_allowed_url, read_yaml, validate_items


class RulesNotLoadedError(LookupError):
    """The table of rules is empty: no search may guess which regulation applies."""


Program = Literal["BTech", "BS", "MTech", "MSc", "MBA", "MDes", "PhD", "PGD", "Other"]
Mode = Literal["regular", "executive"]
# The rest of the document types is found by the label rules of the clean stage.
RegisterType = Literal["regulation", "amendment", "calendar", "policy"]
RULE_TYPES = ("regulation", "amendment")
JoiningMonth = Annotated[int, Field(ge=200801, le=209912)]  # YYYYMM

SAVE_RULE = """
    insert into rules (rule_id, sha256, page, doc_type, title, applies_to, effective_from)
    values (:id, :sha256, :page, :doc_type, :title, cast(:applies_to as jsonb), :effective_from)
"""
# Every rule, also when its document is retired, waits for review or was never stored.
FIND_RULES = f"""
    with indexed as (
        select v.version_id, v.sha256, d.url_key
        from document_versions v join documents d on d.doc_id = v.doc_id
        where v.version_id in ({INDEXABLE_RULES})
    )
    select r.rule_id, r.title, r.doc_type, r.applies_to, r.effective_from, indexed.version_id
    from rules r
    left join indexed on indexed.sha256 = r.sha256 or indexed.url_key = r.page
    order by r.rule_id
"""


class AppliesTo(BaseModel):
    """The students a document is for (DESIGN section 7.2). Empty or null means everyone."""

    programs: list[Program] = Field(default_factory=list)
    mode: list[Mode] = Field(default_factory=list)
    enrolled_from: JoiningMonth | None = None
    enrolled_to: JoiningMonth | None = None

    # The last two digits are a month, and the range is not empty.
    @model_validator(mode="after")
    def months_are_valid(self) -> "AppliesTo":
        months = [month for month in (self.enrolled_from, self.enrolled_to) if month]
        if any(not 1 <= month % 100 <= 12 for month in months) or months != sorted(months):
            raise ValueError(f"not a range of joining months (YYYYMM): {months}")
        return self

    def includes(self, program: str, joined: int) -> bool:
        is_program = not self.programs or program in self.programs
        return is_program and (self.enrolled_from or 0) <= joined <= (self.enrolled_to or 999999)


class RegisterEntry(AppliesTo):
    """One document of rule_register.yaml, known by its file hash or by its web address."""

    model_config = ConfigDict(extra="forbid")

    id: str
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    page: str | None = None  # the `url_key` of a web page
    doc_type: RegisterType
    title: str
    effective_from: date | None = None
    # Words that must all be in the text.
    quotes: list[Annotated[str, Field(min_length=5)]] = Field(min_length=1)
    source: str

    @field_validator("source")
    @classmethod
    def source_is_allowed(cls, url: str) -> str:
        return check_allowed_url(url)

    # A regulation without a programme would become the regulation of every student.
    @model_validator(mode="after")
    def entry_is_complete(self) -> "RegisterEntry":
        if bool(self.sha256) == bool(self.page):
            raise ValueError(f"{self.id}: give a sha256 or a page, not both")
        if self.doc_type == "regulation" and not self.programs:
            raise ValueError(f"{self.id}: a regulation names its programs")
        if self.doc_type in RULE_TYPES and self.mode:
            raise ValueError(f"{self.id}: resolve_rules knows no mode, so a rule cannot have one")
        return self

    @property
    def applies_to(self) -> AppliesTo:
        return AppliesTo(**self.model_dump(include=set(AppliesTo.model_fields)))


# Load and check rule_register.yaml; every id and every document is listed once.
def load_rule_register(path: Path) -> list[RegisterEntry]:
    entries = [validate_items(RegisterEntry, item, path) for item in read_yaml(path) or []]
    for names in ([entry.id for entry in entries], [e.sha256 or e.page for e in entries]):
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ValueError(f"{Path(path).name}: listed twice: {repeated}")
    return entries


# The entry of a stored file or of a web page, if it has one.
def find_entry(register: list[RegisterEntry], sha256: str, page: str) -> RegisterEntry | None:
    return next((entry for entry in register if sha256 == entry.sha256 or page == entry.page), None)


@dataclass(frozen=True)
class Rule:
    """A regulation or amendment. Without a `version_id` its document is not in the index now:
    name the rule and its office, and never answer from an older one."""

    rule_id: str
    title: str
    doc_type: str
    applies_to: AppliesTo
    effective_from: date | None
    version_id: str | None = None


@dataclass(frozen=True)
class RuleSet:
    """What a student follows. Without a `base` we have no regulation for the programme."""

    base: Rule | None
    amendments: list[Rule] = field(default_factory=list)
    upcoming: list[Rule] = field(default_factory=list)  # amendments that start after today


# The newest regulation that had started when the student joined, and the amendments to it.
def choose_rules(rules: list[Rule], program: str, joined: int, today: date) -> RuleSet:
    mine = [rule for rule in rules if rule.applies_to.includes(program, joined)]
    regulations = [rule for rule in mine if rule.doc_type == "regulation"]
    base = max(regulations, key=lambda rule: rule.applies_to.enrolled_from or 0, default=None)
    amendments = [rule for rule in mine if rule.doc_type == "amendment"]
    amendments.sort(key=lambda rule: rule.effective_from or date.min)
    in_force = [rule for rule in amendments if (rule.effective_from or date.min) <= today]
    return RuleSet(base, in_force, [rule for rule in amendments if rule not in in_force])


# Copy the regulations and amendments of the register to the database, in place of the old ones.
async def save_rule_register(engine: AsyncEngine, register: list[RegisterEntry]) -> None:
    rows = [
        entry.model_dump(include={"id", "sha256", "page", "doc_type", "title", "effective_from"})
        | {"applies_to": json.dumps(entry.applies_to.model_dump())}
        for entry in register
        if entry.doc_type in RULE_TYPES
    ]
    async with engine.begin() as connection:
        await connection.execute(text("delete from rules"))
        await connection.execute(text(SAVE_RULE), rows)


# The rules of a cohort, each with its document in the index.
async def resolve_rules(engine: AsyncEngine, program: str, joined: int, today: date) -> RuleSet:
    async with engine.connect() as connection:
        rows = (await connection.execute(text(FIND_RULES))).all()
    if not rows:
        raise RulesNotLoadedError("the table `rules` is empty: run `make sources`")
    rules = [Rule(**{**row._mapping, "applies_to": AppliesTo(**row.applies_to)}) for row in rows]
    return choose_rules(rules, program, joined, today)
