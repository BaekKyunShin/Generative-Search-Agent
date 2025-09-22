"""Offline evaluation utilities for the generative search agent."""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from agent.tools import fs_search

RESULT_DIR = Path("./eval/results")
RESULT_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class Question:
    qid: str
    query: str
    gold_docs: Sequence[str]
    needs_web: bool = False

    @classmethod
    def from_json(cls, payload: Dict[str, object]) -> "Question":
        return cls(
            qid=str(payload["qid"]),
            query=str(payload["query"]),
            gold_docs=[str(doc) for doc in payload.get("gold_docs", [])],
            needs_web=bool(payload.get("needs_web", False)),
        )


def load_questions(path: Path) -> List[Question]:
    if not path.exists():
        raise FileNotFoundError(f"Question file not found: {path}")

    questions: List[Question] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            questions.append(Question.from_json(payload))
    return questions


def log2(value: float) -> float:
    from math import log2 as math_log2

    return math_log2(value)


def dcg(relevances: Sequence[int]) -> float:
    score = 0.0
    for idx, rel in enumerate(relevances, start=1):
        score += (2**rel - 1) / log2(idx + 1)
    return score


def ndcg_at_k(results: Sequence[str], gold: Sequence[str], k: int) -> float:
    trimmed = results[:k]
    relevances = [1 if doc in gold else 0 for doc in trimmed]
    ideal_relevances = sorted(relevances, reverse=True)
    ideal = dcg(ideal_relevances)
    actual = dcg(relevances)
    return 0.0 if ideal == 0 else actual / ideal


def recall_at_k(results: Sequence[str], gold: Sequence[str], k: int) -> float:
    trimmed = results[:k]
    hits = sum(1 for doc in trimmed if doc in gold)
    return 0.0 if not gold else hits / len(gold)


def evaluate_question(question: Question, top_k: int = 10) -> Dict[str, object]:
    start = time.perf_counter()

    try:
        retrieved = fs_search.search(question.query, k=top_k)
    except Exception as exc:
        latency = time.perf_counter() - start
        return {
            "qid": question.qid,
            "latency": latency,
            "ndcg@5": 0.0,
            "recall@10": 0.0,
            "error": str(exc),
        }

    doc_ids = [item.get("source", "") for item in retrieved]
    latency = time.perf_counter() - start
    return {
        "qid": question.qid,
        "latency": latency,
        "ndcg@5": ndcg_at_k(doc_ids, question.gold_docs, k=5),
        "recall@10": recall_at_k(doc_ids, question.gold_docs, k=10),
    }


def percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    rank = max(0, min(len(sorted_values) - 1, int(round((pct / 100) * (len(sorted_values) - 1)))))
    return sorted_values[rank]


def summarize_metrics(rows: Sequence[Dict[str, object]]) -> Dict[str, float]:
    ndcg_scores = [float(row["ndcg@5"]) for row in rows if "ndcg@5" in row]
    recall_scores = [float(row["recall@10"]) for row in rows if "recall@10" in row]
    latencies = [float(row["latency"]) for row in rows if "latency" in row]

    summary = {
        "n_queries": float(len(rows)),
        "mean_ndcg@5": float(sum(ndcg_scores) / len(ndcg_scores)) if ndcg_scores else 0.0,
        "mean_recall@10": float(sum(recall_scores) / len(recall_scores)) if recall_scores else 0.0,
        "p50_latency": float(statistics.median(latencies)) if latencies else 0.0,
        "p95_latency": float(percentile(latencies, 95)) if latencies else 0.0,
    }
    return summary


def save_results(metrics: Sequence[Dict[str, object]], summary: Dict[str, float]) -> None:
    metrics_path = RESULT_DIR / "metrics.json"
    summary_path = RESULT_DIR / "summary.json"
    csv_path = RESULT_DIR / "metrics.csv"

    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    fieldnames = sorted({key for row in metrics for key in row.keys()})
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(metrics)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate retriever performance")
    parser.add_argument("--q", dest="questions", default="./eval/questions.sample.jsonl", help="질문 파일 경로")

    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        questions = load_questions(Path(args.questions))
    except FileNotFoundError as exc:
        print(f"질문 파일을 찾을 수 없습니다: {exc}")
        return 1

    if not questions:
        print("질문 목록이 비어 있습니다. 최소 한 개 이상의 질문을 제공하세요.")
        return 1

    metrics: List[Dict[str, object]] = []
    for question in questions:
        result = evaluate_question(question)
        metrics.append(result)
        if "error" in result:
            print(f"[WARN] {question.qid}: {result['error']}")

    summary = summarize_metrics(metrics)

    print("nDCG@5 평균:", round(summary["mean_ndcg@5"], 4))
    print("Recall@10 평균:", round(summary["mean_recall@10"], 4))
    print("Latency P50:", round(summary["p50_latency"], 4), "초")
    print("Latency P95:", round(summary["p95_latency"], 4), "초")

    save_results(metrics, summary)
    print(f"세부 결과: {RESULT_DIR / 'metrics.json'}")
    print(f"요약 결과: {RESULT_DIR / 'summary.json'}")
    print(f"CSV 결과: {RESULT_DIR / 'metrics.csv'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
