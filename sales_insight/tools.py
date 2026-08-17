"""The questions the sales team actually asks, each one a tool the agent can call."""

from __future__ import annotations

from typing import Any

from sales_insight import obs, query

#: Monthly revenue targets per region, in satang — the same unit the orders table uses.
TARGETS_SATANG: dict[str, dict[str, int]] = {
    "2026-07": {"APAC": 1_400_000_000, "EMEA": 900_000_000, "AMER": 1_100_000_000},
    "2026-08": {"APAC": 1_500_000_000, "EMEA": 950_000_000, "AMER": 1_150_000_000},
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {"name": "monthly_revenue", "parameters": {"month": "string", "region": "string|null"}},
    {"name": "region_split", "parameters": {"month": "string"}},
    {"name": "target_attainment", "parameters": {"month": "string", "region": "string"}},
    {"name": "growth_vs_previous", "parameters": {"month": "string"}},
    {"name": "channel_mix", "parameters": {"month": "string", "channel": "string"}},
]


def monthly_revenue(month: str, region: str | None = None) -> dict[str, Any]:
    """Net revenue for a calendar month, in baht."""
    args = {"month": month, "region": region}
    with obs.span("monthly_revenue", "TOOL", **{"input.value": args}) as sp:
        sp.set_attribute("tool.name", "monthly_revenue")
        start, end = query.month_window(month)
        rows = query.select(start=start, end=end, region=region)
        result = {
            "month": month,
            "region": region or "all",
            "orders": len(rows),
            "net_revenue_baht": query.net_revenue_baht(rows),
            "average_order_baht": query.average_order_baht(rows),
        }
        obs.set_output(sp, result)
        return result


def region_split(month: str) -> dict[str, Any]:
    """Net revenue per region for a month, in baht."""
    with obs.span("region_split", "TOOL", **{"input.value": {"month": month}}) as sp:
        sp.set_attribute("tool.name", "region_split")
        start, end = query.month_window(month)
        rows = query.select(start=start, end=end)
        split = query.by_region(rows)
        result = {"month": month, "by_region": split, "total_baht": round(sum(split.values()), 2)}
        obs.set_output(sp, result)
        return result


def target_attainment(month: str, region: str) -> dict[str, Any]:
    """How far through the region's monthly target it is, as a percentage."""
    args = {"month": month, "region": region}
    with obs.span("target_attainment", "TOOL", **{"input.value": args}) as sp:
        sp.set_attribute("tool.name", "target_attainment")
        target = TARGETS_SATANG.get(month, {}).get(region)
        if target is None:
            raise KeyError(f"no target set for {region!r} in {month}")
        start, end = query.month_window(month)
        actual = query.net_revenue_baht(query.select(start=start, end=end, region=region))
        result = {
            "month": month,
            "region": region,
            "actual_baht": actual,
            "target": target,
            "attainment_pct": round(actual / target * 100, 1),
        }
        obs.set_output(sp, result)
        return result


def growth_vs_previous(month: str) -> dict[str, Any]:
    """This month's net revenue against the month before, in baht."""
    with obs.span("growth_vs_previous", "TOOL", **{"input.value": {"month": month}}) as sp:
        sp.set_attribute("tool.name", "growth_vs_previous")
        year, index = (int(part) for part in month.split("-"))
        previous = f"{year - (index == 1)}-{(index - 2) % 12 + 1:02d}"

        this_start, this_end = query.month_window(month)
        prev_start, prev_end = query.month_window(previous)
        now = query.net_revenue_baht(query.select(start=this_start, end=this_end))
        before = query.net_revenue_baht(query.select(start=prev_start, end=prev_end))

        result = {
            "month": month,
            "previous": previous,
            "net_revenue_baht": now,
            "previous_baht": before,
            "growth_pct": round((now - before) / before * 100, 1),
        }
        obs.set_output(sp, result)
        return result


def channel_mix(month: str, channel: str) -> dict[str, Any]:
    """A channel's share of the month's orders."""
    args = {"month": month, "channel": channel}
    with obs.span("channel_mix", "TOOL", **{"input.value": args}) as sp:
        sp.set_attribute("tool.name", "channel_mix")
        start, end = query.month_window(month)
        rows = query.select(start=start, end=end)
        mine = [row for row in rows if row["channel"] == channel]
        result = {
            "month": month,
            "channel": channel,
            "orders": len(mine),
            "share_pct": round(len(mine) / len(rows) * 100, 1),
            "average_order_baht": query.average_order_baht(mine),
        }
        obs.set_output(sp, result)
        return result
