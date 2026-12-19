"""The output contract: what a finished triage looks like."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RootCause = Literal[
    "mysql_oom",
    "disk_full",
    "permission_error",
    "config_error",
    "port_conflict",
    "certificate_expired",
    "ssh_bruteforce",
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
    needs_more_evidence: bool = Field(
        description="True only if the logs do not establish the immediate cause of the failure. "
        "An established immediate cause with an unexplained upstream reason is False. "
        "When True, root_cause_category is unknown."
    )
