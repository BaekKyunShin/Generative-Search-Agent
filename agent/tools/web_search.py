"""Web search stub module.

This file exposes the same interface expected by the planner/RAG pipeline but
intentionally leaves the external API integration as a TODO.
"""
from __future__ import annotations

from datetime import datetime
from typing import List


def search(query: str, k: int = 5) -> List[dict[str, object]]:
    """Stub web search.

    TODO: Integrate a real web search provider (e.g., Brave, Bing, SerpAPI) here.
    The return payload should contain `title`, `summary`, `url`, `timestamp`,
    `snippet`, and `score` fields for downstream grounding.
    """

    now = datetime.utcnow().isoformat() + "Z"
    return [
        {
            "title": "Web search not yet connected",
            "summary": "Replace this stub with a real web search integration.",
            "url": "",
            "timestamp": now,
            "snippet": "",
            "score": 0.0,
        }
        for _ in range(min(k, 1))
    ]


__all__ = ["search"]
