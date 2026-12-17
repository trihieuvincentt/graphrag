# Implementation Report

## Completed work

### Architecture

- Added `retrieval.py` with a shared configurable retrieval pipeline.
- Added strategy presets A, B, C, D, and E.
- Preserved the existing chatbot retrieval entry point and added an optional API `strategy` field.
- Added strategy selection to the web UI.
- Kept dense, BM25, RRF, reranking, and knowledge graph components independently selectable.
- Enforced a final top-K context budget for graph evidence.

### Evaluation dataset

- Read and schema-checked all 20 records in `evaluation_dataset.jsonl`.
- No top-level fields were missing in the inspected records.
- All 20 records have empty `gold_chunk_ids`.
- All 20 records have `answerable: null`.
- All 20 records have `validation_status: needs_corpus_alignment`.
- Did not modify or overwrite the original dataset.
- Generated `evaluation/dataset_mapping.jsonl`.
- Generated `evaluation/DATASET_VALIDATION.md`.
- Mapping counts:
  - Verified: 0.
  - Pending validation: 3.
  - No evidence found: 17.

Candidate mappings are not gold evidence and are not copied into the original dataset.

### Metrics and benchmark

- Added retrieval Recall, Precision, MRR, Hit Rate, and Context Coverage.
- Added relation precision/recall and evidence chunk recall helpers.
- Added deterministic answer correctness and citation accuracy.
- Added benchmark result schema, per-sample error handling, timestamp/UUID run isolation, CSV summary, and JSON summary.
- Added resume behavior for retrying within an existing latest run directory.

### Documentation

Created:

- `docs/CODEBASE_ANALYSIS.md`
- `docs/RETRIEVAL_ARCHITECTURE.md`
- `docs/EXPERIMENT_DESIGN.md`
- `docs/EVALUATION_GUIDE.md`
- `docs/BENCHMARK_RESULTS.md`

## Strategy behavior

- A: dense retrieval only.
- B: dense, BM25, RRF, reranker; no Neo4j.
- C: B plus entity and one-hop Neo4j relation/evidence retrieval.
- D: dense plus reranker; no BM25 or Neo4j.
- E: dense plus BM25 plus RRF; no reranker or Neo4j.

The graph implementation remains incident one-hop retrieval. It is not multi-hop traversal.

## Tests

`uv run pytest` completed successfully with 18 tests:

- 5 strategy component tests.
- 5 evaluation/benchmark tests.
- 6 existing chat API tests.
- 2 existing web asset tests.

## Integration validation

Live integration was verified:

- Qdrant collection `historical_chunks3` exists with 207 points.
- Neo4j contains 207 chunks, 433 entities, and 745 relations.
- A real benchmark run was executed with experiment ID `b348f292af23`.

The live run `79ff681c2dda` completed all A, B, C, D, and E samples on the separate verified dataset copy. It also ran the independent Gemini judge successfully for all 100 generation records.

Strategy F was added as the full Graph-enabled hybrid (`Dense + BM25 + RRF + Reranker + Neo4j`). A live attempt was blocked at Jina by HTTP 402 `Payment Required`, so no F results are reported.

The benchmark now includes a reranker preflight. A provider failure is detected once and propagated
to all strategy samples instead of issuing a reranker request for every question.

Strategy F live rerun `f6159a5865c4` completed 20/20 after resuming Jina 429 samples:
answer correctness 0.620705, retrieval recall 0.1, judge correctness 0.2, faithfulness 0.9,
and mean latency 6267.093 ms.

Gold evidence verification currently covers only `q001` and `q002`. The original dataset remains unchanged.

Two additional repeated-run experiments were created. Provider 429 responses made the
second repeated run incomplete for reranker strategies, so standard-deviation reporting
remains conditional until a complete repeat set is available.

The benchmark results are not a validated ranking: all gold chunk IDs are empty and the remaining gold evidence has not been corpus-verified.

The following require live environment configuration:

- `GEMINI_API_KEY`
- `JINA_API_KEY`
- `QDRANT_URL`
- `QDRANT_API_KEY` if required
- `NEO4J_URI`
- `NEO4J_USERNAME`
- `NEO4J_PASSWORD`

## Remaining work

- Verify corpus evidence against live Neo4j and Qdrant.
- Populate gold chunk IDs only after reproducible evidence verification.
- Configure and run an authoritative LLM-as-a-Judge or human faithfulness evaluation.
- Capture provider token usage and actual model cost if the provider exposes usage metadata.
- Run repeated benchmark seeds/runs and report mean and standard deviation.
- Add real integration tests for Qdrant and Neo4j.

## Pipeline impact

The existing C-style behavior is preserved as the default strategy, but it is now reached through the configurable pipeline. The original `graph_retrieve.retrieve(question)` API remains available for existing callers. No chunking, embedding model, Qdrant collection name, Neo4j schema, or original dataset content was changed.
