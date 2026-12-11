# DocuMind AI — Local RAG Document Chatbot

Chat with your own PDF, DOCX, TXT, and CSV files using a local Ollama LLM and a ChromaDB vector store.

## Requirements
- Python 3.11 or 3.12 recommended
- Ollama installed and running: https://ollama.com
- At least 8 GB RAM recommended; 16 GB is more comfortable
- Internet for the first installation and first embedding-model download

## 1. Prepare Ollama
```bash
ollama pull qwen2.5:3b
ollama serve
```
If Ollama is already running as a background service, you do not need to run `ollama serve` again.

## 2. Install Python dependencies
From the project root:

Windows PowerShell:
```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
pip install -r requirements.txt
```

Linux/macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
pip install -r requirements.txt
```

## 3. Start the app
From the project root:
```bash
uvicorn app.main:app --reload
```
Open http://localhost:8000. API docs: http://localhost:8000/docs.

For Windows, you can also double-click `run_windows.bat`. For Linux/macOS, run `bash run_linux_mac.sh`.

## How it works
1. Upload a supported document to a collection.
2. The parser extracts text and metadata (PDF page number is retained).
3. Text is split into overlapping chunks.
4. Sentence Transformers generates multilingual embeddings locally.
5. ChromaDB stores chunks, embeddings, and metadata.
6. At chat time, the question is embedded and the most similar chunks are retrieved.
7. Retrieved context is sent to Qwen through the local Ollama API.
8. The UI displays the answer and retrieved source excerpts.

## Notes and limitations
- First startup downloads the embedding model from Hugging Face. After download, embedding inference is local.
- Ollama model must be pulled separately (`ollama pull qwen2.5:3b`).
- Scanned/image-only PDFs are not OCR'd in this version. Use text-based PDFs.
- CSV files are indexed row-by-row in text form. Very large CSVs may need a tailored ingestion strategy.
- Chunk size and overlap are character-based approximations, not exact tokenizer token counts.
- The retrieval distance cutoff is a simple starting heuristic and should be evaluated with your own dataset.
- This is a local development MVP. Before production use, add authentication, file validation/virus scanning, upload quotas, robust document status tracking, and stricter CORS settings.
- The first embedding model download requires internet. Document content and inference are processed locally after the model is available.

## Configuration
Edit `.env`:
- `OLLAMA_HOST`: Ollama URL
- `OLLAMA_MODEL`: model tag installed in Ollama
- `EMBEDDING_MODEL`: Sentence Transformers model ID
- `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`: RAG parameters
