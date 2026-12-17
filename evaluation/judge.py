"""Independent LLM-as-a-Judge for answer correctness and faithfulness."""

from __future__ import annotations

import json
import os
from typing import Any

from google import genai
from google.genai import types


JUDGE_PROMPT = """You are an independent evaluation judge. Evaluate the generated answer
only from the supplied context and ground truth. Do not use outside knowledge.

Question:
{question}

Ground truth:
{ground_truth}

Retrieved context:
{context}

Generated answer:
{answer}

Return only valid JSON with exactly these fields:
- correctness: number from 0.0 to 1.0
- faithfulness: number from 0.0 to 1.0
- unsupported_claims: array of strings
- explanation: string
"""


def judge_answer(
    question: str,
    ground_truth: str,
    answer: str,
    context_chunks: list[dict[str, Any]],
    model: str | None = None,
) -> dict[str, Any]:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    context = "\n\n".join(
        f"[{chunk.get('id', '')}] ({chunk.get('breadcrumb', '')})\n{chunk.get('text', '')}"
        for chunk in context_chunks
    )
    response = client.models.generate_content(
        model=model or os.getenv("GEMINI_JUDGE_MODEL", "gemini-2.5-flash"),
        contents=JUDGE_PROMPT.format(
            question=question,
            ground_truth=ground_truth,
            context=context or "(no context)",
            answer=answer,
        ),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0,
        ),
    )
    parsed = json.loads(response.text)
    if not isinstance(parsed, dict):
        raise ValueError("Judge did not return a JSON object")

    correctness = float(parsed["correctness"])
    faithfulness = float(parsed["faithfulness"])
    if not 0.0 <= correctness <= 1.0:
        raise ValueError("Judge correctness is outside [0, 1]")
    if not 0.0 <= faithfulness <= 1.0:
        raise ValueError("Judge faithfulness is outside [0, 1]")
    unsupported = parsed.get("unsupported_claims")
    explanation = parsed.get("explanation")
    if not isinstance(unsupported, list) or not isinstance(explanation, str):
        raise ValueError("Judge returned an invalid result schema")
    return {
        "correctness": correctness,
        "faithfulness": faithfulness,
        "unsupported_claims": unsupported,
        "explanation": explanation,
    }
