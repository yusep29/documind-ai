import uuid
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import requests

from app.config import settings, BASE_DIR
from app.engine import (
    ingest, list_documents, delete_document, retrieve, ask_ollama,
    collection_name, chroma_client
)

app = FastAPI(title="DocuMind AI", version="1.0.0",
              description="Local RAG chatbot for PDF, DOCX, TXT and CSV")

class ChatRequest(BaseModel):
    question: str
    collection: str = "default"

@app.get("/api/health")
def health():
    try:
        r = requests.get(f"{settings.OLLAMA_HOST.rstrip('/')}/api/tags", timeout=5)
        r.raise_for_status()
        models = [m.get("name") for m in r.json().get("models", [])]
        return {
            "status": "ok",
            "ollama": "connected",
            "configured_model": settings.OLLAMA_MODEL,
            "model_available": settings.OLLAMA_MODEL in models,
            "available_models": models
        }
    except Exception as exc:
        return {"status": "degraded", "ollama": "disconnected", "error": str(exc)}

@app.get("/api/collections")
def collections():
    return {"collections": [c.name for c in chroma_client.list_collections()]}

@app.post("/api/collections")
def create_collection(name: str = Form(...)):
    try:
        safe = collection_name(name)
        chroma_client.get_or_create_collection(name=safe, metadata={"hnsw:space": "cosine"})
        return {"name": safe, "created": True}
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@app.get("/api/documents")
def documents(collection: str = "default"):
    try:
        return {"documents": list_documents(collection)}
    except Exception as exc:
        raise HTTPException(400, str(exc))

@app.post("/api/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    collection: str = Form("default")
):
    original = Path(file.filename or "upload").name
    ext = Path(original).suffix.lower()
    if ext not in {".pdf", ".docx", ".txt", ".csv"}:
        raise HTTPException(400, "Format file harus PDF, DOCX, TXT, atau CSV.")
    safe_collection = collection_name(collection)
    dest_dir = Path(settings.UPLOAD_PATH) / safe_collection
    dest_dir.mkdir(parents=True, exist_ok=True)
    temp_path = dest_dir / f"{uuid.uuid4().hex}{ext}"
    try:
        content = await file.read()
        if len(content) > 25 * 1024 * 1024:
            raise HTTPException(413, "Ukuran file maksimal 25 MB.")
        temp_path.write_bytes(content)
        result = ingest(temp_path, original, safe_collection)
        return {"message": "Dokumen berhasil diproses.", **result, "collection": safe_collection}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"Gagal memproses dokumen: {exc}")
    finally:
        if temp_path.exists():
            temp_path.unlink()

@app.delete("/api/documents/{doc_id}")
def remove_document(doc_id: str, collection: str = "default"):
    try:
        deleted = delete_document(collection, doc_id)
        if not deleted:
            raise HTTPException(404, "Dokumen tidak ditemukan.")
        return {"deleted": True}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, str(exc))

@app.post("/api/chat")
def chat(body: ChatRequest):
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "Pertanyaan tidak boleh kosong.")
    try:
        contexts = retrieve(question, body.collection)
        if not contexts:
            return {
                "answer": "Belum ada dokumen dalam collection ini. Silakan upload dokumen terlebih dahulu.",
                "sources": []
            }
        # A conservative distance guard: cosine distance closer to 0 is more similar.
        relevant = [c for c in contexts if c["distance"] <= 0.85]
        if not relevant:
            return {
                "answer": "Informasi yang relevan tidak ditemukan dalam dokumen yang tersedia.",
                "sources": []
            }
        answer = ask_ollama(question, relevant)
        sources = [{
            "filename": c["filename"],
            "page": c["page"],
            "excerpt": c["text"][:350],
            "distance": round(c["distance"], 4)
        } for c in relevant]
        return {"answer": answer, "sources": sources}
    except requests.RequestException as exc:
        raise HTTPException(503, f"Ollama tidak dapat dihubungi: {exc}")
    except Exception as exc:
        raise HTTPException(500, str(exc))

@app.get("/")
def home():
    return FileResponse(BASE_DIR / "frontend" / "index.html")

app.mount("/static", StaticFiles(directory=BASE_DIR / "frontend"), name="static")
