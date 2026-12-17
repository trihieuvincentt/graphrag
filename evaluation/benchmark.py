"""Run the A/B/C/D/E/F retrieval strategies against an evaluation dataset."""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
import uuid
from pathlib import Path
from typing import Iterable

from evaluation.metrics import (
    answer_correctness,
    citation_accuracy,
    evidence_chunk_recall,
    relation_metrics,
    retrieval_metrics,
)
from evaluation.judge import judge_answer
from graph_retrieve import generate_answer
import graph_retrieve as gr
from retrieval import run_pipeline


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evaluation_dataset.jsonl"
RESULTS_ROOT = ROOT / "results"

STRATEGY_FILES = {
    "A": "A_dense.jsonl",
    "B": "B_hybrid.jsonl",
    "C": "C_graph.jsonl",
    "D": "D_dense_reranker.jsonl",
    "E": "E_hybrid_no_reranker.jsonl",
    "F": "F_hybrid_reranker_graph.jsonl",
}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(path)
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def successful_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    ids = set()
    for record in read_jsonl(path):
        if record.get("error") is None:
            ids.add(str(record.get("question_id")))
    return ids


def relation_evidence_ids(result: dict) -> set[str]:
    evidence: set[str] = set()
    for relation in result.get("relations", []):
        evidence.update(relation.get("evidence_chunk_ids") or [])
    return evidence


