# Interface Web — RAG Auditável de Guias de Saúde

Backend em `backend/`. Planejamento em `5_planejamento_review_claude.md`.

## Status por fase

- **Fase 0 — Fundação** ✅ código pronto e verificado (imports, `/health` = 276 vetores, filtros de escopo). O `/ask` ao vivo exige `GEMINI_API_KEY`.
- **Fase 1 — Evidência (Nível A + B)** ✅ `evidence.py` verificado offline (borda na página recuperada + realce de citação).
- **Fases 2–6** — pendentes.

## Rodar o backend

```bash
cd backend
cp .env.example .env      # preencha GEMINI_API_KEY
uv sync
uv run uvicorn app:app --reload
# GET  http://127.0.0.1:8000/health
# POST http://127.0.0.1:8000/ask   {"question": "Sintomas de hipoglicemia?"}
```

O índice Chroma é **reaproveitado** de `../data_extraction_th/chroma_db` (coleção
`guias_saude`, 276 vetores) — não é preciso re-ingerir. Para re-taggear os guias
com `owner_type=public` (habilita `scope=official`) ou ingerir novos PDFs:

```bash
uv run python ingest.py        # re-ingesta os guias oficiais
uv run python evidence.py      # demo offline do PDF de evidências
```

## Módulos (`backend/`)

| Arquivo | Papel |
|---------|-------|
| `config.py` | settings via `.env`, factories de cliente Gemini e vector store (lazy) |
| `embeddings.py` | `GeminiEmbeddings` (multimodal, do notebook) |
| `ingest.py` | split de PDF, embedding por página, upsert no Chroma com IDs estáveis |
| `retrieval.py` | busca semântica + normalização dos hits (escopo público/privado) |
| `generation.py` | resposta multimodal (Fase 0: texto; Fase 2: JSON + thinking) |
| `evidence.py` | PDF de evidências (Níveis A/B) com PyMuPDF |
| `textutils.py` | `has_text_layer` |
| `schemas.py` | modelos Pydantic da API |
| `app.py` | FastAPI (`/health`, `/ask`) |
