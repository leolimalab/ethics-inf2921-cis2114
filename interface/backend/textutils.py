"""Utilidades de texto compartilhadas (ingestão, recuperação, validação)."""
from __future__ import annotations


def has_text_layer(text: str | None, min_chars: int = 40) -> bool:
    """True se a página tem camada de texto aproveitável para validar citações.

    Páginas majoritariamente visuais (tabelas, fluxogramas, infográficos)
    extraem pouco ou nenhum texto — nesses casos uma citação não localizada
    não deve ser tratada como suspeita.
    """
    return len((text or "").strip()) >= min_chars
