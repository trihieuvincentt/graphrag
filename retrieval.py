"""Configurable retrieval strategies for the Vietnamese history RAG system."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Literal

import graph_retrieve as gr


Strategy = Literal["A", "B", "C", "D", "E", "F"]


@dataclass(frozen=True)
class RetrievalConfig:
    dense: bool = True
    bm25: bool = False
    rrf: bool = False
    reranker: bool = False
    knowledge_graph: bool = False
    top_k: int = 5
    candidate_k: int = 30
    max_graph_chunks: int = 4
    max_facts: int = 30


STRATEGIES: dict[Strategy, RetrievalConfig] = {
    "A": RetrievalConfig(dense=True),
    "B": RetrievalConfig(dense=True, bm25=True, rrf=True, reranker=True),
    "C": RetrievalConfig(
        dense=True,
        bm25=True,
        rrf=True,
        reranker=True,
        knowledge_graph=True,
    ),
    "D": RetrievalConfig(dense=True, reranker=True),
    "E": RetrievalConfig(dense=True, bm25=True, rrf=True),
    "F": RetrievalConfig(
        dense=True,
        bm25=True,
        rrf=True,
        reranker=True,
        knowledge_graph=True,
    ),
}


def config_for_strategy(strategy: Strategy) -> RetrievalConfig:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown retrieval strategy: {strategy}")
    return STRATEGIES[strategy]


def _dense_candidates(question: str, candidate_k: int) -> list[dict[str, Any]]:
    client = gr._qdrant_client()
    qvec = gr.embed([question], "RETRIEVAL_QUERY")[0]
    result = client.query_points(
        collection_name=gr.COLLECTION,
        query=qvec,
        using="dense",
        limit=candidate_k,
        with_payload=True,
    ).points
    return [
        {
            "id": point.payload["chunk_id"],
            "text": point.payload["text"],
            "breadcrumb": point.payload["breadcrumb"],
            "idx": point.payload["chunk_index"],
            "dense_score": float(point.score),
            "score": float(point.score),
        }
        for point in result
    ]


def _bm25_candidates(question: str, candidate_k: int) -> list[dict[str, Any]]:
    from qdrant_client import models

    sparse = next(gr._sparse().query_embed(question))
    result = gr._qdrant_client().query_points(
        collection_name=gr.COLLECTION,
        query=models.SparseVector(indices=sparse.indices.tolist(), values=sparse.values.tolist()),
        using="bm25",
        limit=candidate_k,
        with_payload=True,
    ).points
    return [
        {
            "id": point.payload["chunk_id"],
            "text": point.payload["text"],
            "breadcrumb": point.payload["breadcrumb"],
            "idx": point.payload["chunk_index"],
            "bm25_score": float(point.score),
        }
        for point in result
    ]


def _rrf(rankings: list[list[dict[str, Any]]], rrf_k: int = 60) -> list[dict[str, Any]]:
    fused: dict[str, float] = {}
    documents: dict[str, dict[str, Any]] = {}
    for ranking in rankings:
        for rank, candidate in enumerate(ranking, start=1):
            cid = candidate["id"]
            documents.setdefault(cid, candidate)
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (rrf_k + rank)
    ordered = sorted(fused, key=fused.get, reverse=True)
    return [
        {**documents[cid], "rrf_score": fused[cid], "id": cid}
        for cid in ordered
    ]


def _graph_retrieve(
    question: str,
    selected_ids: set[str],
    ent_ids: list[str],
    config: RetrievalConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    facts: list[dict[str, Any]] = []
    graph_chunks: list[dict[str, Any]] = []
    graph_entities: list[dict[str, Any]] = []
    if not ent_ids:
        return facts, graph_chunks, graph_entities

    entities = {e["entity_id"]: e for e in gr._entities()}
    graph_entities = [entities[cid] for cid in ent_ids if cid in entities]

    with gr._db().session() as session:
        facts = session.run(
            """
            MATCH (a:Entity)-[r]->(b:Entity)
            WHERE r.relation_id IS NOT NULL
              AND (a.entity_id IN $ids OR b.entity_id IN $ids)
            WITH a, r, b, type(r) AS relation_type
            RETURN a.name AS src, relation_type AS rel, b.name AS tgt,
                   r.year AS year, r.year_to AS year_to, r.office AS office,
                   r.role AS role, r.note AS note, r.outcome AS outcome,
                   r.evidence_chunk_ids AS ev, r.relation_id AS rid
            ORDER BY CASE WHEN relation_type IN ['CONTRIBUTED_TO','LED_TO','MANIFESTED_IN','ENABLED']
                          THEN 0 ELSE 1 END,
                     coalesce(r.year, 9999), r.relation_id
            LIMIT $lim
            """,
            ids=ent_ids,
            lim=config.max_facts,
        ).data()

        graph_ids = list(
            dict.fromkeys(
                cid
                for fact in facts
                for cid in (fact["ev"] or [])
                if cid not in selected_ids
            )
        )
        if graph_ids:
            rows = session.run(
                """
                MATCH (c:Chunk)
                WHERE c.chunk_id IN $ids
                RETURN c.chunk_id AS id, c.breadcrumb AS breadcrumb,
                       c.text AS text, c.chunk_index AS idx
                """,
                ids=graph_ids,
            ).data()
            graph_chunks = gr._rerank(
                question,
                rows,
                min(config.max_graph_chunks, len(rows)),
            )
    return facts, graph_chunks, graph_entities


def retrieve(
    question: str,
    strategy: Strategy = "C",
    top_k: int | None = None,
    config: RetrievalConfig | None = None,
) -> dict[str, Any]:
    """Retrieve chunks for one strategy and return a consistent result schema."""
    if config is None:
        config = config_for_strategy(strategy)
    if top_k is not None:
        config = RetrievalConfig(
            **{**config.__dict__, "top_k": top_k}
        )

    timings: dict[str, float] = {}

    dense_start = time.perf_counter()
    dense = _dense_candidates(question, config.candidate_k) if config.dense else []
    timings["dense_retrieval_ms"] = (time.perf_counter() - dense_start) * 1000

    candidates = dense
    bm25: list[dict[str, Any]] = []
    if config.bm25:
        bm25_start = time.perf_counter()
        bm25 = _bm25_candidates(question, config.candidate_k)
        timings["bm25_retrieval_ms"] = (time.perf_counter() - bm25_start) * 1000

    if config.rrf and config.bm25:
        rrf_start = time.perf_counter()
        candidates = _rrf([dense, bm25])
        timings["rrf_ms"] = (time.perf_counter() - rrf_start) * 1000

    rerank_start = time.perf_counter()
    if config.reranker:
        chunks = gr._rerank(question, candidates, config.top_k)
    else:
        chunks = candidates[: config.top_k]
    timings["reranking_ms"] = (
        (time.perf_counter() - rerank_start) * 1000 if config.reranker else 0.0
    )

    graph_start = time.perf_counter()
    ent_ids: list[str] = []
    facts: list[dict[str, Any]] = []
    graph_chunks: list[dict[str, Any]] = []
    graph_entities: list[dict[str, Any]] = []
    if config.knowledge_graph:
        ent_ids = gr.match_entities(question)
        selected_ids = {chunk["id"] for chunk in chunks}
        facts, graph_chunks, graph_entities = _graph_retrieve(
            question,
            selected_ids,
            ent_ids,
            config,
        )
    timings["graph_retrieval_ms"] = (
        (time.perf_counter() - graph_start) * 1000 if config.knowledge_graph else 0.0
    )

    merged: list[dict[str, Any]] = []
    known: set[str] = set()
    for chunk in chunks + graph_chunks:
        cid = chunk["id"]
        if cid not in known:
            known.add(cid)
            merged.append(chunk)
        if len(merged) >= config.top_k:
            break

    relations = [
        {
            "relation_id": fact.get("rid"),
            "source": fact.get("src"),
            "relation": fact.get("rel"),
            "target": fact.get("tgt"),
            "year": fact.get("year"),
            "year_to": fact.get("year_to"),
            "evidence_chunk_ids": fact.get("ev") or [],
        }
        for fact in facts
    ]

    return {
        "question": question,
        "strategy": strategy,
        "chunks": merged,
        "facts": facts,
        "relations": relations,
        "matched_entities": ent_ids,
        "graph_entities": graph_entities,
        "graph_evidence_chunks": graph_chunks,
        "config": config.__dict__,
        "latency_ms": timings,
    }


def run_pipeline(
    question: str,
    strategy: Strategy = "C",
    top_k: int = 5,
    generate: bool = True,
) -> dict[str, Any]:
    result = retrieve(question, strategy=strategy, top_k=top_k)
    if generate:
        generation_start = time.perf_counter()
        generated = gr.generate_answer(question, result, return_usage=True)
        if isinstance(generated, dict):
            result["answer"] = generated["answer"]
            result["token_usage"] = generated["usage"]
            result["generation_model"] = generated["model"]
        else:
            result["answer"] = generated
        result["latency_ms"]["generation_ms"] = (
            time.perf_counter() - generation_start
        ) * 1000
    return result
