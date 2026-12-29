"""The source allow-list, office contacts and exclusion patterns (PR 2.1.5).

The YAML files in data/sources/ are checked here, and the sources are copied into the
`sources` table. Contacts and exclusions are only validated; later PRs read them.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.tables import sources as sources_table

# Hosts the crawler may ever visit (DATASET section 1); subdomains of these are allowed too.
ALLOWED_HOSTS = ("iitj.ac.in", "nirfindia.org")
# Office emails are published on the institute's own domain only.
OFFICE_EMAIL_DOMAIN = "@iitj.ac.in"
# Columns a reload may change; robots_ok and last_crawl_at belong to the crawler.
FILE_OWNED_COLUMNS = ("base_url", "office", "crawl_plan", "seeds", "authority_default", "enabled")


# Check that a URL is https and on an allow-listed host; return it unchanged.
def check_allowed_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    on_list = any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)
    if parsed.scheme != "https" or not on_list:
        raise ValueError(f"{url} is not an https URL on the allow-list {ALLOWED_HOSTS}")
    return url


class SourceEntry(BaseModel):
    """One entry of sources.yaml (DESIGN section 9.1, table `sources`)."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(pattern=r"^[a-z0-9-]+$")
    base_url: str
    office: str
    crawl_plan: Literal["notices", "pages", "full"]
    seeds: list[str] = Field(min_length=1)
    authority_default: int = Field(ge=1, le=4)
    enabled: bool = True

    # The base URL must be on the allow-list.
    @field_validator("base_url")
    @classmethod
    def base_url_is_allowed(cls, url: str) -> str:
        return check_allowed_url(url)

    # A seed is a path under base_url; a full URL or a ".." would leave the allow-list.
    @field_validator("seeds")
    @classmethod
    def seeds_stay_under_base_url(cls, seeds: list[str]) -> list[str]:
        for seed in seeds:
            parsed = urlparse(seed)
            climbs_out = ".." in parsed.path.split("/")
            if parsed.scheme or parsed.netloc or climbs_out or seed.startswith("//"):
                raise ValueError(f"seed must be a path under base_url, not {seed!r}")
        return seeds


class OfficeEmail(BaseModel):
    """A published office address; `address` is null until someone has confirmed it."""

    model_config = ConfigDict(extra="forbid")

    label: str
    address: str | None

    # Only addresses on the institute's domain, written in lower case without spaces.
    @field_validator("address")
    @classmethod
    def address_is_an_office_address(cls, address: str | None) -> str | None:
        if address is not None and not (
            address == address.lower().strip() and address.endswith(OFFICE_EMAIL_DOMAIN)
        ):
            raise ValueError(f"address must be lower case and end with {OFFICE_EMAIL_DOMAIN}")
        return address


class ContactOffice(BaseModel):
    """One office of contacts.yaml, used for the NOT_FOUND card (PR 5.2.3)."""

    model_config = ConfigDict(extra="forbid")

    office: str
    name: str
    topics: list[str]
    emails: list[OfficeEmail]
    source_url: str
    verified: bool = False
    note: str | None = None

    # The page the address was read from must be on the allow-list too.
    @field_validator("source_url")
    @classmethod
    def source_url_is_allowed(cls, url: str) -> str:
        return check_allowed_url(url)


class Exclusion(BaseModel):
    """A regular expression for documents we never index, with the reason (DATASET section 6)."""

    model_config = ConfigDict(extra="forbid")

    pattern: str
    reason: str

    # The pattern must compile, so a typo fails at load time and not during a crawl.
    @field_validator("pattern")
    @classmethod
    def pattern_compiles(cls, pattern: str) -> str:
        try:
            re.compile(pattern)
        except re.error as error:
            raise ValueError(f"not a valid regular expression ({error}): {pattern}") from error
        return pattern


