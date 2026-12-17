# Retrieval Architecture

## Shared pipeline

All strategies use the same corpus, Qdrant collection, Gemini embedding model, generation prompt, generation model setting, and final top-K budget. Components are composed through `retrieval.py`.

F is a Graph-enabled hybrid strategy:

- Dense
- BM25
- RRF
- Jina reranker
- Neo4j entity/one-hop relation/evidence retrieval

F currently has the same component configuration as C; it is exposed as a separate strategy
identifier for standalone experimentation.

```text
question
  -> dense embedding (A-F)
  -> optional BM25 sparse embedding (B, C, E, F)
  -> optional RRF (B, C, E, F)
  -> optional reranker (B, C, D, F)
  -> optional entity/Neo4j graph evidence (C, F)
  -> top-K merge under context budget
  -> Gemini generation
```

## Strategies

- **A: Dense** — dense Qdrant search only.
- **B: Hybrid** — dense plus BM25, RRF fusion, Jina reranking. No Neo4j.
- **C: Hybrid + Graph** — strategy B plus entity matching, one-hop incident relation retrieval, evidence chunks, and deduplication.
- **D: Dense + Reranker** — dense search followed by reranking.
- **E: Dense + BM25 + RRF** — hybrid fusion without reranking or graph retrieval.
- **F: Hybrid + Graph** — same configured components as C, exposed as a separate experiment ID.

## Component boundaries

The `RetrievalConfig` dataclass controls:

- `dense`
- `bm25`
- `rrf`
- `reranker`
- `knowledge_graph`
- candidate count
- final top-K
- graph fact and chunk limits

The public APIs are `retrieve(question, strategy, top_k)` and `run_pipeline(question, strategy, top_k, generate)`.

## Graph scope

Strategy C currently implements entity matching and incident, one-hop relation retrieval in Neo4j. It does not claim multi-hop traversal. Graph evidence is deduplicated against the final selected chunk IDs and is reranked before merging. The final result is capped by `top_k` so graph evidence cannot silently increase the context budget.

## Output schema

Every strategy returns question, strategy, chunks, facts, relations, matched entities, graph entities, graph evidence, configuration, and latency sections. This keeps the benchmark and chatbot surfaces consistent.
