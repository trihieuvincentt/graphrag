# Experiment Design

## Objective

Compare five retrieval configurations under the same generation settings and top-K budget.

## Controlled variables

- Dataset and question order.
- Chunk IDs and corpus snapshots.
- Gemini embedding model.
- Qdrant collection.
- BM25 sparse model.
- Jina reranker model.
- Generation model and prompt.
- Final top-K context limit.
- Qdrant candidate limit.
- Graph fact and evidence limits.

## Configuration isolation

Only the retrieval components listed by each strategy differ. Strategy C is capped to the same `top_k` as B and cannot add graph chunks beyond the final context budget.

## Reuse and leakage prevention

The original dataset is not edited by the benchmark or mapping scripts. Gold chunk IDs must remain empty until separately verified. Retrieval results must not be reused as ground truth.

## Runs

Run all strategies:

```powershell
python -m evaluation.benchmark --strategies A B C D E
```

Run one strategy:

```powershell
python -m evaluation.benchmark --strategies C
```

Run with a custom dataset:

```powershell
python -m evaluation.benchmark --dataset evaluation/dataset.jsonl --strategies A B C
```

## Bias risks

- External service outages or quota limits can create sample errors.
- Graph evidence availability depends on Neo4j state.
- Provider latency varies with network conditions.
- Qdrant index freshness affects all dense/hybrid strategies.
- LLM-as-a-Judge scores are not ground truth.
- Lexical answer correctness is a conservative deterministic signal, not a semantic judge.

## Result isolation

Every run creates a timestamp-plus-ID directory under `results/`. Existing runs are never overwritten by a normal run.
