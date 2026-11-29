"""Nạp chunk + entity + quan hệ vào Neo4j Aura. Chạy lại nhiều lần an toàn (MERGE).

    uv add neo4j python-dotenv google-genai
    uv run python load_graph.py            # nạp đầy đủ
    uv run python load_graph.py --no-embed # bỏ qua embedding (chỉ nạp đồ thị)
"""
import collections, json, re, sys
from graph_common import DIM, HERE, embed, get_driver, read_jsonl

NODE_TYPES = {
    "Person", "Place", "Polity", "Source", "Event", "Concept", "AdminUnit",
    "Institution", "Office", "Law",
}
REL_TYPE = re.compile(r"^[A-Z_]+$")
CACHE = HERE / ".embed_cache.json"

SCHEMA = [
    "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
    "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE",
    f"""CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS
        FOR (c:Chunk) ON (c.embedding)
        OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM},
                                `vector.similarity_function`: 'cosine'}}}}""",
    "CREATE FULLTEXT INDEX entity_names IF NOT EXISTS FOR (e:Entity) ON EACH [e.name, e.aliases]",
]


def chunk_embeddings(chunks, do_embed):
    if not do_embed:
        return {}
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [c for c in chunks if cache.get(c["chunk_id"], {}).get("text") != c["text_for_embedding"]]
    if todo:
        print(f"Embedding {len(todo)} chunk bằng gemini-embedding-001 ({DIM} chiều)...")
        vecs = embed([c["text_for_embedding"] for c in todo], "RETRIEVAL_DOCUMENT")
        for c, v in zip(todo, vecs):
            cache[c["chunk_id"]] = {"text": c["text_for_embedding"], "vec": v}
        CACHE.write_text(json.dumps(cache))
    return {k: v["vec"] for k, v in cache.items()}


def main():
    do_embed = "--no-embed" not in sys.argv
    chunks = read_jsonl("chunks_all.jsonl")
    entities = read_jsonl("entities_all.jsonl")
    relations = read_jsonl("relations_all.jsonl")
    vecs = chunk_embeddings(chunks, do_embed)
    driver = get_driver()

    with driver.session() as s:
        for q in SCHEMA:
            s.run(q)
        s.run("CALL db.awaitIndexes(300)")

        # 1) Chunk
        rows = []
        for c in chunks:
            r = dict(chunk_id=c["chunk_id"], text=c["text"], breadcrumb=c["breadcrumb"],
                     section_no=c["section_no"], section=c["section"], subsection=c["subsection"],
                     years=c["years_mentioned"], chunk_index=c["chunk_index"],
                     word_count=c["word_count"], embedding=vecs.get(c["chunk_id"]))
            rows.append(r)
        s.run("""UNWIND $rows AS r
                 MERGE (c:Chunk {chunk_id: r.chunk_id})
                 SET c.text=r.text, c.breadcrumb=r.breadcrumb, c.section_no=r.section_no,
                     c.section=r.section, c.subsection=r.subsection, c.years=r.years,
                     c.chunk_index=r.chunk_index, c.word_count=r.word_count
                 FOREACH (_ IN CASE WHEN r.embedding IS NULL THEN [] ELSE [1] END |
                          SET c.embedding = r.embedding)""", rows=rows)
        s.run("""UNWIND $rows AS r
                 MATCH (a:Chunk {chunk_id: r.chunk_id}), (b:Chunk {chunk_id: r.next_chunk_id})
                 MERGE (a)-[:NEXT]->(b)""",
              rows=[{"chunk_id": c["chunk_id"], "next_chunk_id": c["next_chunk_id"]}
                    for c in chunks if c["next_chunk_id"]])

        # 2) Entity (mỗi loại một nhãn phụ)
        by_type = collections.defaultdict(list)
        for e in entities:
            assert e["type"] in NODE_TYPES, e["type"]
            by_type[e["type"]].append(e)
        for t, rows in by_type.items():
            s.run(f"""UNWIND $rows AS r
                      MERGE (e:Entity {{entity_id: r.entity_id}})
                      SET e:{t}, e.type=r.type, e.name=r.name, e.aliases=r.aliases,
                          e.description=r.description, e.mention_count=r.mention_count""", rows=rows)

        # 3) MENTIONED_IN
        s.run("""UNWIND $rows AS r
                 MATCH (e:Entity {entity_id: r.entity_id}), (c:Chunk {chunk_id: r.chunk_id})
                 MERGE (e)-[:MENTIONED_IN]->(c)""",
              rows=[{"entity_id": e["entity_id"], "chunk_id": c}
                    for e in entities for c in e["chunk_ids"]])

        # 4) Quan hệ lịch sử (tên quan hệ không tham số hoá được -> kiểm tra whitelist)
        by_rel = collections.defaultdict(list)
        for r in relations:
            assert REL_TYPE.match(r["type"]), r["type"]
            by_rel[r["type"]].append({k: r.get(k) for k in
                ("relation_id", "source", "target", "year", "year_to", "evidence_chunk_ids",
                 "note", "office", "role", "outcome")})
        for t, rows in by_rel.items():
            s.run(f"""UNWIND $rows AS r
                      MATCH (a:Entity {{entity_id: r.source}}), (b:Entity {{entity_id: r.target}})
                      MERGE (a)-[x:{t} {{relation_id: r.relation_id}}]->(b)
                      SET x.year=r.year, x.year_to=r.year_to, x.evidence_chunk_ids=r.evidence_chunk_ids,
                          x.note=r.note, x.office=r.office, x.role=r.role, x.outcome=r.outcome""",
                  rows=rows)

        # 5) Kiểm tra
        print("Chunk  :", s.run("MATCH (c:Chunk) RETURN count(c) AS n").single()["n"], "(kỳ vọng", len(chunks), ")")
        print("NEXT   :", s.run("MATCH ()-[r:NEXT]->() RETURN count(r) AS n").single()["n"], "(kỳ vọng", len(chunks) - 1, ")")
        print("Entity :", s.run("MATCH (e:Entity) RETURN count(e) AS n").single()["n"], "(kỳ vọng", len(entities), ")")
        n_rel = s.run("MATCH (:Entity)-[r]->(:Entity) WHERE r.relation_id IS NOT NULL RETURN count(r) AS n").single()["n"]
        print("Quan hệ:", n_rel, "(kỳ vọng", len(relations), ")")
        if do_embed:
            n = s.run("MATCH (c:Chunk) WHERE c.embedding IS NOT NULL RETURN count(c) AS n").single()["n"]
            print("Chunk có embedding:", n)
    driver.close()


if __name__ == "__main__":
    main()
