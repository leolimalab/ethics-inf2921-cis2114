"""Geração do PDF de evidências.

Monta um PDF contendo as páginas recuperadas, com:
- borda âmbar indicando que a página foi usada pelo RAG (Nível A — sempre);
- realce amarelo dos trechos citados quando localizáveis (Nível B);
- nota com fonte, página e score.

Não depende do modelo — opera só sobre os PDFs originais e os hits/citações.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import fitz  # pymupdf

from config import resolve_pdf_path

HL_PAGE = (1, 0.72, 0.2)    # âmbar  -> página recuperada (borda)
HL_QUOTE = (1, 0.95, 0.4)   # amarelo -> trecho citado


@dataclass
class EvidenceItem:
    source: str            # nome do arquivo (para a legenda)
    source_path: str       # caminho do PDF (resolvido por resolve_pdf_path)
    page_num: int
    score: float
    quotes: list[str] = field(default_factory=list)


def _norm(s: str) -> str:
    return " ".join(s.split())


def _fuzzy_search(page: "fitz.Page", quote: str) -> list["fitz.Rect"]:
    """Busca tolerante a espaços/quebras: tenta o texto normalizado e, se falhar,
    o trecho inicial (lida com hifenização/quebras de linha no meio da frase)."""
    q = _norm(quote)
    rects = page.search_for(q)
    if rects:
        return rects
    words = q.split()
    if len(words) >= 4:
        return page.search_for(" ".join(words[:8]))
    return []


def build_validation_pdf(
    items: list[EvidenceItem],
    out_path: str | Path,
    compact: bool = True,  # reservado: compact=False (doc inteiro) entra depois
) -> Path:
    out = fitz.open()
    for it in items:
        src_path = resolve_pdf_path(it.source_path or it.source)
        src = fitz.open(str(src_path))
        idx = it.page_num - 1
        if idx < 0 or idx >= src.page_count:
            src.close()
            continue

        out.insert_pdf(src, from_page=idx, to_page=idx)
        page = out[-1]

        # Nível B: realça cada citação localizável.
        for quote in it.quotes:
            for r in page.search_for(_norm(quote)) or _fuzzy_search(page, quote):
                annot = page.add_highlight_annot(r)
                annot.set_colors(stroke=HL_QUOTE)
                annot.set_info(content=f"Citado (score={it.score:.3f})")
                annot.update()

        # Nível A: borda indicando página recuperada (sempre).
        r = page.rect
        page.draw_rect(
            fitz.Rect(r.x0 + 4, r.y0 + 4, r.x1 - 4, r.y1 - 4),
            color=HL_PAGE,
            width=3,
        )
        note = page.add_text_annot(
            (12, 12),
            f"{it.source} · pág. {it.page_num} · score {it.score:.3f}",
        )
        note.set_info(title="Evidência RAG")
        note.update()
        src.close()

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(str(out_path))
    out.close()
    return out_path


if __name__ == "__main__":  # Demo offline (sem API): marca páginas dos guias.
    diabetes = "guias/Livro_GuiaRapido-DiabetesMellitus_PDFDigital_20231113.pdf"
    items = [
        EvidenceItem(source=Path(diabetes).name, source_path=diabetes, page_num=1,
                     score=0.58, quotes=["DIABETES MELLITUS"]),
        EvidenceItem(source=Path(diabetes).name, source_path=diabetes, page_num=98,
                     score=0.58),
        EvidenceItem(source=Path(diabetes).name, source_path=diabetes, page_num=8,
                     score=0.58),
    ]
    out = build_validation_pdf(items, "storage/demo_evidence.pdf")
    doc = fitz.open(str(out))
    print(f"[evidence] Gerado {out} com {doc.page_count} páginas.")
    for i, p in enumerate(doc):
        print(f"  página {i+1}: {len(p.annots() and list(p.annots()) or [])} anotações")
    doc.close()
