"""Local file-system retriever powered by Chroma and sentence-transformers."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Iterable, List, Mapping

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict
from tqdm import tqdm

import chromadb
# Chroma exceptions/APIs can change across versions. Avoid version-specific
# exception imports and use get_or_create where possible.
from chromadb.utils import embedding_functions

from agent.utils.chunk import ChunkConfig, chunk_text, extract_text_from_file

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

COLLECTION_NAME = "local_documents"
SUPPORTED_EXTENSIONS = {".txt", ".md", ".markdown", ".html", ".htm", ".pdf"}


class EnvSettings(BaseSettings):
    INDEX_DIR: str = "./index"
    EMBEDDING_MODEL: str = "sentence-transformers/all-mpnet-base-v2"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


SETTINGS = EnvSettings()


def _sentence_transformer_embedding() -> embedding_functions.SentenceTransformerEmbeddingFunction:
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=SETTINGS.EMBEDDING_MODEL
    )


def _ensure_collection(client: Any) -> Any:
    embedding_fn = _sentence_transformer_embedding()
    # Prefer robust API that works across versions
    try:
        # Newer Chroma provides get_or_create_collection
        collection = client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=embedding_fn)
    except AttributeError:
        # Fallback for older versions
        try:
            collection = client.get_collection(name=COLLECTION_NAME, embedding_function=embedding_fn)
        except Exception:
            collection = client.create_collection(name=COLLECTION_NAME, embedding_function=embedding_fn)
    return collection


def _list_candidate_files(data_dir: Path) -> List[Path]:
    return [
        path
        for path in data_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    ]


def build_index(data_dir: Path, out_dir: Path, chunk_config: ChunkConfig | None = None) -> None:
    """Build a local Chroma index from *data_dir* into *out_dir*."""

    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)

    client: Any = chromadb.PersistentClient(path=str(out_dir))

    # Recreate the collection from scratch to avoid duplicates.
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        # If collection does not exist or API differs, ignore and continue
        pass

    collection = _ensure_collection(client)

    chunk_cfg = chunk_config or ChunkConfig()
    files = _list_candidate_files(data_dir)

    if not files:
        logger.info("No supported documents found in %s", data_dir)
        return

    ids: List[str] = []
    documents: List[str] = []
    metadatas: List[Mapping[str, str | int | float | bool]] = []

    for file_index, file_path in enumerate(tqdm(files, desc="Indexing documents")):
        try:
            raw_text = extract_text_from_file(file_path)
        except Exception as exc:
            logger.warning("Failed to read %s: %s", file_path, exc)
            continue

        chunks = chunk_text(raw_text, config=chunk_cfg)
        if not chunks:
            continue

        for chunk_order, chunk in enumerate(chunks):
            doc_id = f"{file_index}-{chunk_order}-{file_path.name}"
            ids.append(doc_id)
            documents.append(chunk)
            metadatas.append(
                {
                    "source": str(file_path.resolve()),
                    "title": file_path.stem,
                    "chunk_index": int(chunk_order),
                }
            )

    if not documents:
        logger.warning("No content extracted from provided documents.")
        return

    logger.info("Upserting %d chunks into collection '%s'", len(documents), COLLECTION_NAME)
    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)


def search(query: str, k: int = 5, index_dir: Path | None = None) -> List[dict[str, object]]:
    """Run a similarity search against the local index."""

    if k <= 0:
        return []

    target_dir = index_dir or Path(SETTINGS.INDEX_DIR)
    if not target_dir.exists():
        raise RuntimeError(
            f"Index directory '{target_dir}' not found. Build the index with the --build command first."
        )

    client: Any = chromadb.PersistentClient(path=str(target_dir))
    collection = _ensure_collection(client)

    results = collection.query(query_texts=[query], n_results=k)
    documents = results.get("documents") or [[]]
    metadatas = results.get("metadatas") or [[]]
    distances = results.get("distances") or [[]]

    if not documents or not documents[0]:
        return []

    items: List[dict[str, object]] = []
    for idx, (doc, meta, distance) in enumerate(zip(documents[0], metadatas[0], distances[0])):
        metadata = meta or {}
        snippet = doc[:300].replace("\n", " ")
        items.append(
            {
                "id": metadata.get("chunk_index", idx),
                "title": metadata.get("title", "unknown"),
                "snippet": snippet,
                "source": metadata.get("source", ""),
                "score": float(distance) if distance is not None else None,
            }
        )

    return items


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Local fs_search utility")
    parser.add_argument("query", nargs="?", help="Optional query to run against the index")
    parser.add_argument("--build", dest="build", help="Directory containing documents to index")
    parser.add_argument("--out", dest="out", help="Directory to store the index", default=SETTINGS.INDEX_DIR)
    parser.add_argument("--topk", dest="topk", type=int, default=5, help="Number of results to return")

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.build:
        build_index(Path(args.build), Path(args.out))
        logger.info("Index built at %s", args.out)

    if args.query:
        results = search(args.query, k=args.topk, index_dir=Path(args.out))
        print(json.dumps(results, indent=2, ensure_ascii=False))
    elif not args.build:
        parser.error("Provide --build to create an index or a query to search the index.")


if __name__ == "__main__":
    main()
