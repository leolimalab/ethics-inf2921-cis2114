"""Configuração central do backend.

Carrega variáveis de `.env` e centraliza caminhos, nomes de coleção e os
factories de cliente Gemini e vector store. Por padrão aponta para o índice
Chroma já existente em `data_extraction_th/`, evitando re-ingestão.
"""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# interface/backend/config.py -> parents[2] == raiz do repositório
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DATA_DIR = _REPO_ROOT / "data_extraction_th"


def _path(env: str, default: Path) -> Path:
    raw = os.getenv(env)
    return Path(raw).expanduser().resolve() if raw else default


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    chroma_dir: Path = _path("CHROMA_DIR", _DATA_DIR / "chroma_db")
    # Diretório-base para resolver o metadado `path` (ex.: "guias/....pdf").
    guides_dir: Path = _path("GUIDES_DIR", _DATA_DIR)
    # Uploads privados e cache de PDFs de evidência.
    storage_dir: Path = _path("STORAGE_DIR", Path(__file__).resolve().parent / "storage")
    collection_name: str = os.getenv("COLLECTION_NAME", "guias_saude")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "gemini-embedding-2-preview")
    gen_model: str = os.getenv("GEN_MODEL", "gemini-2.5-flash")
    default_k: int = int(os.getenv("DEFAULT_K", "5"))
    # Limiar mínimo de caracteres úteis para considerar que a página tem
    # camada de texto aproveitável (usado na validação de citações).
    text_layer_min_chars: int = int(os.getenv("TEXT_LAYER_MIN_CHARS", "40"))

    def require_api_key(self) -> str:
        if not self.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY não configurada. Copie .env.example para .env "
                "e preencha a chave."
            )
        return self.gemini_api_key


settings = Settings()


@functools.lru_cache(maxsize=1)
def get_client():
    """Cliente Gemini (google-genai). Lê a chave do ambiente."""
    from google import genai

    settings.require_api_key()
    return genai.Client(api_key=settings.gemini_api_key)


@functools.lru_cache(maxsize=1)
def get_vector_store():
    """Vector store Chroma reutilizando o índice existente."""
    from langchain_chroma import Chroma

    from embeddings import GeminiEmbeddings

    return Chroma(
        collection_name=settings.collection_name,
        # Passa a factory (não o cliente) para não exigir a API key só para
        # abrir a coleção / contar vetores.
        embedding_function=GeminiEmbeddings(get_client, settings.embedding_model),
        persist_directory=str(settings.chroma_dir),
        collection_metadata={"hnsw:space": "cosine"},
    )


def resolve_pdf_path(meta_path: str) -> Path:
    """Resolve o metadado `path`/`source_path` para um caminho absoluto.

    Aceita caminho absoluto, relativo a `guides_dir` ou só o nome do arquivo.
    """
    p = Path(meta_path)
    if p.is_absolute() and p.exists():
        return p
    candidate = (settings.guides_dir / meta_path).resolve()
    if candidate.exists():
        return candidate
    # Fallback: procurar pelo nome dentro de guides_dir/guias.
    name = p.name
    for base in (settings.guides_dir, settings.guides_dir / "guias"):
        alt = base / name
        if alt.exists():
            return alt
    return candidate
