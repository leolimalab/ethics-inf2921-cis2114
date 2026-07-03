"""Ingestão de PDFs: split por página, embedding multimodal e upsert no Chroma.

Extraído e generalizado a partir de `data_extraction_th/extraction.ipynb`.
Cada página é gravada com metadados suficientes para isolamento e deleção
(`document_id`, `workspace_id`, `owner_type`, `page_num`) e para validação de
citação (`page_text`, `has_text_layer`).
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from pypdf import PdfReader, PdfWriter

from config import get_vector_store, settings
from textutils import has_text_layer


def split_pdf(path: str | Path) -> list[bytes]:
    """Divide o PDF em uma lista de bytes, um PDF de página por elemento."""
    reader = PdfReader(str(path))
    paginas: list[bytes] = []
    for page in reader.pages:
        writer = PdfWriter()
        writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        paginas.append(buf.getvalue())
        buf.close()
    return paginas


def extract_page_text(pdf_path: str | Path, page_idx: int) -> str:
    return PdfReader(str(pdf_path)).pages[page_idx].extract_text() or ""


def file_hash(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def vector_id(owner_type: str, workspace_id: str | None, document_id: str, page_num: int) -> str:
    """ID previsível do vetor — permite deleção por documento/workspace."""
    ws = workspace_id or "public"
    return f"{owner_type}:{ws}:{document_id}:page:{page_num}"


@dataclass
class IngestResult:
    document_id: str
    source: str
    pages: int
    file_hash: str


def ingest_pdf(
    pdf_path: str | Path,
    *,
    owner_type: str = "public",
    workspace_id: str | None = None,
    document_id: str | None = None,
    progress: bool = False,
) -> IngestResult:
    """Ingesta um PDF no vector store. Retorna metadados para persistência.

    `document_id` default: nome do arquivo sem extensão. Para uploads privados,
    passe `owner_type="workspace"` e o `workspace_id`.
    """
    pdf_path = Path(pdf_path)
    source = pdf_path.name
    document_id = document_id or pdf_path.stem
    fhash = file_hash(pdf_path)

    embeddings = get_vector_store()._embedding_function
    paginas = split_pdf(pdf_path)

    ids, documents, embs, metadatas = [], [], [], []
    for i, page_bytes in enumerate(paginas):
        page_num = i + 1
        if progress:
            print(f"[ingest] {source} página {page_num}/{len(paginas)}")
        text = extract_page_text(pdf_path, i)
        embs.append(embeddings.embed_pdf_bytes(page_bytes))
        documents.append(text)
        ids.append(vector_id(owner_type, workspace_id, document_id, page_num))
        metadatas.append(
            {
                "source": source,
                "path": str(pdf_path),
                "page": page_num,
                "document_id": document_id,
                "owner_type": owner_type,
                "workspace_id": workspace_id or "public",
                "file_hash": fhash,
                "has_text_layer": has_text_layer(text, settings.text_layer_min_chars),
            }
        )

    get_vector_store()._collection.upsert(
        ids=ids, documents=documents, embeddings=embs, metadatas=metadatas
    )
    return IngestResult(document_id, source, len(paginas), fhash)


def _iter_guias(guides_dir: Path) -> Iterator[Path]:
    yield from sorted((guides_dir / "guias").glob("*.pdf"))


if __name__ == "__main__":  # (Re)ingestão dos guias oficiais.
    for guia in _iter_guias(settings.guides_dir):
        res = ingest_pdf(guia, owner_type="public", progress=True)
        print(f"[ingest] OK {res.source}: {res.pages} páginas (hash {res.file_hash[:10]})")
    print(f"[ingest] Total na coleção: {get_vector_store()._collection.count()}")