def _run_benchmark_once(
    strategies: Iterable[str],
    dataset_path: Path = DATASET,
    resume: bool = False,
    judge: bool = False,
    repeat_index: int = 0,
) -> Path:
    run_dir = None
    existing_summaries: dict[str, dict] = {}
    experiment_id = uuid.uuid4().hex[:12]
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    if resume:
        previous = sorted(
            RESULTS_ROOT.glob("*-*"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        ) if RESULTS_ROOT.exists() else []
        for candidate in previous:
            if (candidate / "summary.json").exists():
                run_dir = candidate
                summary = json.loads((candidate / "summary.json").read_text(encoding="utf-8"))
                experiment_id = summary.get("experiment_id", experiment_id)
                timestamp = summary.get("timestamp", timestamp)
                existing_summaries = summary.get("strategies", {})
                break
    if run_dir is None:
        run_dir = RESULTS_ROOT / f"{timestamp}-{experiment_id}"
        run_dir.mkdir(parents=True, exist_ok=False)
    for strategy, filename in STRATEGY_FILES.items():
        result_path = run_dir / filename
        if strategy not in existing_summaries and result_path.exists():
            records = read_jsonl(result_path)
            completed = [record for record in records if record.get("error") is None]
            existing_summaries[strategy] = {
                "completed": len(completed),
                "errors": len(records) - len(completed),
                "mean_answer_correctness": mean(
                    record["generation_metrics"]["answer_correctness"]
                    for record in completed
                ),
                "mean_retrieval_recall": mean(
                    record["retrieval_metrics"]["recall"] for record in completed
                ),
                "mean_latency_ms": mean(
                    record["latency_ms"].get("total_ms", 0.0) for record in completed
                ),
            }
    dataset = read_jsonl(dataset_path)
    summaries: dict[str, dict] = {}

    for strategy in strategies:
        output_path = run_dir / STRATEGY_FILES[strategy]
        already_done = successful_ids(output_path) if resume else set()
        records = read_jsonl(output_path) if resume and output_path.exists() else []
        record_by_id = {str(record["question_id"]): record for record in records}

        reranker_provider_error = None
        if strategy in {"B", "C", "D", "F"}:
            try:
                gr._rerank(
                    "__benchmark_preflight__",
                    [{
                        "id": "__preflight__",
                        "text": "Provider reranker preflight",
                        "breadcrumb": "benchmark",
                    }],
                    1,
                )
            except Exception as exc:
                reranker_provider_error = f"{type(exc).__name__}: {exc}"

        for sample in dataset:
            question_id = str(sample["id"])
            if question_id in already_done:
                continue
            if reranker_provider_error:
                record = {
                    "experiment_id": experiment_id,
                    "repeat_index": repeat_index,
                    "question_id": question_id,
                    "strategy": strategy,
                    "question": sample["question"],
                    "retrieved_chunk_ids": [],
                    "graph_entities": [],
                    "matched_entities": [],
                    "retrieved_relations": [],
                    "graph_evidence_chunks": [],
                    "generated_answer": None,
                    "ground_truth": sample.get("ground_truth"),
                    "retrieval_metrics": retrieval_metrics([], sample.get("gold_chunk_ids") or []),
                    "entity_matching_accuracy": 0.0,
                    "relation_metrics": {"relation_precision": 0.0, "relation_recall": 0.0},
                    "evidence_chunk_recall": 0.0,
                    "generation_metrics": {
                        "answer_correctness": 0.0,
                        "faithfulness": None,
                        "citation_accuracy": 0.0,
                        "llm_judge": None,
                    },
                    "latency_ms": {},
                    "token_usage": {
                        "input_tokens": None,
                        "output_tokens": None,
                        "estimated_cost": None,
                        "generation_model": None,
                        "judge_model": os.getenv("GEMINI_JUDGE_MODEL", "gemini-2.5-flash") if judge else None,
                    },
                    "error": reranker_provider_error,
                }
                record_by_id[question_id] = record
                continue
            try:
                started = time.perf_counter()
                result = run_pipeline(
                    question=sample["question"],
                    strategy=strategy,
                    top_k=5,
                    generate=True,
                )
                total_latency = (time.perf_counter() - started) * 1000
                retrieved_ids = [chunk["id"] for chunk in result["chunks"]]
                gold_ids = sample.get("gold_chunk_ids") or []
                relation_metrics_result = relation_metrics(
                    result.get("relations", []),
                    sample.get("gold_relations") or [],
                )
                evidence_ids = relation_evidence_ids(result)
                answer = result.get("answer", "")
                judge_metrics = None
                if judge:
                    try:
                        judge_metrics = judge_answer(
                            question=sample["question"],
                            ground_truth=sample.get("ground_truth", ""),
                            answer=answer,
                            context_chunks=result.get("chunks", []),
                        )
                    except Exception as judge_exc:
                        judge_metrics = {
                            "error": f"{type(judge_exc).__name__}: {judge_exc}",
                        }
                record = {
                    "experiment_id": experiment_id,
                    "repeat_index": repeat_index,
                    "question_id": question_id,
                    "strategy": strategy,
                    "question": sample["question"],
                    "retrieved_chunk_ids": retrieved_ids,
                    "graph_entities": [
                        entity.get("entity_id")
                        for entity in result.get("graph_entities", [])
                    ],
                    "matched_entities": result.get("matched_entities", []),
                    "retrieved_relations": result.get("relations", []),
                    "graph_evidence_chunks": [
                        chunk["id"] for chunk in result.get("graph_evidence_chunks", [])
                    ],
                    "generated_answer": answer,
                    "ground_truth": sample.get("ground_truth"),
                    "retrieval_metrics": retrieval_metrics(retrieved_ids, gold_ids),
                    "entity_matching_accuracy": 0.0,
                    "relation_metrics": relation_metrics_result,
                    "evidence_chunk_recall": evidence_chunk_recall(
                        retrieved_ids,
                        evidence_ids,
                    ),
                    "generation_metrics": {
                        "answer_correctness": answer_correctness(
                            answer,
                            sample.get("ground_truth", ""),
                        ),
                        "faithfulness": None,
                        "citation_accuracy": citation_accuracy(
                            answer,
                            retrieved_ids,
                        ),
                        "llm_judge": judge_metrics,
                    },
                    "latency_ms": {
                        **result.get("latency_ms", {}),
                        "total_ms": total_latency,
                    },
                    "token_usage": {
                        "input_tokens": result.get("token_usage", {}).get("input_tokens"),
                        "output_tokens": result.get("token_usage", {}).get("output_tokens"),
                        "estimated_cost": None,
                        "generation_model": result.get("generation_model"),
                        "judge_model": os.getenv("GEMINI_JUDGE_MODEL", "gemini-2.5-flash") if judge else None,
                    },
                    "error": None,
                }
            except Exception as exc:
                record = {
                    "experiment_id": experiment_id,
                    "repeat_index": repeat_index,
                    "question_id": question_id,
                    "strategy": strategy,
                    "question": sample["question"],
                    "retrieved_chunk_ids": [],
                    "graph_entities": [],
                    "matched_entities": [],
                    "retrieved_relations": [],
                    "graph_evidence_chunks": [],
                    "generated_answer": None,
                    "ground_truth": sample.get("ground_truth"),
                    "retrieval_metrics": retrieval_metrics([], sample.get("gold_chunk_ids") or []),
                    "entity_matching_accuracy": 0.0,
                    "relation_metrics": {"relation_precision": 0.0, "relation_recall": 0.0},
                    "evidence_chunk_recall": 0.0,
                    "generation_metrics": {
                        "answer_correctness": 0.0,
                        "faithfulness": None,
                        "citation_accuracy": 0.0,
                        "llm_judge": None,
                    },
                    "latency_ms": {},
                    "token_usage": {
                        "input_tokens": None,
                        "output_tokens": None,
                        "estimated_cost": None,
                        "generation_model": None,
                        "judge_model": None,
                    },
                    "error": f"{type(exc).__name__}: {exc}",
                }
            record_by_id[question_id] = record

        records = [record_by_id[str(sample["id"])] for sample in dataset
                   if str(sample["id"]) in record_by_id]

        with output_path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        completed = [record for record in records if record["error"] is None]
        summaries[strategy] = {
            "completed": len(completed),
            "errors": len(records) - len(completed),
            "mean_answer_correctness": mean(
                record["generation_metrics"]["answer_correctness"]
                for record in completed
            ),
            "mean_retrieval_recall": mean(
                record["retrieval_metrics"]["recall"] for record in completed
            ),
            "mean_latency_ms": mean(
                record["latency_ms"].get("total_ms", 0.0) for record in completed
            ),
        }

    merged_summaries = {**existing_summaries, **summaries}
    (run_dir / "summary.json").write_text(
        json.dumps(
            {
                "experiment_id": experiment_id,
                "timestamp": timestamp,
                "dataset": str(dataset_path),
                "strategies": merged_summaries,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with (run_dir / "comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["strategy", "completed", "errors", "mean_answer_correctness",
                         "mean_retrieval_recall", "mean_latency_ms"])
        for strategy in ["A", "B", "C", "D", "E", "F"]:
            summary = merged_summaries.get(strategy)
            if summary is None:
                continue
            writer.writerow([
                strategy,
                summary["completed"],
                summary["errors"],
                summary["mean_answer_correctness"],
                summary["mean_retrieval_recall"],
                summary["mean_latency_ms"],
            ])

    return run_dir


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return round(sum(values) / len(values), 6) if values else 0.0


def run_benchmark(
    strategies: Iterable[str],
    dataset_path: Path = DATASET,
    resume: bool = False,
    judge: bool = False,
    repeat: int = 1,
) -> list[Path]:
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    run_dirs = []
    for repeat_index in range(repeat):
        run_dirs.append(
            _run_benchmark_once(
                strategies=strategies,
                dataset_path=dataset_path,
                resume=resume if repeat_index == 0 else False,
                judge=judge,
                repeat_index=repeat_index,
            )
        )
    return run_dirs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run RAG strategy benchmark")
    parser.add_argument(
        "--strategies",
        nargs="+",
        choices=["A", "B", "C", "D", "E", "F"],
        default=["A", "B", "C"],
    )
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_dirs = run_benchmark(
        args.strategies,
        args.dataset.resolve(),
        args.resume,
        args.judge,
        args.repeat,
    )
    for run_dir in run_dirs:
        print(run_dir)


if __name__ == "__main__":
    main()
