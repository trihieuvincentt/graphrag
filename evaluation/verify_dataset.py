"""Create a separate verification copy of the evaluation dataset.

This script only populates gold_chunk_ids for evidence that was explicitly
reviewed against chunks_all.jsonl. It never overwrites evaluation_dataset.jsonl.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "evaluation_dataset.jsonl"
CHUNKS = ROOT / "chunks_all.jsonl"
OUTPUT = ROOT / "evaluation" / "verified_dataset.jsonl"
REPORT = ROOT / "evaluation" / "GOLD_CHUNK_VERIFICATION.md"


# Evidence chunks reviewed directly against chunks_all.jsonl.
VERIFIED = {
    "q001": {
        "gold_chunk_ids": ["c3-048", "c4-004", "c4-005"],
        "reason": (
            "c3-048 and c4-004 state that Ly Cong Uan took the throne in 1009 "
            "and founded the Ly dynasty; c4-005 confirms the accession."
        ),
    },
    "q002": {
        "gold_chunk_ids": ["c4-006", "c4-007", "c4-009"],
        "reason": (
            "c4-006 states the 1010 relocation and Thang Long; c4-007 gives "
            "the decree rationale and Dai La; c4-009 confirms the move from Hoa Lu."
        ),
    },
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    samples = read_jsonl(SOURCE)
    chunks = read_jsonl(CHUNKS)
    chunk_ids = {chunk["chunk_id"] for chunk in chunks}

    verified_count = 0
    no_evidence_count = 0
    pending_count = 0

    for sample in samples:
        evidence = VERIFIED.get(sample["id"])
        if evidence:
            missing = [cid for cid in evidence["gold_chunk_ids"] if cid not in chunk_ids]
            if missing:
                raise RuntimeError(
                    f"{sample['id']} references missing evidence chunks: {missing}"
                )
            sample["gold_chunk_ids"] = evidence["gold_chunk_ids"]
            sample["validation_status"] = "verified"
            sample["verification_status"] = "verified"
            sample["verification_reason"] = evidence["reason"]
            verified_count += 1
        else:
            sample["gold_chunk_ids"] = []
            sample["validation_status"] = "needs_corpus_alignment"
            sample["verification_status"] = (
                "no_evidence_found"
                if sample["id"] not in {"q003", "q004", "q005", "q006", "q007"}
                else "pending_validation"
            )
            sample["verification_reason"] = (
                "No directly supporting corpus chunk was verified."
            )
            if sample["verification_status"] == "no_evidence_found":
                no_evidence_count += 1
            else:
                pending_count += 1

    OUTPUT.write_text(
        "".join(json.dumps(sample, ensure_ascii=False) + "\n" for sample in samples),
        encoding="utf-8",
    )

    REPORT.write_text(
        "# Gold Chunk Verification\n\n"
        "This is a verification copy. `evaluation_dataset.jsonl` is unchanged.\n\n"
        "## Counts\n\n"
        f"- Verified: **{verified_count}**\n"
        f"- Pending validation: **{pending_count}**\n"
        f"- No evidence found: **{no_evidence_count}**\n\n"
        "## Verified records\n\n"
        "- `q001`: `c3-048`, `c4-004`, `c4-005`\n"
        "- `q002`: `c4-006`, `c4-007`, `c4-009`\n\n"
        "## Evidence rule\n\n"
        "A chunk is included only when its text directly states the answer or an "
        "essential fact required to answer the question. Candidate entity/chunk "
        "matches are not promoted to gold evidence without this check.\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "verified": verified_count,
                "pending_validation": pending_count,
                "no_evidence_found": no_evidence_count,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
