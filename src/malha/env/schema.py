"""Episode schema for `auditoria` mode. Structured, machine-checkable actions.

The agent sees the filing set as a virtual filesystem and calls tools; it
never sees truth/, defects.json, or the engine internals.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    file: str                       # 'ecd.txt' | 'efd_contrib.txt' | 'docs/nfe/X.xml'
    record: str                     # 'I250' | 'C100' | '0150' | 'NFe' ...
    key: str = ""                   # num_lcto / num_doc / cod_part ...
    line: int | None = None


class Finding(BaseModel):
    defect_class: str
    citations: list[Citation]
    detail: str = ""
    receipt_ids: list[str] = Field(default_factory=list)   # v2 provenance


class Action(BaseModel):
    kind: Literal["list_records", "read_document", "query_records",
                  "run_check", "flag_finding", "submit",
                  "sql_query", "inspect_scan", "ledger_summary",
                  "adjudicate_warning"]
    args: dict = Field(default_factory=dict)


class Observation(BaseModel):
    ok: bool
    result: str


class EpisodeResult(BaseModel):
    world_id: str
    arm: str
    findings: list[Finding]
    n_tool_calls: int
    submitted: bool
    n_rejected: int = 0
