# Dataset validation and corpus mapping

This file reports automatic corpus mapping only. It does not alter `evaluation_dataset.jsonl` or claim gold chunks are verified.

## Counts

- Verified: **0**
- Pending validation: **3**
- No evidence found: **17**

## Status rules

- `verified`: requires manual or reproducible external Qdrant/Neo4j/corpus evidence; currently none.
- `pending_validation`: entity or relation evidence candidate found in local JSONL snapshots.
- `no_evidence_found`: no matching entity or relation evidence chunk found in local JSONL snapshots.
- `gold_chunk_ids` remains empty and must not be inferred from candidate mappings.
