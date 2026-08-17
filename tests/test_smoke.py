"""The app runs and its pieces hold together. Figure correctness is scored by the goldens."""

from __future__ import annotations

import json
from pathlib import Path

from sales_insight import agent, query, tools

DATA = Path(__file__).resolve().parent.parent / "data"


def test_every_order_has_the_fields_the_queries_read() -> None:
    for row in query.orders():
        for field in ("order_id", "placed_on", "channel", "amount_satang", "status"):
            assert field in row, f"{row.get('order_id')} is missing {field}"


def test_satang_converts_to_baht() -> None:
    assert query.to_baht(123_456) == 1234.56


def test_a_month_window_starts_on_the_first() -> None:
    start, _ = query.month_window("2026-07")
    assert start == "2026-07-01"


def test_targets_cover_every_region_in_the_data() -> None:
    regions = {row["region"] for row in query.orders() if row["region"]}
    for month, targets in tools.TARGETS_SATANG.items():
        assert regions <= set(targets), f"{month} is missing a region target"


def test_every_scenario_has_a_golden() -> None:
    scenarios = {
        json.loads(x)["id"]
        for x in (DATA / "scenarios.jsonl").read_text().splitlines()
        if x.strip()
    }
    goldens = {
        json.loads(x)["id"] for x in (DATA / "goldens.jsonl").read_text().splitlines() if x.strip()
    }
    assert scenarios == goldens


def test_a_run_returns_an_answer_and_the_figures_it_used(monkeypatch) -> None:
    monkeypatch.setattr(agent.llm, "answer", lambda q, facts, **kw: "stubbed answer")
    result = agent.ask("What was our net revenue in July 2026?")
    assert result["answer"]
    assert result["figures"]
