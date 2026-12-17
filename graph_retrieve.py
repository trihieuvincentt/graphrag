"""Hybrid retrieval: Qdrant dense + BM25, RRF, Jina reranker, Neo4j graph enrichment.

    python graph_retrieve.py "Vì sao nhà Đường suy yếu ở thế kỷ IX?"
"""
import os, re, sys
import requests
import time
from qdrant_client import QdrantClient, models
from fastembed import SparseTextEmbedding
from graph_common import DIM, embed, get_driver, read_jsonl, strip_accents

COLLECTION = os.getenv("QDRANT_COLLECTION", "historical_chunks3")
RRF_K = 60
_driver = None
_qdrant = None
_sparse_model = None
_ENTS = None


def _db():
    global _driver
    if _driver is None:
        _driver = get_driver()
    return _driver


def _qdrant_client():
    global _qdrant
    if _qdrant is None:
        _qdrant = QdrantClient(url=os.environ["QDRANT_URL"], api_key=os.getenv("QDRANT_API_KEY") or None)
    return _qdrant


def _sparse():
    global _sparse_model
    if _sparse_model is None:
        _sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")
    return _sparse_model


def _entities():
    global _ENTS
    if _ENTS is None:
        _ENTS = read_jsonl("entities_all.jsonl")
    return _ENTS


def match_entities(question, types=("Person", "Place", "Polity", "AdminUnit", "Source", "Event", "Concept")):
    q = " " + strip_accents(question) + " "
    found = []
    for e in _entities():
        if e["type"] not in types:
            continue
        for name in [e["name"]] + e["aliases"]:
            n = strip_accents(name)
            if len(n) >= 4 and re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", q):
                found.append(e["entity_id"])
                break
    return found


def _hybrid_candidates(question, candidate_k):
    client = _qdrant_client()
    qvec = embed([question], "RETRIEVAL_QUERY")[0]
    sparse = next(_sparse().query_embed(question))
    dense_result = client.query_points(
        collection_name=COLLECTION, query=qvec, using="dense", limit=candidate_k,
        with_payload=True,
    ).points
    sparse_result = client.query_points(
        collection_name=COLLECTION,
        query=models.SparseVector(indices=sparse.indices.tolist(), values=sparse.values.tolist()),
        using="bm25", limit=candidate_k, with_payload=True,
    ).points
    fused = {}
    docs = {}
    for result in (dense_result, sparse_result):
        for rank, point in enumerate(result, start=1):
            cid = point.payload["chunk_id"]
            docs.setdefault(cid, point.payload)
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (RRF_K + rank)
    ordered = sorted(fused, key=fused.get, reverse=True)
    return [
        {"id": cid, "text": docs[cid]["text"], "breadcrumb": docs[cid]["breadcrumb"],
         "idx": docs[cid]["chunk_index"], "rrf_score": fused[cid]}
        for cid in ordered
    ]


def _rerank(question, candidates, top_n):
    if not candidates:
        return []
    api_key = os.environ["JINA_API_KEY"]
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(
                "https://api.jina.ai/v1/rerank",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": "jina-reranker-v3.5", "query": question,
                      "documents": [c["text"] for c in candidates], "top_n": min(top_n, len(candidates))},
                timeout=60,
            )
            response.raise_for_status()
            break
        except requests.HTTPError as exc:
            last_error = exc
            if response.status_code != 429 or attempt == 2:
                raise
            time.sleep(2 ** attempt)
    else:
        raise last_error
    results = response.json()["results"]
    reranked = []
    for result in results:
        c = dict(candidates[result["index"]])
        c["score"] = round(float(result["relevance_score"]), 6)
        reranked.append(c)
    return reranked


