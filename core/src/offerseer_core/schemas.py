"""Request bodies for the applications API, with their validation rules."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .stages import is_stage

Channel = Literal["job_board", "company_site", "referral", "recruiter", "network"]
WorkMode = Literal["onsite", "hybrid", "remote"]
RecruiterType = Literal["in_house", "agency"]


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


class ApplicationFields(BaseModel):
    company: str | None = Field(default=None, max_length=200)
    role_title: str = Field(max_length=200)
    channel: Channel
    job_board: str | None = Field(default=None, max_length=100)
    referrer_name: str | None = Field(default=None, max_length=200)
    recruiter_name: str | None = Field(default=None, max_length=200)
    recruiter_organisation: str | None = Field(default=None, max_length=200)
    recruiter_type: RecruiterType | None = None
    client_disclosed: bool = True
    location: str | None = Field(default=None, max_length=200)
    work_mode: WorkMode | None = None
    job_url: str | None = Field(default=None, max_length=2000)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=20000)
    applied_on: date | None = None

    @field_validator(
        "company", "role_title", "job_board", "referrer_name", "recruiter_name", "recruiter_organisation",
        "location", mode="before",
    )  # fmt: skip
    @classmethod
    def _strip(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("notes", "job_url", mode="before")
    @classmethod
    def _strip_keep_lines(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("job_url")
    @classmethod
    def _http_only(cls, v: str | None) -> str | None:
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("job link must start with http:// or https://")
        return v

    @field_validator("applied_on")
    @classmethod
    def _not_future(cls, v: date | None) -> date | None:
        if v and v > date.today():
            raise ValueError("date applied can't be in the future")
        return v

    @model_validator(mode="after")
    def _rules(self):
        if not self.role_title:
            raise ValueError("role is required")
        if self.channel != "recruiter":
            self.recruiter_type = None
            self.client_disclosed = True
        undisclosed = self.channel == "recruiter" and self.recruiter_type == "agency" and not self.client_disclosed
        if not undisclosed and not self.company:
            raise ValueError("company is required (unless an agency recruiter hasn't named the employer yet)")
        if undisclosed and not self.recruiter_organisation:
            raise ValueError("agency name is required when the employer isn't disclosed")
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("salary minimum is above the maximum")
        return self


class ApplicationCreate(ApplicationFields):
    stage: str = "Applied"
    stage_on: date | None = None  # when it reached that stage; defaults to the date applied, then today

    @field_validator("stage")
    @classmethod
    def _valid_stage(cls, v: str) -> str:
        if not is_stage(v):
            raise ValueError(f"unknown stage: {v}")
        return v

    @field_validator("stage_on")
    @classmethod
    def _stage_not_future(cls, v: date | None) -> date | None:
        if v and v > date.today():
            raise ValueError("stage date can't be in the future")
        return v


class MoveRequest(BaseModel):
    to_stage: str
    occurred_on: date | None = None
    note: str | None = Field(default=None, max_length=2000)
    correction: bool = False  # "fix a mistake": any stage, replaces the latest move


class NoteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    occurred_on: date | None = None


class MergeRequest(BaseModel):
    merge_ids: list[str] = Field(min_length=1, max_length=20)  # folded into the application in the URL
    company: str | None = Field(default=None, max_length=200)  # override: which name to keep
    role_title: str | None = Field(default=None, max_length=200)


class IdsRequest(BaseModel):
    ids: list[str] = Field(min_length=2, max_length=20)


class GhostingSettings(BaseModel):
    after_apply_days: int = Field(default=30, ge=1, le=365)
    after_interview_days: int = Field(default=14, ge=1, le=365)
