"""Produce a trace corpus that looks like a week of real traffic.

Running the scenario file straight through gives one trace per scenario, all worded identically.
That is not what a support desk looks like, and it is not what clustering has to cope with: a
grouping that forms because two questions were the same string has proved nothing.

So each scenario is asked several ways, by different members, and some questions are asked far
more often than others — the same shape a real queue has. What never varies is the defect
underneath, so a cluster that forms here formed around a symptom.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

_DATA = Path(__file__).resolve().parent.parent / "data"

#: How often each scenario is asked, relative to the others. Support traffic is not uniform:
#: leave and expenses dominate, benefits questions arrive in ones and twos.
WEIGHTS: dict[str, int] = {
    "july-revenue-total": 9,
    "august-revenue-total": 8,
    "july-region-split": 7,
    "august-region-split": 6,
    "apac-target-july": 5,
    "emea-target-august": 5,
    "amer-target-july": 4,
    "august-growth": 6,
    "web-channel-july": 4,
    "partner-channel-august": 4,
    "field-channel-july": 3,
    "apac-revenue-july": 5,
}


def _scenarios() -> dict[str, dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in (_DATA / "scenarios.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return {row["id"]: row for row in rows}


def _paraphrases() -> dict[str, list[str]]:
    path = _DATA / "paraphrases.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def plan(count: int, *, seed: int = 0) -> list[dict[str, Any]]:
    """`count` runs drawn from the scenarios, worded and attributed at random."""
    rng = random.Random(seed)
    scenarios = _scenarios()
    wordings = _paraphrases()

    ids = list(scenarios)
    weights = [WEIGHTS.get(name, 1) for name in ids]

    runs: list[dict[str, Any]] = []
    for index in range(count):
        name = rng.choices(ids, weights=weights, k=1)[0]
        case = dict(scenarios[name])
        options = wordings.get(name) or [case["question"]]
        case["question"] = rng.choice(options)
        # A different member each time: one person asking the same thing forty times is a
        # support pattern nobody has, and it would make every trace look like a retry.
        case["member_id"] = f"M-{rng.randrange(1000, 9999)}"
        case["run_index"] = index
        case["scenario_id"] = name
        runs.append(case)
    return runs
