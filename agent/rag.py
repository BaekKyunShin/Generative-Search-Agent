"""RAG pipeline orchestrating retrieval and grounded generation."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Sequence, Tuple

from agent.planner import Plan
from agent.tools import fs_search, web_search
from agent.utils.citations import citations_align_with_text

if TYPE_CHECKING:  # pragma: no cover - type checking only
    from agent.planner import Planner

logger = logging.getLogger(__name__)


@dataclass
class Evidence:
    """Encapsulates a retrieval hit."""

    title: str
    snippet: str
    source: str
    score: float

    def to_citation(self, index: int) -> Dict[str, Any]:
        return {
            "id": index,
            "title": self.title,
            "source": self.source,
            "loc": "",
            "score": self.score,
        }


class LLMAdapter:
    """Adapter placeholder for LLM calls."""

    def generate(self, prompt: str, **_: Any) -> str:  # pragma: no cover - placeholder
        raise NotImplementedError("Integrate LLM provider (e.g., OpenAI) before production use.")


def _normalize_snippet(snippet: str | None) -> str:
    if not snippet:
        return "내용 없음"
    clean = snippet.replace("\n", " ").strip()
    return clean if clean else "내용 없음"


def _collect_evidence(plan: Plan, trace_log: Dict[str, Any] | None) -> Tuple[List[Evidence], Dict[str, int], List[Dict[str, Any]]]:
    aggregated: List[Evidence] = []
    hits_per_step: Dict[str, int] = {}
    tool_calls: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    for step in plan.steps:
        if step.name not in {"fs_search", "web_search"}:
            continue

        log_entry: Dict[str, Any] = {"tool": step.name, "params": step.params}
        results: Sequence[Dict[str, Any]] = []
        try:
            if step.name == "fs_search":
                results = fs_search.search(plan.query, k=int(step.params.get("top_k", plan.top_k)))
            elif step.name == "web_search":
                results = web_search.search(plan.query, k=int(step.params.get("top_k", plan.top_k)))
            log_entry["status"] = "ok"
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.warning("%s failed: %s", step.name, exc)
            log_entry["status"] = "error"
            log_entry["error"] = str(exc)

        step_hits = 0
        for item in results:
            key = f"{item.get('source','')}::{item.get('snippet','')}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            aggregated.append(
                Evidence(
                    title=str(item.get("title", "unknown")),
                    snippet=_normalize_snippet(item.get("snippet")),
                    source=str(item.get("source", "")),
                    score=float(item.get("score", 0.0)),
                )
            )
            step_hits += 1

        log_entry["hits"] = step_hits
        hits_per_step[step.name] = hits_per_step.get(step.name, 0) + step_hits
        tool_calls.append(log_entry)

    aggregated.sort(key=lambda ev: ev.score)
    if trace_log is not None:
        trace_log["tool_calls"] = tool_calls
        trace_log["hits"] = hits_per_step

    return aggregated, hits_per_step, tool_calls


def _format_prompt(query: str, evidences: Sequence[Evidence]) -> str:
    blocks = [
        "당신은 인용이 필수인 RAG 에이전트입니다.",
        "각 문장 끝에는 반드시 대응하는 인용 [n]을 포함하세요.",
        "근거가 부족하면 새로운 문장을 생성하지 말고 근거 확보 방안을 제안하세요.",
        "답변은 간결하게 작성하세요.",
    ]
    context_lines = ["### 근거"]
    for idx, evidence in enumerate(evidences, start=1):
        context_lines.append(f"[{idx}] {evidence.title} :: {evidence.snippet} :: {evidence.source}")
    context_lines.append("### 질문")
    context_lines.append(query)
    return "\n".join(blocks + ["", *context_lines])


def _fallback_response(evidences: Sequence[Evidence]) -> Dict[str, Any]:
    if not evidences:
        return {
            "text": "근거를 찾을 수 없습니다. 인덱스를 빌드하거나 웹 검색을 활성화하세요.",
            "citations": [],
        }

    lines = ["LLM 미연결 상태로 요약만 제공합니다."]
    for idx, evidence in enumerate(evidences, start=1):
        snippet = evidence.snippet[:140]
        lines.append(f"{evidence.title}: {snippet} [{idx}]")

    citations = [evidence.to_citation(idx) for idx, evidence in enumerate(evidences, start=1)]
    return {"text": "\n".join(lines), "citations": citations}


@dataclass
class RAGResult:
    text: str
    citations: List[Dict[str, Any]]
    trace: Dict[str, Any] | None = None


class RAGPipeline:
    def __init__(self, llm: LLMAdapter | None = None, max_retry: int = 1) -> None:
        self.llm = llm or LLMAdapter()
        self.max_retry = max_retry

    def run(self, plan: Plan, planner: "Planner" | None = None, trace_enabled: bool = False) -> RAGResult:
        trace_log: Dict[str, Any] | None = {"plan": [step.name for step in plan.steps]} if trace_enabled else None
        current_plan = plan
        aggregated: List[Evidence] = []

        for attempt in range(self.max_retry + 1):
            aggregated, _, _ = _collect_evidence(current_plan, trace_log)
            if aggregated or planner is None or attempt == self.max_retry:
                break
            current_plan = planner.refine_plan(current_plan, evidence_conflict=True)
            if trace_log is not None:
                trace_log.setdefault("refinements", []).append(
                    {"attempt": attempt + 1, "plan": [step.name for step in current_plan.steps]}
                )

        if not aggregated:
            fallback = _fallback_response([])
            return RAGResult(text=fallback["text"], citations=[], trace=trace_log)

        limited_evidence = aggregated[: current_plan.top_k]
        prompt = _format_prompt(current_plan.query, limited_evidence)

        try:
            generated = self.llm.generate(prompt)
        except NotImplementedError:
            fallback = _fallback_response(limited_evidence)
            text = fallback["text"]
            citations = fallback["citations"]
            if trace_log is not None:
                trace_log["generation"] = {"mode": "fallback", "reason": "llm_not_configured"}
        else:
            citations = [ev.to_citation(idx) for idx, ev in enumerate(limited_evidence, start=1)]
            if not citations_align_with_text(generated, citations):
                fallback = _fallback_response(limited_evidence)
                text = fallback["text"]
                citations = fallback["citations"]
                if trace_log is not None:
                    trace_log["generation"] = {"mode": "fallback", "reason": "citation_mismatch"}
            else:
                text = generated
                if trace_log is not None:
                    trace_log["generation"] = {"mode": "llm"}

        if trace_log is not None and "generation" not in trace_log:
            trace_log["generation"] = {"mode": "fallback"}

        return RAGResult(text=text, citations=citations, trace=trace_log)


__all__ = ["RAGPipeline", "RAGResult", "Evidence", "LLMAdapter"]
