import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator


ROOT_DIR = Path(__file__).resolve().parent
WEB_DIR = ROOT_DIR / "web"
load_dotenv(ROOT_DIR / ".env")

logger = logging.getLogger(__name__)
app = FastAPI(title="Trợ lý tri thức lịch sử")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    mode: Literal["auto", "search"] = "auto"
    strategy: Literal["A", "B", "C", "D", "E", "F"] = "C"

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank")
        return value


def generate_rag_answer(
    message: str,
    mode: str = "auto",
    strategy: Literal["A", "B", "C", "D", "E", "F"] = "C",
) -> dict[str, Any]:
    from graph_retrieve import fact_line, generate_answer
    from retrieval import retrieve

    result = retrieve(message, strategy=strategy)
    if mode == "search":
        sections = []
        if result["facts"]:
            sections.append("QUAN HỆ ĐỒ THỊ:\n" + "\n".join(fact_line(f) for f in result["facts"]))
        if result["chunks"]:
            sections.append(
                "ĐOẠN TÀI LIỆU:\n"
                + "\n\n".join(
                    f"[{chunk['id']}] ({chunk['breadcrumb']})\n{chunk['text']}"
                    for chunk in result["chunks"]
                )
            )
        reply = "\n\n".join(sections) or "Không tìm thấy thông tin phù hợp trong kho tri thức."
    else:
        reply = generate_answer(message, result)

    sources = [
        {
            "id": chunk["id"],
            "breadcrumb": chunk.get("breadcrumb", ""),
            "score": chunk.get("score"),
        }
        for chunk in result["chunks"]
        if chunk.get("id")
    ]
    return {
        "reply": reply,
        "sources": sources,
        "matched_entities": result["matched_entities"],
    }


def check_rag_health() -> dict[str, str]:
    from graph_retrieve import COLLECTION, _db, _qdrant_client

    required_settings = (
        "GEMINI_API_KEY",
        "JINA_API_KEY",
        "NEO4J_URI",
        "NEO4J_USERNAME",
        "NEO4J_PASSWORD",
        "QDRANT_URL",
    )
    missing = [key for key in required_settings if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Missing RAG settings: {', '.join(missing)}")

    _db().verify_connectivity()
    if not _qdrant_client().collection_exists(COLLECTION):
        raise RuntimeError(f"Qdrant collection is unavailable: {COLLECTION}")
    return {"status": "ok", "collection": COLLECTION}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health")
async def rag_health() -> dict[str, str]:
    try:
        return await asyncio.to_thread(check_rag_health)
    except Exception as exc:
        logger.exception("RAG health check failed")
        raise HTTPException(
            status_code=503,
            detail="RAG chưa sẵn sàng. Kiểm tra cấu hình .env và dịch vụ Neo4j/Qdrant.",
        ) from exc


@app.post("/api/chat")
async def chat(request: ChatRequest) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(
            generate_rag_answer,
            request.message,
            request.mode,
            request.strategy,
        )
    except Exception as exc:
        logger.exception("RAG request failed")
        raise HTTPException(
            status_code=503,
            detail="Pipeline RAG hiện không sẵn sàng. Hãy kiểm tra .env, Neo4j và Qdrant rồi thử lại.",
        ) from exc
