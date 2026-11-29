"""Tiện ích dùng chung: kết nối Neo4j Aura, embedding Gemini, đọc JSONL."""
import json, os, pathlib, time, unicodedata
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv(pathlib.Path(__file__).parent / ".env")
HERE = pathlib.Path(__file__).parent
EMBED_MODEL = "gemini-embedding-001"
DIM = 3072  # phải khớp vector.dimensions của index


def read_jsonl(name):
    with open(HERE / name, encoding="utf8") as f:
        return [json.loads(line) for line in f if line.strip()]


def get_driver():
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    driver.verify_connectivity()
    return driver


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()


# ---- Embedding Gemini -------------------------------------------------------
# Nếu project `rag` của bạn đã có hàm embedding, hãy thay thân hàm này bằng hàm đó
# (giữ nguyên model, số chiều 3072 và task_type tương ứng: tài liệu / câu hỏi).
_client = None


def embed(texts, task_type="RETRIEVAL_DOCUMENT", batch=20):
    """Trả về list vector 3072 chiều. task_type: RETRIEVAL_DOCUMENT | RETRIEVAL_QUERY."""
    global _client
    from google import genai
    from google.genai import types

    if _client is None:
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    out = []
    for i in range(0, len(texts), batch):
        res = _client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts[i:i + batch],
            config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=DIM),
        )
        out.extend(list(e.values) for e in res.embeddings)
        if i + batch < len(texts):
            time.sleep(0.5)
    assert all(len(v) == DIM for v in out), "số chiều embedding không phải 3072"
    return out
