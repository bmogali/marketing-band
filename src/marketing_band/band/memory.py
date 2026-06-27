"""Shared, cross-agent memory.

In local mode this is an in-process store; in cloud mode the same operations map
to band.ai's memory tools (``band_store_memory`` / ``band_list_memories``) so the
brand, legal, and claims knowledge is shared across the agent mesh.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"

# Well-known scopes.
SCOPE_BRAND = "brand"
SCOPE_COMPLIANCE = "compliance"
SCOPE_CLAIMS = "claims"
SCOPE_AUDIT = "audit"


def _campaign_scope(campaign_id: str) -> str:
    return f"campaign:{campaign_id}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class MemoryEntry:
    scope: str
    key: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    archived: bool = False
    superseded_by: str | None = None
    id: str = field(default_factory=lambda: f"mem_{uuid.uuid4().hex[:10]}")
    created_at: datetime = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "scope": self.scope,
            "key": self.key,
            "content": self.content,
            "metadata": self.metadata,
            "archived": self.archived,
            "superseded_by": self.superseded_by,
            "created_at": self.created_at.isoformat(),
        }


class SharedMemory:
    def __init__(self) -> None:
        self._entries: dict[str, MemoryEntry] = {}

    # ----- writes ----- #
    def store(self, scope: str, key: str, content: str,
              metadata: dict[str, Any] | None = None) -> MemoryEntry:
        entry = MemoryEntry(scope=scope, key=key, content=content,
                            metadata=metadata or {})
        self._entries[entry.id] = entry
        return entry

    def supersede(self, memory_id: str, content: str) -> MemoryEntry:
        old = self._entries[memory_id]
        new = self.store(old.scope, old.key, content, dict(old.metadata))
        old.superseded_by = new.id
        old.archived = True
        return new

    def archive(self, memory_id: str) -> None:
        if memory_id in self._entries:
            self._entries[memory_id].archived = True

    # ----- reads ----- #
    def get(self, memory_id: str) -> MemoryEntry | None:
        return self._entries.get(memory_id)

    def query(self, scope: str | None = None, text: str | None = None,
              include_archived: bool = False) -> list[MemoryEntry]:
        results = []
        for e in self._entries.values():
            if not include_archived and e.archived:
                continue
            if scope is not None and e.scope != scope:
                continue
            if text is not None and text.lower() not in e.content.lower() \
                    and text.lower() not in e.key.lower():
                continue
            results.append(e)
        return sorted(results, key=lambda e: e.created_at)

    def render(self, scope: str) -> str:
        """Compact text rendering of a scope, for injection into agent prompts."""
        entries = self.query(scope=scope)
        if not entries:
            return "(none on record)"
        return "\n\n".join(f"### {e.key}\n{e.content}" for e in entries)

    def campaign(self, campaign_id: str) -> str:
        return _campaign_scope(campaign_id)

    # ----- seeding ----- #
    def seed_from_knowledge(self, brand_id: str = "default") -> None:
        """Load the bundled brand / compliance / claims knowledge base."""
        seeds = {
            SCOPE_BRAND: ("brand_guidelines.md", "Brand Guidelines"),
            SCOPE_COMPLIANCE: ("compliance_rules.md", "Compliance Rules"),
            SCOPE_CLAIMS: ("claims_library.md", "Claims & Disclosure Library"),
        }
        for scope, (filename, key) in seeds.items():
            path = KNOWLEDGE_DIR / filename
            content = path.read_text(encoding="utf-8") if path.exists() else ""
            self.store(scope, key, content, metadata={"brand_id": brand_id,
                                                      "source": filename})

    def snapshot(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self._entries.values()]
