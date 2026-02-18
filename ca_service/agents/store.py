"""
Agent store — persists managed agent metadata to a local JSON file.

Tracks the mapping between our agent IDs and CA API resource names,
along with context snapshots and timestamps.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class AgentStore:
    """Simple JSON-file backed agent metadata store."""

    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        self._agents: dict[str, dict] = {}

    def load(self):
        """Load agent metadata from disk."""
        if self.file_path.exists():
            try:
                self._agents = json.loads(self.file_path.read_text())
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Failed to load agent store: %s", e)
                self._agents = {}
        else:
            self._agents = {}

    def save(self):
        """Persist agent metadata to disk."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_path.write_text(json.dumps(self._agents, indent=2, default=str))

    def get(self, agent_id: str) -> Optional[dict]:
        return self._agents.get(agent_id)

    def list_all(self) -> list[dict]:
        return [
            {"agent_id": k, **v}
            for k, v in self._agents.items()
        ]

    def upsert(
        self,
        agent_id: str,
        resource_name: str,
        description: str = "",
        context_stats: Optional[dict] = None,
        config: Optional[dict] = None,
    ):
        now = datetime.now(timezone.utc).isoformat()
        existing = self._agents.get(agent_id, {})
        self._agents[agent_id] = {
            "resource_name": resource_name,
            "description": description,
            "context_stats": context_stats or {},
            "config": config or existing.get("config", {}),
            "created_at": existing.get("created_at", now),
            "updated_at": now,
        }
        self.save()

    def delete(self, agent_id: str) -> bool:
        if agent_id in self._agents:
            del self._agents[agent_id]
            self.save()
            return True
        return False
