"""Recuperação: busca semântica no Chroma e normalização dos hits.

Retorna páginas com score, caminho do PDF e metadados necessários para gerar
evidência e validar citações. O filtro por `workspace_id` (escopo público x
privado) é aplicado quando os metadados existem; o índice atual só tem guias
públicos, então o default recupera tudo.
"""
from __future__ import annotations

from dataclasses import dataclass

from config import get_vector_store, settings
from textutils import has_text_layer


@dataclass
class Hit:
    source: str
    path: str
    page: int
    score: float
    document_id: str
    owner_type: str
    workspace_id: str | None
    has_text_layer: bool
    page_text: str


def _build_filter(source: str | None, scope: str, workspace_id: str | None) -> dict | None:
    clauses: list[dict] = []
    if source:
        clauses.append({"source": source})
    if scope == "official":
        clauses.append({"owner_type": "public"})
    elif scope == "private":
        clauses.append({"owner_type": "workspace"})
        clauses.append({"workspace_id": workspace_id or "__none__"})
    elif scope == "all" and workspace_id:
        # público OU privado deste workspace
        clauses.append(
            {"$or": [{"owner_type": "public"}, {"workspace_id": workspace_id}]}
        )
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def retrieve(
    question: str,
    k: int | None = None,
    *,
    source: str | None = None,
    scope: str = "all",
    workspace_id: str | None = None,
) -> list[Hit]:
    k = k or settings.default_k
    filtro = _build_filter(source, scope, workspace_id)
    pairs = get_vector_store().similarity_search_with_score(question, k=k, filter=filtro)

    hits: list[Hit] = []
    for doc, score in pairs:
        meta = doc.metadata
        text = doc.page_content or ""
        htl = meta.get("has_text_layer")
        if htl is None:  # índice antigo não grava o campo — deriva do texto
            htl = has_text_layer(text, settings.text_layer_min_chars)
        hits.append(
            Hit(
                source=meta.get("source", ""),
                path=meta.get("path", ""),
                page=int(meta.get("page", 0)),
                score=float(score),
                document_id=meta.get("document_id", meta.get("source", "")),
                owner_type=meta.get("owner_type", "public"),
                workspace_id=meta.get("workspace_id"),
                has_text_layer=bool(htl),
                page_text=text,
            )
        )
    return hits
