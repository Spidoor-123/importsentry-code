"""Typed result objects shared by every part of ImportSentry."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Verdict(StrEnum):
    ALLOW = "ALLOW"
    WARN = "WARN"
    BLOCK = "BLOCK"


class PackageMetadata(BaseModel):
    """What the registry says about one package. Collected without installing it."""

    ecosystem: str = "pypi"
    requested_name: str
    name: str  # PEP 503 normalised
    exists: bool | None  # None = could not verify (network error)
    error: str | None = None
    project_status: str | None = None  # active / archived / quarantined / deprecated
    latest_version: str | None = None
    first_release: datetime | None = None
    latest_release: datetime | None = None
    n_releases: int = 0
    n_yanked_files: int = 0
    owners: list[str] = Field(default_factory=list)
    summary: str = ""
    description_length: int = 0
    project_urls: dict[str, str] = Field(default_factory=dict)
    latest_has_wheel: bool | None = None
    downloads_last_month: int | None = None
    collected_at: datetime


class CheckResult(BaseModel):
    """The one JSON shape that the CLI, VS Code extension and GitHub Action all return."""

    package: str
    ecosystem: str = "pypi"
    action: str = "add"  # "add" or "update"
    from_version: str | None = None
    to_version: str | None = None
    verdict: Verdict
    risk_score: float | None = None
    reasons: list[str] = Field(default_factory=list)
    breaking_changes: list[dict] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list)
