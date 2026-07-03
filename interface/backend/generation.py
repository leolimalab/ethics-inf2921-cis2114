"""Geração de resposta (Fase 0: texto simples, multimodal).

Anexa as páginas recuperadas como PDF ao prompt do Gemini e retorna a resposta
em texto. A resposta estruturada (JSON com citações + validação) e a captura do
resumo de raciocínio entram na Fase 2.
"""
from __future__ import annotations

import io

from google.genai import types
from pypdf import PdfReader, PdfWriter

from config import get_client, resolve_pdf_path, settings
from retrieval import Hit

SYSTEM_PROMPT = (
    "Você é um assistente clínico que responde com base APENAS nas páginas de "
    "guias rápidos de saúde anexadas. Para cada afirmação importante, cite as "
    "páginas no formato (pág. N). Se a resposta não estiver nas páginas "
    "fornecidas, diga isso explicitamente. Responda em português, de forma "
    "clara e objetiva."
)


def _page_bytes(pdf_path: str, page_num: int) -> bytes:
    reader = PdfReader(str(pdf_path))
    writer = PdfWriter()
    writer.add_page(reader.pages[page_num - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def generate_answer(question: str, hits: list[Hit], model: str | None = None) -> str:
    if not hits:
        return "Nenhuma página relevante encontrada."

    parts: list = [
        f"Pergunta: {question}\n\nResponda com base apenas nas páginas anexadas."
    ]
    for h in hits:
        pdf_path = resolve_pdf_path(h.path or h.source)
        parts.append(
            types.Part.from_bytes(
                data=_page_bytes(pdf_path, h.page), mime_type="application/pdf"
            )
        )

    resp = get_client().models.generate_content(
        model=model or settings.gen_model,
        contents=parts,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    return resp.text or ""
