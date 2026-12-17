"""Aggregate repeated benchmark runs and report mean and sample standard deviation."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def summarize(run_dirs: list[Path]) -> dict[str, dict[str, float]]:
    aggregates: dict[str, dict[str, list[float]]] = {}
    for run_dir in run_dirs:
        for strategy in ("A", "B", "C", "D", "E", "F"):
            path = run_dir / {
                "A": "A_dense.jsonl",
                "B": "B_hybrid.jsonl",
                "C": "C_graph.jsonl",
                "D": "D_dense_reranker.jsonl",
                "E": "E_hybrid_no_reranker.jsonl",
                "F": "F_hybrid_reranker_graph.jsonl",
            }[strategy]
            if not path.exists():
                continue
            rows = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            completed = [row for row in rows if row.get("error") is None]
            if not completed:
                continue
            values = aggregates.setdefault(strategy, {
                "answer_correctness": [],
                "retrieval_recall": [],
                "latency_ms": [],
                "judge_correctness": [],
                "faithfulness": [],
            })
            values["answer_correctness"].append(
                statistics.mean(
                    row["generation_metrics"]["answer_correctness"]
                    for row in completed
                )
            )
            values["retrieval_recall"].append(
                statistics.mean(
                    row["retrieval_metrics"]["recall"]
                    for row in completed
                )
            )
            values["latency_ms"].append(
                statistics.mean(
                    row["latency_ms"].get("total_ms", 0.0)
                    for row in completed
                )
            )
            judge_rows = [
                row["generation_metrics"]["llm_judge"]
                for row in completed
                if isinstance(row["generation_metrics"].get("llm_judge"), dict)
                and "correctness" in row["generation_metrics"]["llm_judge"]
            ]
            if judge_rows:
                values["judge_correctness"].append(
                    statistics.mean(row["correctness"] for row in judge_rows)
                )
                values["faithfulness"].append(
                    statistics.mean(row["faithfulness"] for row in judge_rows)
                )

    output: dict[str, dict[str, float]] = {}
    for strategy, metrics in aggregates.items():
        output[strategy] = {}
        for metric, values in metrics.items():
            if not values:
                continue
            output[strategy][f"{metric}_mean"] = round(statistics.mean(values), 6)
            output[strategy][f"{metric}_std"] = round(
                statistics.stdev(values) if len(values) > 1 else 0.0,
                6,
            )
    return output


def main() -> None:
    run_dirs = [Path(arg) for arg in sys.argv[1:]]
    if not run_dirs:
        run_dirs = sorted(
            (path for path in RESULTS.iterdir() if path.is_dir()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )[:3]
    output = summarize(run_dirs)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
