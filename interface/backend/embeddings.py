"""Embeddings Gemini multimodais (texto e páginas PDF).

Extraído do notebook `data_extraction_th/extraction.ipynb`. Mantém o mesmo
modelo e os mesmos `task_type`, para que as consultas sejam compatíveis com os
vetores já indexados.
"""
from __future__ import annotations

from typing import List

from google.genai import types
from langchain_core.embeddings import Embeddings


class GeminiEmbeddings(Embeddings):
    def __init__(self, client, model: str = "gemini-embedding-2-preview"):
        # `client` pode ser um genai.Client ou uma factory (callable) resolvida
        # de forma preguiçosa — assim construir o vector store não exige a key.
        self._client_or_factory = client
        self.model = model

    @property
    def client(self):
        c = self._client_or_factory
        if callable(c) and not hasattr(c, "models"):
            c = c()
            self._client_or_factory = c  # cacheia o cliente resolvido
        return c

    def _embed(self, contents, task_type: str) -> List[float]:
        resp = self.client.models.embed_content(
            model=self.model,
            contents=contents,
            config=types.EmbedContentConfig(task_type=task_type),
        )
        return resp.embeddings[0].values

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text, task_type="RETRIEVAL_QUERY")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t, task_type="RETRIEVAL_DOCUMENT") for t in texts]

    def embed_pdf_bytes(self, page_bytes: bytes) -> List[float]:
        part = types.Part.from_bytes(data=page_bytes, mime_type="application/pdf")
        return self._embed(part, task_type="RETRIEVAL_DOCUMENT")
