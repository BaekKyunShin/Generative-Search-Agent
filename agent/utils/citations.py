"""Citation validation helpers."""
from __future__ import annotations

import re
from typing import Mapping, Sequence

REQUIRED_KEYS = {"id", "title", "source", "loc", "score"}
CITATION_TAG_PATTERN = re.compile(r"\[(\d+)\]")


def validate_citation_schema(citation: Mapping[str, object]) -> None:
    """Validate a single citation mapping.

    Raises:
        ValueError: If required keys/types are missing or invalid.
    """

    missing = REQUIRED_KEYS - set(citation.keys())
    if missing:
        raise ValueError(f"Citation missing keys: {sorted(missing)}")

    identifier = citation["id"]
    if not isinstance(identifier, int) or identifier <= 0:
        raise ValueError("Citation 'id' must be a positive integer")

    title = citation["title"]
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Citation 'title' must be a non-empty string")

    source = citation["source"]
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Citation 'source' must be a non-empty string")

    loc = citation["loc"]
    if loc is not None and not isinstance(loc, str):
        raise ValueError("Citation 'loc' must be a string or null")

    score = citation["score"]
    if not isinstance(score, (int, float)):
        raise ValueError("Citation 'score' must be numeric")


def validate_citations(citations: Sequence[Mapping[str, object]]) -> None:
    """Ensure the sequence of citations is valid and ids do not collide."""

    seen_ids: set[int] = set()
    for citation in citations:
        validate_citation_schema(citation)
        identifier = citation["id"]
        if identifier in seen_ids:
            raise ValueError(f"Duplicate citation id detected: {identifier}")
        seen_ids.add(identifier)


def extract_citation_ids_from_text(text: str) -> list[int]:
    """Return all citation references (e.g. `[1]`) found in *text*."""

    return [int(match) for match in CITATION_TAG_PATTERN.findall(text)]


def citations_align_with_text(text: str, citations: Sequence[Mapping[str, object]]) -> bool:
    """Check that text and citations align one-to-one.

    Returns:
        bool: True when all citations exist and are referenced exactly once.
    """

    try:
        validate_citations(citations)
    except ValueError:
        return False

    referenced_ids = extract_citation_ids_from_text(text)
    if not referenced_ids and citations:
        return False

    if len(referenced_ids) != len(set(referenced_ids)):
        # Duplicate references found in the text.
        return False

    citation_ids = [citation["id"] for citation in citations]
    if sorted(referenced_ids) != sorted(citation_ids):
        return False

    # Maintain sequential order (e.g. [1][2][3]) to detect gaps such as [1][3].
    if referenced_ids != sorted(referenced_ids):
        return False

    return True
