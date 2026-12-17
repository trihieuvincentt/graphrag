# Trợ lý tri thức lịch sử

Giao diện web chạy trên FastAPI và dùng pipeline RAG hiện có trong `graph_retrieve.py` (Qdrant, Neo4j, Gemini và Jina).

## Chạy trên máy local

Mở PowerShell tại thư mục dự án:

```powershell
uv sync --group test
uv run pytest
uv run uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Mở `http://127.0.0.1:8000`. Giao diện dùng dữ liệu đã nạp sẵn; nạp tài liệu mới không thực hiện từ cửa sổ chat. Chế độ “Chỉ tìm kiếm” trả về các đoạn và quan hệ đã truy xuất, còn “Trả lời có dẫn nguồn” gọi mô hình Gemini để tổng hợp câu trả lời.

Pipeline cần các cấu hình `GEMINI_API_KEY`, `JINA_API_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`, `NEO4J_URI`, `NEO4J_USERNAME` và `NEO4J_PASSWORD` trong file `.env`. Endpoint `/health` chỉ xác nhận ứng dụng đang chạy; `/api/health` kiểm tra kết nối tới Neo4j và collection Qdrant.

## Chiến lược retrieval

API chat hỗ trợ `strategy` với giá trị `A`, `B`, `C`, `D`, `E` hoặc `F`. Mặc định là `C`. C và F đều là Hybrid + Reranker + Knowledge Graph.

```json
{"message":"Ai là người sáng lập triều Lý?","mode":"auto","strategy":"C"}
```

Chạy benchmark:

```powershell
python -m evaluation.map_dataset
python -m evaluation.benchmark --strategies A B C D E F
python -m evaluation.benchmark --strategies C
```
