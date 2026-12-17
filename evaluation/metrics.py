"""Retrieval and generation metrics with no third-party judge dependency."""

from __future__ import annotations

import re
from typing import Iterable


def recall_at_k(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> float:
    gold = set(gold_ids)
    if not gold:
        return 0.0
    return len(set(retrieved_ids) & gold) / len(gold)


def precision_at_k(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> float:
    retrieved = list(retrieved_ids)
    if not retrieved:
        return 0.0
    gold = set(gold_ids)
    return len(set(retrieved) & gold) / len(retrieved)


def reciprocal_rank(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> float:
    gold = set(gold_ids)
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in gold:
            return 1.0 / rank
    return 0.0


def hit_rate_at_k(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> float:
    return 1.0 if set(retrieved_ids) & set(gold_ids) else 0.0


def context_coverage(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> float:
    gold = set(gold_ids)
    if not gold:
        return 0.0
    return len(set(retrieved_ids) & gold) / len(gold)


def entity_matching_accuracy(
    retrieved_entity_ids: Iterable[str],
    gold_entities: Iterable[str],
) -> float:
    gold = {str(value).strip().lower() for value in gold_entities if str(value).strip()}
    retrieved = {str(value).strip().lower() for value in retrieved_entity_ids if str(value).strip()}
    if not gold:
        return 0.0
    return len(retrieved & gold) / len(gold)


def relation_metrics(
    retrieved_relations: Iterable[dict],
    gold_relation_labels: Iterable[str],
) -> dict[str, float]:
    def label(relation: dict) -> str:
        return " ".join(
            str(relation.get(key, "") or "")
            for key in ("source", "relation", "target")
        ).strip().lower()

    gold = {str(value).strip().lower() for value in gold_relation_labels if str(value).strip()}
    retrieved_labels = {label(item) for item in retrieved_relations}
    matched = len(retrieved_labels & gold)
    return {
        "relation_precision": matched / len(retrieved_labels) if retrieved_labels else 0.0,
        "relation_recall": matched / len(gold) if gold else 0.0,
    }


def evidence_chunk_recall(
    retrieved_ids: Iterable[str],
    relation_evidence_ids: Iterable[str],
) -> float:
    gold = set(relation_evidence_ids)
    if not gold:
        return 0.0
    return len(set(retrieved_ids) & gold) / len(gold)


def normalized_answer(answer: str) -> str:
    answer = answer.lower()
    answer = re.sub(r"\[[^\]]+\]", " ", answer)
    answer = re.sub(r"[^a-zA-Z0-9\u00c0-\u1eff]+", " ", answer)
    return " ".join(answer.split())


def answer_correctness(answer: str, ground_truth: str) -> float:
    """Deterministic lexical score; it is not an LLM-equivalent correctness claim."""
    predicted = normalized_answer(answer)
    expected = normalized_answer(ground_truth)
    if not predicted or not expected:
        return 0.0
    if predicted == expected or expected in predicted:
        return 1.0
    expected_tokens = set(expected.split())
    predicted_tokens = set(predicted.split())
    if not expected_tokens:
        return 0.0
    overlap = len(expected_tokens & predicted_tokens) / len(expected_tokens)
    return round(overlap, 6)


def citation_accuracy(answer: str, retrieved_ids: Iterable[str]) -> float:
    citations = set(re.findall(r"\[([^\]]+)\]", answer))
    if not citations:
        return 0.0
    valid = set(retrieved_ids)
    return len(citations & valid) / len(citations)


def retrieval_metrics(retrieved_ids: Iterable[str], gold_ids: Iterable[str]) -> dict[str, float]:
    ids = list(retrieved_ids)
    gold = list(gold_ids)
    return {
        "recall": recall_at_k(ids, gold),
        "precision": precision_at_k(ids, gold),
        "mrr": reciprocal_rank(ids, gold),
        "hit_rate": hit_rate_at_k(ids, gold),
        "context_coverage": context_coverage(ids, gold),
    }
