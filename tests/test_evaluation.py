from evaluation.metrics import (
    answer_correctness,
    citation_accuracy,
    evidence_chunk_recall,
    recall_at_k,
    relation_metrics,
)
import json

from evaluation import benchmark


def test_retrieval_metrics():
    assert recall_at_k(["c1", "c2"], ["c2", "c3"]) == 0.5


def test_relation_metrics():
    result = relation_metrics(
        [{"source": "A", "relation": "FOUNDER_OF", "target": "B"}],
        ["A - founder_of - B"],
    )
    assert result["relation_precision"] == 0.0


def test_evidence_chunk_recall():
    assert evidence_chunk_recall(["c1", "c2"], ["c1", "c3"]) == 0.5


def test_answer_and_citation_metrics():
    assert answer_correctness("Lý Công Uẩn lên ngôi năm 1009.", "Lý Công Uẩn lên ngôi năm 1009.") == 1.0
    assert citation_accuracy("Câu trả lời [c1-001].", ["c1-001"]) == 1.0


def test_benchmark_runner_creates_isolated_outputs(monkeypatch, tmp_path):
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        json.dumps({
            "id": "q-test",
            "question": "Cau hoi",
            "ground_truth": "Dap an",
            "gold_chunk_ids": ["c1"],
            "gold_entities": [],
            "gold_relations": [],
        }, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(benchmark, "RESULTS_ROOT", tmp_path / "results")
    monkeypatch.setattr(
        benchmark,
        "run_pipeline",
        lambda **kwargs: {
            "answer": "Dap an [c1]",
            "chunks": [{"id": "c1", "text": "Dap an"}],
            "relations": [],
            "graph_entities": [],
            "matched_entities": [],
            "graph_evidence_chunks": [],
            "latency_ms": {"generation_ms": 1.0},
        },
    )

    run_dirs = benchmark.run_benchmark(["A"], dataset_path)
    run_dir = run_dirs[0]

    assert (run_dir / "A_dense.jsonl").exists()
    assert (run_dir / "comparison.csv").exists()
    assert (run_dir / "summary.json").exists()


def test_verified_dataset_preserves_original_schema_and_gold_copy():
    verified_path = __import__("pathlib").Path("evaluation/verified_dataset.jsonl")
    if not verified_path.exists():
        return
    rows = [
        json.loads(line)
        for line in verified_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 20
    q001 = next(row for row in rows if row["id"] == "q001")
    assert q001["gold_chunk_ids"] == ["c3-048", "c4-004", "c4-005"]
