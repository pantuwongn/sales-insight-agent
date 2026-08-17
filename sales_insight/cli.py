"""Run the policy desk: one question, or a whole scenario file.

The batch mode is what produces a trace corpus worth grading — a single happy answer tells you
almost nothing about how the thing behaves.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sales_insight import agent, obs

_SCENARIOS = Path(__file__).resolve().parent.parent / "data" / "scenarios.jsonl"


def _load_scenarios(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _run_one(case: dict[str, Any]) -> dict[str, Any]:
    try:
        result = agent.ask(
            case["question"],
            member_id=case.get("member_id", "unknown"),
        )
        return {"id": case["id"], "ok": True, **result}
    except Exception as exc:  # noqa: BLE001 — one bad case must not stop the batch
        return {"id": case["id"], "ok": False, "error": f"{type(exc).__name__}: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sales-insight", description="sales insight agent")
    parser.add_argument("--question", help="ask one question and exit")
    parser.add_argument("--member-id", default="unknown")
    parser.add_argument(
        "--scenarios",
        nargs="?",
        const=str(_SCENARIOS),
        help="run a scenario file (default: data/scenarios.jsonl)",
    )
    parser.add_argument("--repeat", type=int, default=1, help="run the scenario file N times")
    args = parser.parse_args(argv)

    traced = obs.setup_tracing()
    print(
        f"tracing: {'on' if traced else 'off (set OTEL_EXPORTER_OTLP_ENDPOINT)'}", file=sys.stderr
    )

    try:
        if args.question:
            result = _run_one(
                {
                    "id": "adhoc",
                    "question": args.question,
                    "member_id": args.member_id,
                }
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["ok"] else 1

        cases = _load_scenarios(Path(args.scenarios or _SCENARIOS))
        failed = 0
        for round_index in range(args.repeat):
            for case in cases:
                result = _run_one(case)
                failed += not result["ok"]
                mark = "ok  " if result["ok"] else "FAIL"
                detail = result.get("error") or (result.get("answer") or "")[:90].replace("\n", " ")
                print(f"[{round_index + 1}] {mark} {case['id']:<24} {detail}")
        print(f"\n{len(cases) * args.repeat} runs, {failed} raised", file=sys.stderr)
        return 0
    finally:
        obs.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
