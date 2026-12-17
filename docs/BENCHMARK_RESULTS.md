# Benchmark Results

## First live run

Experiment `b348f292af23`, timestamp `20261216-154136`, against 20 records in `evaluation_dataset.jsonl`.

Live infrastructure was verified:

- Qdrant collection `historical_chunks3`: 207 points.
- Neo4j: 207 chunks, 433 entities, 745 relations.
- No original dataset or gold chunk IDs were modified.

| Strategy | Completed | Errors | Mean answer correctness | Mean retrieval recall@5 | Mean total latency |
|---|---:|---:|---:|---:|---:|
| A | 20 | 0 | 0.629375 | 0.0 | 2497.057 ms |
| B | 20 | 0 | 0.660942 | 0.0 | 4730.788 ms |
| C | 20 | 0 | 0.655971 | 0.0 | 6113.790 ms |
| D | 20 | 0 | 0.672449 | 0.0 | 6979.074 ms |
| E | 20 | 0 | 0.616985 | 0.0 | 2820.757 ms |

After retry and resume, all five strategies completed 20/20 samples with no remaining sample errors. This is an infrastructure-complete run, but it is not a gold-verified retrieval ranking.

Retrieval recall is 0.0 because `gold_chunk_ids` remains empty/pending corpus alignment, not because retrieval necessarily missed verified evidence.

## Verified-dataset live run

Experiment `79ff681c2dda` used `evaluation/verified_dataset.jsonl`. This copy contains only:

- 2 directly verified gold records: `q001`, `q002`.
- 5 pending validation records.
- 13 no-evidence-found records.
- The original `evaluation_dataset.jsonl` remains unchanged.

All A-E samples completed with no remaining sample errors.

| Strategy | Mean answer correctness | Mean retrieval recall@5 | LLM judge correctness | Mean faithfulness | Mean latency |
|---|---:|---:|---:|---:|---:|
| A | 0.644446 | 0.083333 | 0.100000 | 0.850000 | 2666.104 ms |
| B | 0.644352 | 0.100000 | 0.100000 | 0.850000 | 4914.491 ms |
| C | 0.654854 | 0.100000 | 0.200000 | 0.850000 | 7386.552 ms |
| D | 0.670964 | 0.100000 | 0.150000 | 0.850000 | 7590.853 ms |
| E | 0.657029 | 0.083333 | 0.150000 | 0.850000 | 2835.700 ms |
| F | 0.620705 | 0.100000 | 0.200000 | 0.900000 | 6267.093 ms |

These numbers do not establish a winner: most records do not have verified gold evidence,
and LLM judge scores are not a replacement for corpus-grounded human validation.

## Strategy F live attempt

Experiment `721f818d4030` attempted Strategy F with Dense + BM25 + RRF + Jina reranker + Neo4j graph retrieval.

All 20 samples failed at the Jina reranker with HTTP 402 (`Payment Required`). No F answer,
graph evidence, judge score, or retrieval metric was produced. This is a provider-account
failure, not a result of Strategy F quality.

## Strategy F rerun with provider preflight

Experiment `2b7f7e5a1ef6` reran F with a single reranker preflight before sample execution.
The preflight confirmed HTTP 402 `Payment Required` from Jina. The runner then marked all 20
F samples with the same provider error without making 20 concurrent or repeated reranker calls.

No F answers or metrics were produced. This run is not usable for ranking.

## Repeated-run status

Two additional judged repeat directories were created:

- `20261216-162258-4b39bcd7b776`
- `20261216-163332-ea764d992cca`

The first repeat has provider-complete or mostly provider-complete results, but the second
repeat was heavily affected by Jina 429 responses for B/C/D. It is therefore not safe to
use as a complete standard-deviation estimate until reranker runs finish without provider
errors. The aggregation utility is available at `evaluation/aggregate_runs.py`.

## Comparison template

| Strategy | Completed | Errors | Retrieval Recall@5 | Answer Correctness | Mean Latency | Cost |
|---|---:|---:|---:|---:|---:|---:|
| A | - | - | - | - | - | - |
| B | - | - | - | - | - | - |
| C | - | - | - | - | - | - |
| D | - | - | - | - | - | - |
| E | - | - | - | - | - | - |
| F | - | - | - | - | - | - |

## Required reporting

For every run include:

- Experiment ID and timestamp.
- Dataset path and record count.
- Provider/model versions.
- Exact config used.
- Mean and standard deviation for repeated runs.
- Error and timeout counts.
- Verification status of the gold chunks.
- Retrieval, generation, latency, and cost caveats.

Do not infer that a strategy wins based only on deterministic answer-correctness overlap.
