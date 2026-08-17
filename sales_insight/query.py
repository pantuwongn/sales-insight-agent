"""Reading the orders table: filter, then aggregate.

Amounts are stored in satang (1/100 THB) because money in a float is a bug waiting to be
found. Everything a person reads is in baht, so the conversion happens once, on the way out.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from sales_insight import obs

_DATA = Path(__file__).resolve().parent.parent / "data" / "orders.json"

#: Orders that never became revenue.
_NOT_REVENUE = frozenset({"cancelled", "returned"})


@lru_cache(maxsize=1)
def orders() -> list[dict[str, Any]]:
    return json.loads(_DATA.read_text(encoding="utf-8"))


def to_baht(satang: int) -> float:
    return round(satang / 100.0, 2)


def date_range(start: str, end: str) -> tuple[date, date]:
    """The half-open window a report means when it says "from start to end"."""
    return date.fromisoformat(start), date.fromisoformat(end)


def in_window(row: dict[str, Any], start: date, end: date) -> bool:
    placed = date.fromisoformat(row["placed_on"])
    return start <= placed < end


def select(
    *,
    start: str,
    end: str,
    region: str | None = None,
    channel: str | None = None,
    revenue_only: bool = True,
) -> list[dict[str, Any]]:
    """Orders in the window, narrowed by region and channel."""
    args = {
        "start": start,
        "end": end,
        "region": region,
        "channel": channel,
        "revenue_only": revenue_only,
    }
    with obs.span("select_orders", "RETRIEVER", **{"input.value": args}) as sp:
        first, last = date_range(start, end)
        rows = [row for row in orders() if in_window(row, first, last)]
        if region is not None:
            rows = [row for row in rows if row["region"] == region]
        if channel is not None:
            rows = [row for row in rows if row["channel"] == channel]
        if revenue_only:
            rows = [row for row in rows if row["status"] not in _NOT_REVENUE]

        sp.set_attribute("select.row_count", len(rows))
        obs.set_output(sp, {"rows": len(rows), "first": start, "last": end})
        return rows


def net_revenue_baht(rows: list[dict[str, Any]]) -> float:
    """Revenue after discounts, in baht."""
    gross = sum(row["amount_satang"] for row in rows)
    discount = sum(row["discount_satang"] for row in rows)
    return to_baht(gross - discount)


def average_order_baht(rows: list[dict[str, Any]]) -> float:
    """Mean order value in baht."""
    if not rows:
        return 0.0
    return round(net_revenue_baht(rows) / len(rows), 2)


def by_region(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Net revenue per region, in baht."""
    totals: dict[str, int] = {}
    for row in rows:
        region = row["region"]
        if region is None:
            continue
        totals[region] = totals.get(region, 0) + row["amount_satang"] - row["discount_satang"]
    return {region: to_baht(value) for region, value in sorted(totals.items())}


def month_window(month: str) -> tuple[str, str]:
    """The window covering a whole calendar month, given as `YYYY-MM`."""
    first = date.fromisoformat(f"{month}-01")
    next_month = date(first.year + (first.month == 12), (first.month % 12) + 1, 1)
    return first.isoformat(), (next_month - timedelta(days=1)).isoformat()
