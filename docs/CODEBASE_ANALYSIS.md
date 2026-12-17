# Codebase Analysis

## Scope and evidence

This report describes the repository as implemented. It is based on the Python modules, JSONL data files, tests, configuration, and local service behavior available in the workspace. It does not claim that external Neo4j or Qdrant services contain the expected data unless connectivity is verified.

## Architecture

The application is a small FastAPI service:

- `app.py` serves the static chat UI, exposes health endpoints, and converts chat requests into RAG responses.
- `graph_retrieve.py` contains the production retrieval and answer-generation pipeline.
- `graph_common.py` loads environment configuration, creates the Neo4j driver, and provides Gemini embedding helpers.
- `qdrant_load.py` uploads dense Gemini vectors and FastEmbed BM25 sparse vectors to Qdrant.
- `load_graph.py` creates Neo4j constraints/indexes and loads chunks, entities, aliases, and relations.
- `web/` contains the existing browser client.
- `chunks_all.jsonl`, `entities_all.jsonl`, and `relations_all.jsonl` are the local knowledge-base source snapshots.
- `evaluation_dataset.jsonl` is the initial evaluation question set.

The current runtime flow is:

1. The FastAPI endpoint receives a question.
2. Gemini embeds the question for dense retrieval.
3. FastEmbed generates a BM25 sparse query vector.
4. Qdrant performs dense and sparse searches.
5. RRF combines both result lists.
6. Jina reranks the fused chunks.
7. Corpus entity names and aliases are matched against the question.
8. Neo4j returns incident relations and evidence chunk IDs.
9. Graph evidence chunks are fetched and reranked into the result.
10. Gemini receives one shared context/prompt and generates the answer.

## Ingestion and data pipeline

The repository contains 207 JSONL chunk records, 433 entity records, and 745 relation records in the local snapshots.

`qdrant_load.py`:

- Uses collection `historical_chunks3` unless `QDRANT_COLLECTION` overrides it.
- Creates named dense and sparse vectors: `dense` and `bm25`.
- Uses Gemini `gemini-embedding-001` at 3072 dimensions for document embeddings.
- Uses FastEmbed `Qdrant/bm25` for sparse embeddings.
- Stores chunk ID, text, breadcrumb, and chunk index in the payload.
- Uploads in batches of 16.

No chunking implementation is present in this repository; chunk records and embedding text arrive pre-generated in `chunks_all.jsonl`. Existing chunk metadata includes source file, chapter, section, heading, chunk index, adjacent chunk IDs, word count, years, entities, relation IDs, text, and text_for_embedding.

`load_graph.py`:

- Creates Chunk and Entity uniqueness constraints.
- Creates a 3072-dimension Neo4j vector index for Chunk embeddings.
- Creates a full-text index over entity names and aliases.
- Loads Chunk, NEXT, Entity, MENTIONED_IN, and typed relationship structures.
- Uses relation evidence chunk IDs as relationship properties.
- Supports `--no-embed` to skip Gemini document embeddings.

## Retrieval implementation

### Dense retrieval

Dense retrieval is implemented by `embed(..., "RETRIEVAL_QUERY")` and `QdrantClient.query_points(..., using="dense")`. The embedding model and 3072-dimension contract are reused from `graph_common.py`.

### BM25 retrieval

BM25 uses `fastembed.SparseTextEmbedding(model_name="Qdrant/bm25")`. Queries are embedded and sent to Qdrant using the `bm25` sparse vector name.

### RRF

The hybrid fusion currently uses a fixed constant `RRF_K = 60` and adds `1 / (60 + rank)` for each dense/BM25 rank. It does not expose RRF configuration.

### Reranking

Jina Reranker v3.5 is called over hybrid candidates. It is also used over graph evidence chunks. There is no fallback reranker or local reranker.

### Entity and alias matching

Entity matching is currently:

- Accent-insensitive.
- Name and alias substring matching inside a whitespace-padded query.
- Restricted to a small set of entity types.
- Sensitive to short and phrase-level names.

It returns entity IDs rather than matched names. The corpus aliases are reused directly from `entities_all.jsonl`; there is no separate alias index or fuzzy matcher.

