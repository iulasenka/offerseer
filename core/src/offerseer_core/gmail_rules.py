"""Import rules for Gmail, and the Gmail search query they become (DESIGN.md 3.2).

Only emails matching the query are ever downloaded. You can also replace the query entirely
("Advanced: edit as a Gmail search").
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from pydantic import BaseModel, Field, field_validator

# Hiring systems (applicant tracking systems) that send application emails.
ATS_DOMAINS = (
    "greenhouse.io", "greenhouse-mail.io", "lever.co", "myworkday.com", "workday.com", "ashbyhq.com",
    "smartrecruiters.com", "icims.com", "jobvite.com", "bamboohr.com", "breezy.hr", "workable.com",
    "recruitee.com", "teamtailor.com", "personio.com", "successfactors.com", "taleo.net", "jazzhr.com",
)  # fmt: skip

KEYWORDS = (
    "application", "applying", "applied", "interview", "offer", "unfortunately", '"next steps"',
    "recruiter", "candidate", "position", "role",
)  # fmt: skip

_LABEL = re.compile(r"^[\w ./&-]{1,100}$")


def default_since(today: date | None = None) -> date:
    return (today or date.today()) - timedelta(days=120)


class GmailRules(BaseModel):
    since: date = Field(default_factory=default_since)
    from_hiring_systems: bool = True
    keywords: bool = True
    label: str | None = None  # e.g. "JobSearch": everything with this Gmail label
    skip_promotions: bool = True  # job alerts, newsletters (Gmail's Promotions and Social tabs)
    custom_query: str | None = Field(default=None, max_length=2000)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str | None) -> str | None:
        v = (v or "").strip() or None
        if v and not _LABEL.match(v):
            raise ValueError("label may contain letters, digits, spaces and . / & - _")
        return v

    @field_validator("custom_query")
    @classmethod
    def _custom(cls, v: str | None) -> str | None:
        v = " ".join((v or "").split()) or None
        if v and '"' in v and v.count('"') % 2:
            raise ValueError("the Gmail search has an unmatched quote")
        return v


def build_query(rules: GmailRules) -> str:
    """The Gmail search (X-GM-RAW) for these rules."""
    if rules.custom_query:
        return rules.custom_query
    parts = []
    if rules.from_hiring_systems:
        parts.append("from:(" + " OR ".join(ATS_DOMAINS) + ")")
    if rules.keywords:
        parts.append("subject:(" + " OR ".join(KEYWORDS) + ")")
    if rules.label:
        label = rules.label.replace(" ", "-")  # Gmail search uses dashes for spaces in labels
        parts.append(f"label:{label}")
    if not parts:
        raise ValueError("choose at least one rule, or write a Gmail search")
    query = f"after:{rules.since:%Y/%m/%d} ({' OR '.join(parts)})"
    if rules.skip_promotions:
        query += " -category:promotions -category:social"
    return query
