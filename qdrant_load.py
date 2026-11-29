
"""Upsert chapter chunks to Qdrant using Gemini dense vectors and BM25 sparse vectors."""

import os
import uuid

from qdrant_client import QdrantClient, models
from qdrant_client.models import PointStruct
from fastembed import SparseTextEmbedding

from graph_common import DIM, embed, read_jsonl

COLLECTION = os.getenv("QDRANT_COLLECTION", "historical_chunks3")
SPARSE_MODEL = "Qdrant/bm25"

# Giảm batch để hạn chế WriteTimeout
BATCH_SIZE = 16

# Thời gian chờ tối đa: 300 giây
TIMEOUT = 300


def main():
    url = os.environ["QDRANT_URL"]
    api_key = os.getenv("QDRANT_API_KEY") or None

    client = QdrantClient(
        url=url,
        api_key=api_key,
        timeout=TIMEOUT,
    )

    chunks = read_jsonl("chunks_all.jsonl")
    total = len(chunks)

    print(f"Tổng số chunks: {total}")

    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config={
                "dense": models.VectorParams(
                    size=DIM,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                "bm25": models.SparseVectorParams(
                    modifier=models.Modifier.IDF
                )
            },
        )

    sparse_model = SparseTextEmbedding(model_name=SPARSE_MODEL)

    uploaded = 0

    for start in range(0, total, BATCH_SIZE):
        batch_chunks = chunks[start:start + BATCH_SIZE]

        print(
            f"\nĐang xử lý chunks "
            f"{start + 1}-{start + len(batch_chunks)}/{total}"
        )

        texts = [c["text_for_embedding"] for c in batch_chunks]

        # Dense embedding từ Gemini
        dense_vectors = embed(texts, "RETRIEVAL_DOCUMENT")

        # Sparse embedding từ FastEmbed BM25
        sparse_vectors = list(sparse_model.embed(texts))

        points = []

        for c, dense, sparse in zip(
            batch_chunks,
            dense_vectors,
            sparse_vectors,
        ):
            points.append(
                PointStruct(
                    id=str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            c["chunk_id"],
                        )
                    ),
                    vector={
                        "dense": dense,
                        "bm25": models.SparseVector(
                            indices=sparse.indices.tolist(),
                            values=sparse.values.tolist(),
                        ),
                    },
                    payload={
                        "chunk_id": c["chunk_id"],
                        "text": c["text"],
                        "text_for_embedding": c["text_for_embedding"],
                        "breadcrumb": c["breadcrumb"],
                        "chunk_index": c["chunk_index"],
                    },
                )
            )

        # Upload lên Qdrant
        client.upload_points(
            collection_name=COLLECTION,
            points=points,
            batch_size=BATCH_SIZE,
            wait=True,
        )

        uploaded += len(points)

        print(f"Đã upload: {uploaded}/{total} points")

    print(
        f"\nHoàn tất! Đã upsert {uploaded} chunks "
        f"vào collection {COLLECTION!r}."
    )


if __name__ == "__main__":
    main()