### Knowledge Graph retrieval

Graph retrieval is implemented in `graph_retrieve.py`:

- Matches entities in the question.
- Queries Neo4j for all incident entity relations.
- Reads evidence chunk IDs from relation properties.
- Removes chunk IDs already selected by hybrid retrieval.
- Fetches graph evidence chunk rows and reranks up to `max_graph_chunks`.
- Optionally fetches NEXT neighbors when `with_neighbors=True`.

The implementation is one-hop from matched entities and incident relations. It does not implement multi-hop traversal.

### Context construction and generation

The shared prompt is in `graph_retrieve.py`. It combines graph fact lines and chunk text, with citations by chunk ID. Generation uses Gemini with the environment-configured generation model or `gemini-2.5-flash`.

No context-token budget or controlled context budget is implemented. Graph evidence can increase context beyond the final hybrid result.

## Existing modules that can be reused

- `graph_common.embed` and `graph_common.EMBED_MODEL`.
- `graph_common.read_jsonl`.
- `graph_common.strip_accents`.
- Existing Qdrant collection and payload layout.
- Existing Neo4j Chunk/Entity/relationship schema.
- Existing Jina reranking HTTP integration.
- Existing `fact_line`, entity matching, RRF, prompt, and answer generation patterns.
- Existing FastAPI request and static UI.
- Existing pytest configuration and web tests.

## Required changes

1. Separate dense, BM25, RRF, reranking, entity matching, graph retrieval, context construction, and generation components.
2. Add strategy configuration for A/B/C/D/E without copying retrieval pipelines.
3. Prevent graph, BM25, or reranker calls for strategies where they are prohibited.
4. Add a consistent retrieval result schema and timing/token metadata.
5. Control and record context budgets across strategies.
6. Add retrieval and generation evaluation modules.
7. Add a benchmark runner that preserves old results using experiment IDs/timestamps.
8. Add mockable unit tests and optional external integration tests.

## Features needing implementation

- Independent dense-only retrieval.
- Dense plus reranker ablation.
- Dense plus BM25 plus RRF no-reranker ablation.
- Configurable graph retrieval.
- Entity/relation/evidence metrics.
- Benchmark resume behavior.
- Citation accuracy and LLM-as-a-Judge support.
- Context budget enforcement.
- Experiment-level seed and run configuration.
- A complete evaluation dataset with corpus-aligned gold chunk IDs.

## Risks

- Dense/BM25 index or Neo4j data may be stale or absent even if module code is present.
- Jina and Gemini providers may differ in availability and quota.
- FastEmbed sparse query behavior may depend on model cache and runtime versions.
- Graph evidence currently has no deduplication beyond exclusion of selected IDs and reranking.
- Neighbor retrieval can add adjacent chunks without a clear budget or provenance.
- Entity substring matching can produce false positives and may miss aliases or normalized phrases.
- Qdrant point IDs and payload IDs must remain consistent with corpus chunk IDs.
- Graph relation properties or evidence IDs may not exist in Qdrant or local JSONL.
- Running benchmark requests concurrently could change provider quotas and latency measurements.
- The existing prompt differs by mode and must be standardized for fair generation comparison.

## Features not implemented or not verified

- Fair five-strategy execution.
- Corpus-aligned gold chunk IDs in `evaluation_dataset.jsonl`.
- Verification of external Qdrant collection contents.
- Verification of Neo4j data and relationship evidence.
- Multi-hop graph traversal.
- Retrieval/generation metrics.
- Automated benchmark resume.
- Cost estimation from authoritative model pricing.
- Test coverage for retrieval, graph, reranking, or benchmark behavior.

## Initial evaluation dataset assessment

The original `evaluation_dataset.jsonl` contains 20 valid JSON objects. It has no missing top-level fields in the inspected records, but all 20 records have empty `gold_chunk_ids`, `answerable` is `null`, and `validation_status` is `needs_corpus_alignment`. These records are therefore not verified benchmark ground truth.

The dataset must remain unchanged until a copy and separate validation/mapping process is complete.
