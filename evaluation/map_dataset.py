"""Map evaluation questions to corpus entities/chunks without modifying the source dataset."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evaluation_dataset.jsonl"
ENTITIES = ROOT / "entities_all.jsonl"
RELATIONS = ROOT / "relations_all.jsonl"
CHUNKS = ROOT / "chunks_all.jsonl"
OUTPUT = ROOT / "evaluation" / "dataset_mapping.jsonl"
REPORT = ROOT / "evaluation" / "DATASET_VALIDATION.md"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFC", value).lower()
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = value.replace("đ", "d")
    return " ".join(value.split())


def main() -> None:
    dataset = read_jsonl(DATASET)
    entities = read_jsonl(ENTITIES)
    relations = read_jsonl(RELATIONS)
    chunks = read_jsonl(CHUNKS)
    chunk_ids = {chunk["chunk_id"] for chunk in chunks}
    entity_by_name = {normalize(entity["name"]): entity for entity in entities}

    required = {
        "id", "question", "ground_truth", "gold_chunk_ids", "gold_entities",
        "gold_relations", "question_type", "answerable", "validation_status",
    }
    records = []
    counts = {"verified": 0, "pending_validation": 0, "no_evidence_found": 0}

    for sample in dataset:
        missing = sorted(required - set(sample))
        invalid_fields = []
        if not isinstance(sample.get("id"), str) or not sample["id"]:
            invalid_fields.append("id")
        if not isinstance(sample.get("question"), str) or not sample["question"].strip():
            invalid_fields.append("question")
        if not isinstance(sample.get("ground_truth"), str) or not sample["ground_truth"].strip():
            invalid_fields.append("ground_truth")
        for field in ("gold_chunk_ids", "gold_entities", "gold_relations"):
            if not isinstance(sample.get(field), list):
                invalid_fields.append(field)

        question = normalize(sample["question"])
        matched_entities = []
        candidate_chunk_ids = set()
        for entity in entities:
            names = [entity["name"]] + entity.get("aliases", [])
            if any(normalize(name) and normalize(name) in question for name in names):
                matched_entities.append(entity["entity_id"])
                candidate_chunk_ids.update(
                    cid for cid in entity.get("chunk_ids", []) if cid in chunk_ids
                )

        relation_evidence = set()
        matched_relations = []
        for relation in relations:
            evidence = set(relation.get("evidence_chunk_ids") or [])
            evidence &= chunk_ids
            if evidence and (
                relation["source"] in matched_entities
                or relation["target"] in matched_entities
            ):
                relation_evidence |= evidence
                matched_relations.append(relation["relation_id"])
                candidate_chunk_ids |= evidence

        if candidate_chunk_ids:
            status = "pending_validation"
            counts["pending_validation"] += 1
        else:
            status = "no_evidence_found"
            counts["no_evidence_found"] += 1

        records.append({
            "id": sample["id"],
            "status": status,
            "validation_status": "pending validation",
            "missing_fields": missing,
            "invalid_fields": invalid_fields,
            "matched_entity_ids": matched_entities,
            "candidate_chunk_ids": sorted(candidate_chunk_ids),
            "matched_relation_ids": matched_relations,
            "relation_evidence_chunk_ids": sorted(relation_evidence),
            "original_validation_status": sample.get("validation_status"),
            "source_dataset": "evaluation_dataset.jsonl",
        })

    OUTPUT.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )
    REPORT.write_text(
        "# Dataset validation and corpus mapping\n\n"
        "This file reports automatic corpus mapping only. It does not alter "
        "`evaluation_dataset.jsonl` or claim gold chunks are verified.\n\n"
        "## Counts\n\n"
        f"- Verified: **{counts['verified']}**\n"
        f"- Pending validation: **{counts['pending_validation']}**\n"
        f"- No evidence found: **{counts['no_evidence_found']}**\n\n"
        "## Status rules\n\n"
        "- `verified`: requires manual or reproducible external Qdrant/Neo4j/corpus evidence; currently none.\n"
        "- `pending_validation`: entity or relation evidence candidate found in local JSONL snapshots.\n"
        "- `no_evidence_found`: no matching entity or relation evidence chunk found in local JSONL snapshots.\n"
        "- `gold_chunk_ids` remains empty and must not be inferred from candidate mappings.\n",
        encoding="utf-8",
    )
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
