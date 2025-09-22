"""CLI entry point for the generative search agent."""
from __future__ import annotations

import argparse
import json
import logging
import sys

from agent.planner import Planner
from agent.rag import RAGPipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generative search agent CLI")
    parser.add_argument("question", nargs="?", help="사용자 질문")
    parser.add_argument("--trace", action="store_true", help="Trace 정보를 JSON으로 출력")

    args = parser.parse_args(argv)

    if not args.question:
        parser.error("질문을 입력하세요.")
        return 1

    planner = Planner()
    plan = planner.build_plan(args.question)

    pipeline = RAGPipeline()
    try:
        result = pipeline.run(plan, planner=planner, trace_enabled=args.trace)
    except Exception as exc:  # pragma: no cover - global safeguard
        logger.exception("Pipeline execution failed: %s", exc)
        return 1

    print(result.text)
    if result.citations:
        print("\n인용:")
        for citation in result.citations:
            print(
                f"[{citation['id']}] {citation['title']} ({citation['source']}) score={citation['score']}"
            )

    if args.trace and result.trace is not None:
        print("\nTrace:")
        print(json.dumps(result.trace, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
