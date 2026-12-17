# Gold Chunk Verification

This is a verification copy. `evaluation_dataset.jsonl` is unchanged.

## Counts

- Verified: **2**
- Pending validation: **5**
- No evidence found: **13**

## Verified records

- `q001`: `c3-048`, `c4-004`, `c4-005`
- `q002`: `c4-006`, `c4-007`, `c4-009`

## Evidence rule

A chunk is included only when its text directly states the answer or an essential fact required to answer the question. Candidate entity/chunk matches are not promoted to gold evidence without this check.
