# Evaluation Guide

## Retrieval metrics

For retrieved chunk IDs `R` and gold IDs `G`:

- Recall@K = `|R ∩ G| / |G|`
- Precision@K = `|R ∩ G| / |R|`
- MRR@K = `1 / rank(first gold result)`, or 0 if absent
- Hit rate@K = 1 if at least one gold result is retrieved
- Context coverage = `|R ∩ G| / |G|`

These metrics apply only when gold chunk IDs have been verified.

## Graph metrics

- Entity matching accuracy: matched entity IDs intersected with gold entities, divided by gold entities.
- Relation precision/recall: relation labels from graph results compared with gold relation labels.
- Evidence chunk recall: evidence chunks retrieved intersected with relation evidence IDs, divided by relation evidence IDs.

Graph metric denominators must be populated only from confirmed evidence.

## Generation metrics

- Answer correctness: deterministic lexical overlap by default.
- Faithfulness: reserved for a validated LLM judge or human annotation.
- Citation accuracy: valid citations divided by all citations emitted in the answer.

The benchmark stores `null` for faithfulness when no judge is configured.

## Latency

The benchmark records dense, sparse, RRF, reranking, graph, generation, and total latency using `time.perf_counter()`.

## Dataset status

The original dataset is an initial unverified corpus alignment dataset. Candidate mappings are stored separately in `evaluation/dataset_mapping.jsonl`; they must not be copied into `gold_chunk_ids` without evidence verification.
