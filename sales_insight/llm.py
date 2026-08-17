"""The model call, recorded as an LLM span.

Prompt, answer and token counts all land on the span. A model call that records only its
latency tells you a step ran; it does not tell you what it was asked, which is the thing you
need when the answer is wrong.
"""

from __future__ import annotations

import os
from typing import Any

from sales_insight import obs

DEFAULT_MODEL = os.environ.get("SALES_INSIGHT_MODEL", "gemini-2.5-flash")

SYSTEM_PROMPT = (
    "You are the HR policy desk. Answer only from the handbook extracts you are given. "
    "Be specific: quote the numbers. If the extracts do not cover the question, say you do "
    "not have that policy — do not guess. Answer in three sentences or fewer."
)


class LlmError(RuntimeError):
    """The model could not be reached or returned nothing usable."""


def _client() -> Any:
    from google import genai  # imported lazily so `--dry-run` needs no SDK

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise LlmError("GEMINI_API_KEY is not set")
    return genai.Client(api_key=key)


def answer(question: str, extracts: list[str], *, model: str = DEFAULT_MODEL) -> str:
    """Ask the model to answer `question` from `extracts`."""
    context = "\n\n".join(f"[{i + 1}] {text}" for i, text in enumerate(extracts))
    user = f"Handbook extracts:\n{context}\n\nQuestion: {question}"
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

    with obs.span("policy_answer", "LLM", **{"input.value": user}) as sp:
        sp.set_attribute("llm.model_name", model)
        sp.set_attribute("llm.provider", "google")
        obs.set_messages(sp, "llm.input_messages", messages)

        response = _client().models.generate_content(
            model=model,
            contents=user,
            config={"system_instruction": SYSTEM_PROMPT, "temperature": 0.0},
        )
        text = (response.text or "").strip()
        if not text:
            raise LlmError("the model returned an empty answer")

        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            prompt_tokens = getattr(usage, "prompt_token_count", None)
            completion_tokens = getattr(usage, "candidates_token_count", None)
            if prompt_tokens is not None:
                sp.set_attribute("llm.token_count.prompt", int(prompt_tokens))
            if completion_tokens is not None:
                sp.set_attribute("llm.token_count.completion", int(completion_tokens))
            if prompt_tokens is not None and completion_tokens is not None:
                sp.set_attribute(
                    "llm.token_count.total", int(prompt_tokens) + int(completion_tokens)
                )

        obs.set_messages(sp, "llm.output_messages", [{"role": "assistant", "content": text}])
        obs.set_output(sp, text)
        return text
