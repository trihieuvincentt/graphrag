import retrieval


def candidate_chunks(prefix):
    return [
        {"id": f"{prefix}-1", "text": "mot", "breadcrumb": "A", "score": 0.9},
        {"id": f"{prefix}-2", "text": "hai", "breadcrumb": "B", "score": 0.8},
    ]


def test_strategy_a_uses_dense_only(monkeypatch):
    calls = []
    monkeypatch.setattr(
        retrieval,
        "_dense_candidates",
        lambda question, candidate_k: calls.append("dense") or candidate_chunks("d"),
    )
    monkeypatch.setattr(
        retrieval,
        "_bm25_candidates",
        lambda *args: calls.append("bm25") or candidate_chunks("b"),
    )
    monkeypatch.setattr(
        retrieval.gr,
        "_rerank",
        lambda *args: calls.append("rerank") or candidate_chunks("r"),
    )
    monkeypatch.setattr(
        retrieval.gr,
        "match_entities",
        lambda *args: calls.append("entities") or ["e1"],
    )

    result = retrieval.retrieve("cau hoi", strategy="A")

    assert calls == ["dense"]
    assert result["strategy"] == "A"
    assert result["config"]["knowledge_graph"] is False
    assert [chunk["id"] for chunk in result["chunks"]] == ["d-1", "d-2"]


def test_strategy_b_uses_hybrid_and_reranker_not_graph(monkeypatch):
    calls = []
    monkeypatch.setattr(retrieval, "_dense_candidates", lambda *args: calls.append("dense") or candidate_chunks("d"))
    monkeypatch.setattr(retrieval, "_bm25_candidates", lambda *args: calls.append("bm25") or candidate_chunks("b"))
    monkeypatch.setattr(retrieval.gr, "_rerank", lambda question, candidates, top_n: calls.append("rerank") or candidate_chunks("r")[:top_n])
    monkeypatch.setattr(retrieval.gr, "match_entities", lambda *args: calls.append("entities") or ["e1"])

    result = retrieval.retrieve("cau hoi", strategy="B")

    assert calls == ["dense", "bm25", "rerank"]
    assert result["matched_entities"] == []
    assert result["relations"] == []


def test_strategy_c_uses_graph(monkeypatch):
    monkeypatch.setattr(retrieval, "_dense_candidates", lambda *args: candidate_chunks("d"))
    monkeypatch.setattr(retrieval, "_bm25_candidates", lambda *args: candidate_chunks("b"))
    monkeypatch.setattr(retrieval.gr, "_rerank", lambda *args: candidate_chunks("r"))
    monkeypatch.setattr(retrieval.gr, "match_entities", lambda *args: ["e1"])
    monkeypatch.setattr(
        retrieval,
        "_graph_retrieve",
        lambda *args: (
            [{"rid": "r1", "src": "a", "rel": "x", "tgt": "b", "ev": ["g1"]}],
            [{"id": "g1", "text": "bang chung", "breadcrumb": "G"}],
            [{"entity_id": "e1", "name": "a"}],
        ),
    )

    result = retrieval.retrieve("cau hoi", strategy="C")

    assert result["matched_entities"] == ["e1"]
    assert result["relations"][0]["relation_id"] == "r1"
    assert "g1" in [chunk["id"] for chunk in result["chunks"]]


def test_strategy_d_uses_dense_and_reranker_not_bm25_or_graph(monkeypatch):
    calls = []
    monkeypatch.setattr(retrieval, "_dense_candidates", lambda *args: calls.append("dense") or candidate_chunks("d"))
    monkeypatch.setattr(retrieval, "_bm25_candidates", lambda *args: calls.append("bm25") or candidate_chunks("b"))
    monkeypatch.setattr(retrieval.gr, "_rerank", lambda *args: calls.append("rerank") or candidate_chunks("r"))
    monkeypatch.setattr(retrieval.gr, "match_entities", lambda *args: calls.append("entities") or ["e1"])

    result = retrieval.retrieve("cau hoi", strategy="D")

    assert calls == ["dense", "rerank"]
    assert result["config"]["knowledge_graph"] is False


def test_strategy_e_uses_hybrid_rrf_without_reranker_or_graph(monkeypatch):
    calls = []
    monkeypatch.setattr(retrieval, "_dense_candidates", lambda *args: calls.append("dense") or candidate_chunks("d"))
    monkeypatch.setattr(retrieval, "_bm25_candidates", lambda *args: calls.append("bm25") or candidate_chunks("b"))
    monkeypatch.setattr(retrieval.gr, "_rerank", lambda *args: calls.append("rerank") or candidate_chunks("r"))
    monkeypatch.setattr(retrieval.gr, "match_entities", lambda *args: calls.append("entities") or ["e1"])

    result = retrieval.retrieve("cau hoi", strategy="E")

    assert calls == ["dense", "bm25"]
    assert result["config"]["reranker"] is False
    assert result["config"]["knowledge_graph"] is False


def test_strategy_f_uses_hybrid_reranker_and_graph(monkeypatch):
    calls = []
    monkeypatch.setattr(
        retrieval,
        "_dense_candidates",
        lambda *args: calls.append("dense") or candidate_chunks("d"),
    )
    monkeypatch.setattr(
        retrieval,
        "_bm25_candidates",
        lambda *args: calls.append("bm25") or candidate_chunks("b"),
    )
    monkeypatch.setattr(
        retrieval.gr,
        "_rerank",
        lambda *args: calls.append("rerank") or candidate_chunks("r"),
    )
    monkeypatch.setattr(retrieval.gr, "match_entities", lambda *args: ["e1"])
    monkeypatch.setattr(
        retrieval,
        "_graph_retrieve",
        lambda *args: (
            [{"rid": "r1", "src": "a", "rel": "x", "tgt": "b", "ev": ["g1"]}],
            [{"id": "g1", "text": "bang chung", "breadcrumb": "G"}],
            [{"entity_id": "e1", "name": "a"}],
        ),
    )

    result = retrieval.retrieve("cau hoi", strategy="F")

    assert calls == ["dense", "bm25", "rerank"]
    assert result["config"]["bm25"] is True
    assert result["config"]["rrf"] is True
    assert result["config"]["reranker"] is True
    assert result["config"]["knowledge_graph"] is True
    assert result["matched_entities"] == ["e1"]