class Exclusions(BaseModel):
    """exclusions.yaml: what is never crawled, and what is crawled but not indexed."""

    model_config = ConfigDict(extra="forbid")

    url_patterns: list[Exclusion]
    index_url_patterns: list[Exclusion]


# Read a YAML file, turning a syntax error into a message that names the file.
def read_yaml(path: Path) -> object:
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{Path(path).name}: invalid YAML: {error}") from error


# Validate raw YAML data against a model, naming the file in the error.
def validate_items[ModelT: BaseModel](model: type[ModelT], data: object, path: Path) -> ModelT:
    try:
        return model.model_validate(data)
    except ValidationError as error:
        raise ValueError(f"{Path(path).name}: {error}") from error


# Load and check sources.yaml; ids must be unique.
def load_sources(path: Path) -> list[SourceEntry]:
    entries = [validate_items(SourceEntry, item, path) for item in read_yaml(path) or []]
    if not entries:
        raise ValueError(f"{Path(path).name}: no sources listed")
    ids = [entry.source_id for entry in entries]
    duplicates = sorted({source_id for source_id in ids if ids.count(source_id) > 1})
    if duplicates:
        raise ValueError(f"{Path(path).name}: duplicate source_id {duplicates}")
    return entries


# Load and check contacts.yaml.
def load_contacts(path: Path) -> list[ContactOffice]:
    return [validate_items(ContactOffice, item, path) for item in read_yaml(path) or []]


# Load and check exclusions.yaml.
def load_exclusions(path: Path) -> Exclusions:
    return validate_items(Exclusions, read_yaml(path), path)


# Copy the sources into the table; a reload changes only what the file owns (idempotent).
# A source no longer in the file is disabled, not deleted, so the crawler stops visiting it.
async def upsert_sources(engine: AsyncEngine, entries: list[SourceEntry]) -> None:
    if not entries:
        return
    rows = [entry.model_dump() | {"robots_ok": False} for entry in entries]
    statement = pg_insert(sources_table).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=["source_id"],
        set_={column: statement.excluded[column] for column in FILE_OWNED_COLUMNS},
    )
    disable_removed = (
        update(sources_table)
        .where(sources_table.c.source_id.not_in([entry.source_id for entry in entries]))
        .values(enabled=False)
    )
    async with engine.begin() as connection:
        await connection.execute(statement)
        await connection.execute(disable_removed)


# Read the enabled sources back from the database (the crawl plans and the crawler use these).
async def enabled_sources(engine: AsyncEngine) -> list[SourceEntry]:
    query = (
        select(*(sources_table.c[name] for name in SourceEntry.model_fields))
        .where(sources_table.c.enabled.is_(True))
        .order_by(sources_table.c.source_id)
    )
    async with engine.connect() as connection:
        rows = (await connection.execute(query)).mappings().all()
    return [SourceEntry(**row) for row in rows]


# Record that a source was crawled: the time, and that robots.txt was checked on the way.
async def mark_crawled(engine: AsyncEngine, source_id: str) -> None:
    statement = (
        update(sources_table)
        .where(sources_table.c.source_id == source_id)
        .values(last_crawl_at=func.now(), robots_ok=True)
    )
    async with engine.begin() as connection:
        await connection.execute(statement)


@dataclass(frozen=True)
class CrawlTime:
    """When a source was last crawled, and how often it should be."""

    source_id: str
    authority: int
    plan: str
    last_crawl_at: datetime


# Every enabled source that has been crawled at least once.
async def crawl_times(engine: AsyncEngine) -> list[CrawlTime]:
    columns = sources_table.c
    statement = (
        select(columns.source_id, columns.authority_default, columns.crawl_plan)
        .add_columns(columns.last_crawl_at)
        .where(columns.enabled, columns.last_crawl_at.is_not(None))
        .order_by(columns.source_id)
    )
    async with engine.connect() as connection:
        return [CrawlTime(*row) for row in await connection.execute(statement)]
