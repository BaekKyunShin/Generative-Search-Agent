"""Planner for orchestrating retrieval steps based on query analysis."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List

RECENCY_KEYWORDS = {
    "최신",
    "최근",
    "업데이트",
    "정책",
    "가격",
    "가격표",
    "비용",
    "latest",
    "update",
    "price",
    "policy",
}


class QueryType(Enum):
    정의형 = auto()
    절차형 = auto()
    비교형 = auto()
    최신성 = auto()
    수치형 = auto()
    다단계 = auto()


@dataclass
class PlanStep:
    name: str
    params: dict[str, object] = field(default_factory=dict)


@dataclass
class Plan:
    query: str
    query_types: List[QueryType]
    steps: List[PlanStep]
    top_k: int = 8
    retry_count: int = 0


class Planner:
    """Rule-based planner satisfying project guardrails."""

    def __init__(self, top_k: int = 8) -> None:
        self.top_k = top_k

    def classify_query(self, query: str) -> List[QueryType]:
        lowered = query.lower()
        classifications: set[QueryType] = set()

        keyword_map = {
            QueryType.정의형: ["what is", "정의", "meaning", "설명"],
            QueryType.절차형: ["how to", "방법", "절차", "단계"],
            QueryType.비교형: ["vs", "비교", "차이", "대비"],
            QueryType.수치형: ["얼마", "수치", "통계", "percentage", "비율"],
        }

        for query_type, patterns in keyword_map.items():
            if any(pattern in lowered for pattern in patterns):
                classifications.add(query_type)

        if any(token in query for token in RECENCY_KEYWORDS):
            classifications.add(QueryType.최신성)

        if "그리고" in query or "및" in query or "and" in lowered:
            classifications.add(QueryType.다단계)

        if not classifications:
            classifications.add(QueryType.정의형)

        return list(classifications)

    def build_plan(self, query: str) -> Plan:
        query_types = self.classify_query(query)
        steps: List[PlanStep] = []

        steps.append(PlanStep(name="fs_search", params={"top_k": self.top_k}))
        if QueryType.최신성 in query_types:
            steps.append(PlanStep(name="web_search", params={"top_k": self.top_k}))

        steps.extend(
            [
                PlanStep(name="summarize", params={"strategy": "compress", "top_k": self.top_k}),
                PlanStep(name="generate", params={}),
            ]
        )

        return Plan(query=query, query_types=query_types, steps=steps, top_k=self.top_k)

    def refine_plan(self, plan: Plan, evidence_conflict: bool) -> Plan:
        if not evidence_conflict:
            return plan

        new_steps: List[PlanStep] = [PlanStep(name="fs_search", params={"top_k": plan.top_k})]
        if QueryType.최신성 in plan.query_types:
            new_steps.append(PlanStep(name="web_search", params={"top_k": plan.top_k}))

        for step in plan.steps:
            if step.name in {"fs_search", "web_search"}:
                continue
            new_steps.append(step)

        return Plan(
            query=plan.query,
            query_types=plan.query_types,
            steps=new_steps,
            top_k=plan.top_k,
            retry_count=plan.retry_count + 1,
        )


__all__ = ["Planner", "Plan", "PlanStep", "QueryType"]
