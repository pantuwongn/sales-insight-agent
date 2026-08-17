"""The sales-insight desk: a question about the numbers in, an answer with the numbers out."""

from __future__ import annotations

import re
from typing import Any

from sales_insight import llm, obs, tools

_MONTH = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])\b")
_NAMED_MONTH = {"july": "2026-07", "august": "2026-08", "jul": "2026-07", "aug": "2026-08"}
_REGIONS = ("APAC", "EMEA", "AMER")
_CHANNELS = ("web", "partner", "field")


def _month_in(question: str) -> str:
    match = _MONTH.search(question)
    if match:
        return match.group(0)
    lowered = question.lower()
    for word, month in _NAMED_MONTH.items():
        if word in lowered:
            return month
    return "2026-08"


def _region_in(question: str) -> str | None:
    upper = question.upper()
    return next((r for r in _REGIONS if r in upper), None)


def _channel_in(question: str) -> str | None:
    lowered = question.lower()
    return next((c for c in _CHANNELS if c in lowered), None)


def ask(question: str, *, member_id: str = "unknown") -> dict[str, Any]:
    """Answer a question about the orders table, showing the figures it used."""
    with obs.span("sales_insight.ask", "CHAIN", **{"input.value": {"question": question}}) as root:
        root.set_attribute("member.id", member_id)

        month = _month_in(question)
        region = _region_in(question)
        channel = _channel_in(question)
        root.set_attribute("query.month", month)

        figures: list[dict[str, Any]] = []
        lowered = question.lower()

        if "target" in lowered or "attainment" in lowered:
            figures.append(tools.target_attainment(month, region or "APAC"))
        elif "growth" in lowered or "grew" in lowered or "versus" in lowered or " vs " in lowered:
            figures.append(tools.growth_vs_previous(month))
        elif "region" in lowered or "split" in lowered or "breakdown" in lowered:
            figures.append(tools.region_split(month))
        elif channel is not None:
            figures.append(tools.channel_mix(month, channel))
        else:
            figures.append(tools.monthly_revenue(month, region))

        facts = [f"{f}" for f in figures]
        text = llm.answer(question, facts)

        result = {"answer": text, "month": month, "figures": figures}
        obs.set_output(root, result)
        return result
