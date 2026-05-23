"""crmmy schema.

Records are markdown files with YAML frontmatter. Frontmatter parses into these
Pydantic models; the markdown body is free-form notes. Validation here IS the
data-integrity check: bad dates, invalid enums, missing required fields, and
unknown keys all fail the build.

This file is meant to be EDITED. The Deal / Contact models below are a sensible
sales-CRM default; change the fields and enums to fit your domain.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Stage(str, Enum):
    top_lead = "top-lead"
    stage_1 = "stage-1"
    stage_2 = "stage-2"
    stage_3 = "stage-3"
    stage_4 = "stage-4"
    channel = "channel"
    closed_won = "closed-won"
    closed_lost = "closed-lost"


class ContactStatus(str, Enum):
    prospect = "prospect"
    active = "active"
    champion = "champion"
    customer = "customer"
    dormant = "dormant"
    partner = "partner"


class Deal(BaseModel):
    # extra="forbid" turns a typo'd frontmatter key into a build failure (the lint).
    model_config = ConfigDict(extra="forbid")

    type: str = "deal"
    company: str
    link: Optional[str] = None  # any path or URL: a folder of docs, a CRM page, etc.
    stage: Stage
    status: Optional[str] = None
    value: Optional[str] = None
    owner: Optional[str] = None
    champion: Optional[str] = None       # contact slug
    contacts: list[str] = Field(default_factory=list)  # contact slugs
    last_contact: Optional[date] = None
    next_touch: Optional[date] = None
    next_action: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    ref: Optional[str] = None            # external system id, reserved

    slug: Optional[str] = None           # set by build from filename


class Contact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = "contact"
    name: str
    email: Optional[str] = None
    company: Optional[str] = None
    role: Optional[str] = None
    status: ContactStatus = ContactStatus.prospect
    owner: Optional[str] = None
    deals: list[str] = Field(default_factory=list)  # deal slugs
    last_contact: Optional[date] = None
    next_touch: Optional[date] = None
    source: Optional[str] = None
    tags: list[str] = Field(default_factory=list)

    slug: Optional[str] = None


# Edit these two to relabel/reorder the pipeline columns on the dashboard.
STAGE_ORDER = ["top-lead", "stage-1", "stage-2", "stage-3", "stage-4",
               "channel", "closed-won", "closed-lost"]
STAGE_LABEL = {
    "top-lead": "Top Leads", "stage-1": "Stage 1", "stage-2": "Stage 2",
    "stage-3": "Stage 3", "stage-4": "Stage 4", "channel": "Channel",
    "closed-won": "Closed Won", "closed-lost": "Closed Lost",
}
CLOSED_STAGES = {"closed-won", "closed-lost"}
