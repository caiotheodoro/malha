"""Load the vendored SPED spec tables (data/spec/*.json).

One place where "the leiaute" lives. Renderer, parser and L1 validator all
read through here — never re-hardcode a field list elsewhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Wheel-installable: spec tables ship inside the package. The repo copies in
# data/spec remain the editing source; scripts/sync_spec.py copies them here.
SPEC_DIR = Path(__file__).resolve().parent / "spec_data"


@dataclass(frozen=True)
class Field:
    index: int
    code: str
    kind: str  # fixed | date | numeric | text
    required: bool
    fixed: str | None = None
    precision: int | None = None
    length: int | None = None


@dataclass(frozen=True)
class RecordSpec:
    reg_id: str
    description: str
    fields: tuple[Field, ...]

    @property
    def codes(self) -> list[str]:
        return [f.code for f in self.fields]


class Spec:
    def __init__(self, path: Path):
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.provenance = doc["provenance"]
        self.coverage: list[str] = doc["coverage"]
        self.records: dict[str, RecordSpec] = {}
        for reg_id, rec in doc["records"].items():
            fields = tuple(
                Field(
                    index=f["index"],
                    code=f["code"],
                    kind=f["kind"],
                    required=f.get("required", False),
                    fixed=f.get("fixed"),
                    precision=f.get("precision"),
                    length=f.get("length"),
                )
                for f in rec["fields"]
            )
            self.records[reg_id] = RecordSpec(reg_id, rec["description"], fields)

    def __contains__(self, reg_id: str) -> bool:
        return reg_id in self.records

    @classmethod
    def load(cls, name: str) -> Spec:
        return {"ecd": load_ecd, "efd_contrib": load_efd_contrib}[name]()


def load_ecd() -> Spec:
    return Spec(SPEC_DIR / "ecd_v1.json")


def load_efd_contrib() -> Spec:
    return Spec(SPEC_DIR / "efd_contrib_v1.json")


_ECD = load_ecd()
_EFD = load_efd_contrib()
ECD = _ECD
EFD_CONTRIB = _EFD
