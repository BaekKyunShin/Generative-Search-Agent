"""Utilities for loading documents and chunking text for retrieval."""
from __future__ import annotations

from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Callable, Iterable, Iterator, List

import re

# Default configuration inspired by project guardrails
DEFAULT_CHUNK_SIZE = 1000
DEFAULT_OVERLAP_RATIO = 0.2


@dataclass(frozen=True)
class ChunkConfig:
    """Configuration for text chunking."""

    chunk_size: int = DEFAULT_CHUNK_SIZE
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO

    def __post_init__(self) -> None:
        if not 800 <= self.chunk_size <= 1200:
            raise ValueError("chunk_size must be between 800 and 1200 characters")
        if not 0.0 <= self.overlap_ratio < 1.0:
            raise ValueError("overlap_ratio must be within [0.0, 1.0)")
        step = self.chunk_size - int(self.chunk_size * self.overlap_ratio)
        if step <= 0:
            raise ValueError("overlap_ratio is too large for the given chunk_size")


def chunk_text(text: str, config: ChunkConfig | None = None) -> List[str]:
    """Split *text* into overlapping chunks according to *config*.

    Leading/trailing whitespace is trimmed per chunk, and empty chunks are dropped.
    """

    if not text:
        return []

    cfg = config or ChunkConfig()
    step = cfg.chunk_size - int(cfg.chunk_size * cfg.overlap_ratio)
    chunks: List[str] = []
    cursor = 0

    while cursor < len(text):
        window = text[cursor : cursor + cfg.chunk_size]
        cleaned = window.strip()
        if cleaned:
            chunks.append(cleaned)
        cursor += step

    return chunks


def _read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _read_markdown(path: Path) -> str:
    return _read_text_file(path)


def _read_html(path: Path) -> str:
    raw_html = _read_text_file(path)
    # Strip HTML tags in a lightweight fashion without external dependencies.
    text = re.sub(r"<[^>]+>", " ", raw_html)
    # Collapse whitespace for cleaner chunks.
    text = re.sub(r"\s+", " ", text)
    return unescape(text).strip()


def _read_pdf(path: Path) -> str:
    try:
        import fitz  # type: ignore
    except ImportError as exc:  # pragma: no cover - defensive guard
        raise RuntimeError(
            "pymupdf (fitz) is required to extract text from PDFs. Ensure dependencies are installed."
        ) from exc

    text_parts: List[str] = []
    with fitz.open(path) as doc:  # type: ignore[attr-defined]
        for page in doc:
            text_parts.append(page.get_text("text"))
    return "\n".join(text_parts)


READERS: dict[str, Callable[[Path], str]] = {
    ".txt": _read_text_file,
    ".md": _read_markdown,
    ".markdown": _read_markdown,
    ".html": _read_html,
    ".htm": _read_html,
    ".pdf": _read_pdf,
}


def extract_text_from_file(path: Path) -> str:
    """Extract raw text content from *path*. Unsupported types raise *ValueError*."""

    if not path.exists():
        raise FileNotFoundError(path)

    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise ValueError(f"Unsupported file extension: {path.suffix}")

    return reader(path)


def iter_chunks_from_paths(paths: Iterable[Path], config: ChunkConfig | None = None) -> Iterator[str]:
    """Yield chunks for each file in *paths*."""

    for file_path in paths:
        text = extract_text_from_file(file_path)
        for chunk in chunk_text(text, config=config):
            yield chunk