def retrieve(question, k=5, candidate_k=30, max_graph_chunks=4, max_facts=30, with_neighbors=False):
    candidates = _hybrid_candidates(question, candidate_k)
    chunks = _rerank(question, candidates, k)
    ent_ids = match_entities(question)
    selected_ids = [c["id"] for c in chunks]
    with _db().session() as s:
        facts = []
        if ent_ids:
            facts = s.run("""
              MATCH (a:Entity)-[r]->(b:Entity)
              WHERE r.relation_id IS NOT NULL AND (a.entity_id IN $ids OR b.entity_id IN $ids)
              WITH a, r, b, type(r) AS relation_type
              RETURN a.name AS src, relation_type AS rel, b.name AS tgt, r.year AS year, r.year_to AS year_to,
                     r.office AS office, r.role AS role, r.note AS note, r.outcome AS outcome,
                     r.evidence_chunk_ids AS ev, r.relation_id AS rid
              ORDER BY CASE WHEN relation_type IN ['CONTRIBUTED_TO','LED_TO','MANIFESTED_IN','ENABLED'] THEN 0 ELSE 1 END,
                       coalesce(r.year, 9999), r.relation_id
              LIMIT $lim""", ids=ent_ids, lim=max_facts).data()
        graph_ids = list({cid for f in facts for cid in (f["ev"] or [])} - set(selected_ids))
        if graph_ids:
            rows = s.run("""MATCH (c:Chunk) WHERE c.chunk_id IN $ids
                           RETURN c.chunk_id AS id, c.breadcrumb AS breadcrumb, c.text AS text, c.chunk_index AS idx""",
                         ids=graph_ids).data()
            extra = _rerank(question, rows, max_graph_chunks)
            chunks.extend(extra)
        if with_neighbors and selected_ids:
            rows = s.run("""MATCH (c:Chunk)-[:NEXT]-(n:Chunk) WHERE c.chunk_id IN $ids
                           RETURN DISTINCT n.chunk_id AS id, n.breadcrumb AS breadcrumb, n.text AS text,
                                          n.chunk_index AS idx""", ids=selected_ids).data()
            known = {c["id"] for c in chunks}
            chunks.extend({**r, "score": 0.0} for r in rows if r["id"] not in known)
    return dict(question=question, chunks=chunks, facts=facts, matched_entities=ent_ids)


def fact_line(f):
    year = f"{f['year']}" if f["year"] else ""
    if f["year_to"]:
        year += f"–{f['year_to']}"
    extra = "; ".join(x for x in (f["office"], f["role"], f["outcome"], f["note"]) if x)
    ev = ", ".join(f["ev"] or [])
    return f"- {f['src']} —[{f['rel']}{' ' + year if year else ''}]→ {f['tgt']}" + \
           (f" ({extra})" if extra else "") + f" [{ev}]"


PROMPT = """Bạn là trợ lý lịch sử Việt Nam. Chỉ trả lời dựa trên NGỮ CẢNH và QUAN HỆ ĐỒ THỊ bên dưới.
Quy tắc:
- Nếu ngữ cảnh không đủ thông tin, nói rõ là không đủ; không bịa thêm.
- Phân biệt NGUYÊN NHÂN (điều gây ra) với BIỂU HIỆN/HỆ QUẢ (điều xảy ra do đó). Không đặt hệ quả vào mục nguyên nhân.
- Diễn đạt lại bằng lời của bạn, không chép nguyên văn cả đoạn; giữ nguyên tên riêng và năm.
- Gắn nguồn dạng [c1-xxx] sau mỗi ý. Viết tiếng Việt chuẩn, có dấu cách đầy đủ.

QUAN HỆ ĐỒ THỊ:
{facts}

NGỮ CẢNH:
{context}

CÂU HỎI: {question}
TRẢ LỜI:"""


def build_prompt(question, res):
    facts = "\n".join(fact_line(f) for f in res["facts"]) or "(không có)"
    context = "\n\n".join(f"[{c['id']}] ({c['breadcrumb']})\n{c['text']}" for c in res["chunks"])
    return PROMPT.format(facts=facts, context=context, question=question)


def generate_answer(question, res=None, model=None, return_usage=False):
    """Generate a grounded Vietnamese answer from retrieved chunks and graph facts."""
    from google import genai

    if res is None:
        res = retrieve(question)
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=model or os.getenv("GEMINI_GENERATION_MODEL", "gemini-2.5-flash"),
        contents=build_prompt(question, res),
    )
    answer = response.text or "Không tạo được câu trả lời từ ngữ cảnh hiện có."
    if not return_usage:
        return answer
    usage = getattr(response, "usage_metadata", None)
    return {
        "answer": answer,
        "usage": {
            "input_tokens": getattr(usage, "prompt_token_count", None),
            "output_tokens": getattr(usage, "candidates_token_count", None),
        },
        "model": model or os.getenv("GEMINI_GENERATION_MODEL", "gemini-2.5-flash"),
    }


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Vì sao nhà Đường suy yếu ở thế kỷ IX?"
    res = retrieve(q)
    print("Entity nhận diện:", res["matched_entities"])
    print("Chunk:", [(c["id"], c["score"]) for c in res["chunks"]])
    print("\n".join(fact_line(f) for f in res["facts"]))
    print("\n=== CÂU TRẢ LỜI ===\n" + generate_answer(q, res))
