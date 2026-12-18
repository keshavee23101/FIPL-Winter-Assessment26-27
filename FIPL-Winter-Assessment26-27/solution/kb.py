"""Knowledge base: load past tickets and module notes into Source records.

The knowledge base has two source types (see data/README.md):
  * past tickets  -> id like "T-10001"      (source_type "ticket")
  * module notes  -> id like "MOD-FINANCE"  (source_type "module_note")

Only these IDs may ever be cited (R3: never cite a source that does not exist).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List

from . import config, textutil


@dataclass
class Source:
    """One citable knowledge-base item (a past ticket or a module note)."""
    id: str
    source_type: str          # "ticket" | "module_note"
    module: str | None        # best-known module for this source
    title: str                # subject / module name
    text: str                 # full searchable text
    tokens: List[str] = field(default_factory=list)
    error_codes: List[str] = field(default_factory=list)
    # Ticket-only extras (empty for module notes):
    resolved_by_role: str | None = None
    root_cause: str | None = None
    solution: str | None = None
    resolution_steps: List[str] = field(default_factory=list)
    config_keys: List[str] = field(default_factory=list)


def _module_from_errcodes(codes: List[str]) -> str | None:
    for c in codes:
        prefix = c.split("-", 1)[0]
        if prefix in config.ERRCODE_PREFIX_MODULE:
            return config.ERRCODE_PREFIX_MODULE[prefix]
    return None


def load_past_tickets(path) -> List[Source]:
    data = json.loads(open(path, encoding="utf-8").read())
    sources: List[Source] = []
    for t in data:
        text_parts = [
            t.get("subject", ""),
            t.get("description", ""),
            t.get("attachments_text") or "",
            t.get("root_cause") or "",
            t.get("solution") or "",
            " ".join(t.get("resolution_steps") or []),
            " ".join(t.get("error_codes") or []),
            " ".join(t.get("config_keys") or []),
        ]
        text = "\n".join(p for p in text_parts if p)
        codes = t.get("error_codes") or textutil.error_codes(text)
        # Trust the portal module only as a fall-back; prefer the error-code
        # prefix, which is the reliable signal in this data.
        module = _module_from_errcodes(codes) or t.get("module")
        sources.append(Source(
            id=t["ticket_id"],
            source_type="ticket",
            module=module,
            title=t.get("subject", ""),
            text=text,
            tokens=textutil.tokenize(text),
            error_codes=codes,
            resolved_by_role=t.get("resolved_by_role"),
            root_cause=t.get("root_cause"),
            solution=t.get("solution"),
            resolution_steps=t.get("resolution_steps") or [],
            config_keys=t.get("config_keys") or [],
        ))
    return sources


def load_module_notes() -> List[Source]:
    sources: List[Source] = []
    for module in config.MODULES:
        p = config.MODULES_DIR / f"{module}.txt"
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        sources.append(Source(
            id=config.MODULE_NOTE_IDS[module],
            source_type="module_note",
            module=module,
            title=f"{module} module notes",
            text=text,
            tokens=textutil.tokenize(text),
            error_codes=textutil.error_codes(text),
        ))
    return sources


class KnowledgeBase:
    """All citable sources plus lookups used by retrieval and classification."""

    def __init__(self, sources: List[Source]):
        self.sources = sources
        self.by_id: Dict[str, Source] = {s.id: s for s in sources}
        self.valid_ids = set(self.by_id)

    @classmethod
    def build(cls, past_tickets_path=config.DEFAULT_PAST_TICKETS) -> "KnowledgeBase":
        return cls(load_past_tickets(past_tickets_path) + load_module_notes())

    def exists(self, source_id: str) -> bool:
        return source_id in self.valid_ids
