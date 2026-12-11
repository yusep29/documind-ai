import csv
import io
import re
import uuid
from pathlib import Path
from typing import Any

import fitz
import pandas as pd
from docx import Document as DocxDocument
from sentence_transformers import SentenceTransformer
import chromadb
import requests

from app.config import settings

# Loaded once when the API process starts. First run downloads the model.
embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
chroma_client = chromadb.PersistentClient(path=settings.CHROMA_PATH)

def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def extract_file(path: Path) -> list[dict[str, Any]]:
    ext = path.suffix.lower()
    pages = []
    if ext == ".pdf":
        with fitz.open(path) as pdf:
            for i, page in enumerate(pdf):
                text = clean_text(page.get_text("text"))
                if text:
                    pages.append({"text": text, "page": i + 1})
    elif ext == ".docx":
        doc = DocxDocument(path)
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        text = clean_text("\n".join(parts))
        if text:
            pages.append({"text": text, "page": None})
    elif ext == ".txt":
        text = clean_text(path.read_text(encoding="utf-8-sig", errors="replace"))
        if text:
            pages.append({"text": text, "page": None})
    elif ext == ".csv":
        # Keep headers and group rows into readable text blocks.
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        if frame.empty:
            return []
        header = "Kolom: " + ", ".join(str(c) for c in frame.columns)
        rows = []
        for idx, row in frame.iterrows():
            rows.append(f"Baris {idx + 2}: " + " | ".join(
                f"{col}: {row[col]}" for col in frame.columns
            ))
        pages.append({"text": clean_text(header + "\n" + "\n".join(rows)), "page": None})
    else:
        raise ValueError("Format tidak didukung. Gunakan PDF, DOCX, TXT, atau CSV.")
    return pages

def make_chunks(pages: list[dict], chunk_size: int, overlap: int) -> list[dict]:
    chunks = []
    for item in pages:
        text = item["text"]
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            # Prefer a paragraph/sentence boundary when reasonably close.
            if end < len(text):
                boundary = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
                if boundary > start + int(chunk_size * 0.65):
                    end = boundary + 1
            piece = text[start:end].strip()
            if piece:
                chunks.append({"text": piece, "page": item.get("page")})
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks

def collection_name(name: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "-", name.strip().lower()).strip("-_")
    safe = re.sub(r"-+", "-", safe)[:40]
    if len(safe) < 3:
        raise ValueError("Nama collection minimal 3 karakter (huruf/angka).")
    return safe

def get_collection(name: str):
    return chroma_client.get_or_create_collection(
        name=collection_name(name),
        metadata={"hnsw:space": "cosine"}
    )

def ingest(path: Path, original_name: str, collection: str) -> dict:
    pages = extract_file(path)
    chunks = make_chunks(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
    if not chunks:
        raise ValueError("Tidak ada teks yang dapat diekstrak. Jika PDF berupa scan, perlu OCR.")
    col = get_collection(collection)
    doc_id = str(uuid.uuid4())
    texts = [c["text"] for c in chunks]
    vectors = embedding_model.encode(texts, normalize_embeddings=True).tolist()
    ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
    metadatas = [{
        "doc_id": doc_id,
        "filename": original_name,
        "chunk_index": i,
        "page": c["page"] if c["page"] is not None else 0
    } for i, c in enumerate(chunks)]
    col.add(ids=ids, documents=texts, embeddings=vectors, metadatas=metadatas)
    return {"document_id": doc_id, "filename": original_name, "chunks": len(chunks)}

def list_documents(collection: str) -> list[dict]:
    col = get_collection(collection)
    data = col.get(include=["metadatas"])
    docs = {}
    for meta in data.get("metadatas") or []:
        if not meta:
            continue
        did = meta["doc_id"]
        if did not in docs:
            docs[did] = {"document_id": did, "filename": meta["filename"], "chunks": 0}
        docs[did]["chunks"] += 1
    return list(docs.values())

def delete_document(collection: str, doc_id: str) -> bool:
    col = get_collection(collection)
    found = col.get(where={"doc_id": doc_id}, include=[])
    if not found.get("ids"):
        return False
    col.delete(ids=found["ids"])
    return True

def retrieve(question: str, collection: str, top_k: int | None = None) -> list[dict]:
    col = get_collection(collection)
    if col.count() == 0:
        return []
    query_vector = embedding_model.encode([question], normalize_embeddings=True).tolist()
    result = col.query(
        query_embeddings=query_vector,
        n_results=min(top_k or settings.TOP_K, col.count()),
        include=["documents", "metadatas", "distances"]
    )
    items = []
    for i, doc in enumerate(result.get("documents", [[]])[0]):
        meta = result["metadatas"][0][i]
        distance = result["distances"][0][i]
        items.append({
            "text": doc,
            "filename": meta["filename"],
            "page": meta.get("page") or None,
            "distance": float(distance)
        })
    return items

def ask_ollama(question: str, contexts: list[dict]) -> str:
    context_text = "\n\n".join(
        f"[Sumber {i+1}: {c['filename']}"
        + (f", halaman {c['page']}" if c["page"] else "")
        + f"]\n{c['text']}"
        for i, c in enumerate(contexts)
    )
    prompt = f"""Kamu adalah asisten dokumen yang menjawab dalam Bahasa Indonesia.
Jawab pertanyaan HANYA berdasarkan CONTEXT di bawah.
Jangan mengarang atau menggunakan pengetahuan di luar context.
Jika jawabannya tidak ditemukan, katakan: "Informasi tersebut tidak ditemukan dalam dokumen yang tersedia."
Berikan jawaban yang jelas dan ringkas. Jangan membuat referensi halaman sendiri.

CONTEXT:
{context_text}

PERTANYAAN:
{question}

JAWABAN:"""
    response = requests.post(
        f"{settings.OLLAMA_HOST.rstrip('/')}/api/chat",
        json={
            "model": settings.OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": 0.2}
        },
        timeout=300
    )
    response.raise_for_status()
    return response.json()["message"]["content"].strip()
