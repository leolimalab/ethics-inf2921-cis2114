"""API FastAPI do RAG de guias de saúde (Fase 0).

Endpoints:
- GET  /health  -> status + nº de vetores indexados
- POST /ask     -> resposta em texto + páginas recuperadas

Rode com:  uv run uvicorn app:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException

from config import get_vector_store
from generation import generate_answer
from retrieval import retrieve
from schemas import AskRequest, AskResponse, PageRef

app = FastAPI(title="Guia Rápido RAG — Interface")


def _count() -> int:
    return get_vector_store()._collection.count()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "vectors_indexed": _count()}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    if _count() == 0:
        raise HTTPException(
            status_code=503,
            detail="Coleção vazia. Rode a ingestão: uv run python ingest.py",
        )
    hits = retrieve(req.question, req.k, source=req.source, scope=req.scope)
    answer = generate_answer(req.question, hits)
    return AskResponse(
        answer=answer,
        pages=[
            PageRef(
                source=h.source,
                page=h.page,
                score=h.score,
                has_text_layer=h.has_text_layer,
            )
            for h in hits
        ],
    )
