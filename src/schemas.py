"""The output contract: what a finished triage looks like."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

RootCause = Literal[
    "mysql_oom",
    "disk_full",
    "permission_error",
    "config_error",
    "port_conflict",
    "certificate_expired",
    "other",
    "unknown",
]


class EvidenceCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    line_number: int
    excerpt: str


class IncidentReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_cause_category: RootCause
    severity: Literal["low", "medium", "high", "critical"]
    summary: str
    evidence_citations: list[EvidenceCitation]
    recommended_fix: str
    needs_more_evidence: bool
