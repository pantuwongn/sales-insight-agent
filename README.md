# sales-insight-agent

A sales-analytics desk. You ask it about the orders table; it filters, aggregates and answers
with the figures it used.

```
question → pick a tool → select rows → aggregate → answer with the numbers
```

Every step is a span. The run sits under one `CHAIN` root carrying the question, so a wrong
number can be traced back to the rows it came from.

## Running it

```bash
uv sync
export GEMINI_API_KEY=...
uv run sales-insight --question "What was our net revenue in July 2026?"
uv run sales-insight --scenarios
```

## Traces

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
export OTEL_PROJECT_NAME=sales-insight
uv run sales-insight --scenarios --repeat 3
```

## Units

Money is stored in **satang** (1/100 THB) in `data/orders.json`, because money in a float is a
bug waiting to be found. Everything a person reads is in baht. The conversion belongs on the
way out, in one place.

## Layout

| Path | What lives there |
|---|---|
| `sales_insight/agent.py` | picks the tool the question needs and answers with its figures |
| `sales_insight/query.py` | windows, filters and aggregates over the orders table |
| `sales_insight/tools.py` | revenue, region split, target attainment, growth, channel mix |
| `sales_insight/llm.py` | the model call |
| `data/orders.json` | the orders table |
| `data/goldens.jsonl` | the figure each answer should have reported |

## A note on what this repo is for

This is a test bed for trace-driven debugging tools, and it is the quiet one. Nothing here
raises. Every run finishes, every span is `OK`, and some of the numbers are wrong anyway — a
window that misses a day, a breakdown that does not reconcile with its own total, a percentage
that is out by a factor of a hundred.

That is the point. A tool that only finds failures with a stack trace attached will find
nothing in this repository, and it should.

`data/goldens.jsonl` carries the correct figures.
