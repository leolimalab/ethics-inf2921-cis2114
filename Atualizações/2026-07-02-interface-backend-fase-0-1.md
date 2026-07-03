# Interface Web — Backend Fase 0 + Fase 1

**Timestamp:** 2026-07-02T00:00
**Branch:** `feature/interface-web`

## Contexto / motivação

Início da implementação da interface web multiusuário para o RAG de guias de
saúde, seguindo o planejamento consolidado em
`interface/5_planejamento_review_claude.md`. Objetivo desta sessão: Fase 0
(fundação — extrair o notebook em módulos e corrigir a API) e Fase 1 (PDF de
evidências).

## Diagnóstico (o que estava errado / faltava)

- `data_extraction_th/app.py` quebrado: importava `retrieve`/`generate_answer`/
  `count`/`embeddings` inexistentes em `app_models.py`.
- Divergência de armazenamento: `app.py` usava `./chroma_langchain_db` /
  `example_collection`; o notebook usava `./chroma_db` / `guias_saude`.
- Lógica de ingestão/consulta presa ao notebook.
- Sem PDF de evidências.

## Alterações realizadas

Novo backend em `interface/backend/` (projeto `uv` próprio), reaproveitando o
índice Chroma existente (`data_extraction_th/chroma_db`, 276 vetores) — sem
re-ingestão:

- `config.py` — settings via `.env`; factories **lazy** de cliente Gemini e
  vector store (permite `/health`/contagem sem API key); `resolve_pdf_path`.
- `embeddings.py` — `GeminiEmbeddings` (do notebook) com cliente resolvido de
  forma preguiçosa.
- `ingest.py` — `split_pdf`, `file_hash`, IDs estáveis
  (`{owner_type}:{ws}:{doc}:page:{n}`), metadados por página incl.
  `has_text_layer`; CLI para (re)ingerir guias.
- `retrieval.py` — `retrieve()` com escopo `official`/`private`/`all` e hits
  normalizados (deriva `has_text_layer` do texto quando ausente).
- `generation.py` — `generate_answer()` multimodal (Fase 0: texto simples).
- `evidence.py` — `build_validation_pdf()` (PyMuPDF): borda na página
  recuperada (Nível A) + realce de citação com fallback fuzzy (Nível B).
- `schemas.py`, `app.py` (FastAPI `/health`, `/ask`), `textutils.py`.
- `pyproject.toml`, `.env.example`, `.gitignore`, `README.md`.

## Resultados / validação

- `uv sync` OK (pymupdf incluído).
- Imports de todos os módulos OK.
- `/health` → `vectors_indexed: 276` (sem API key, graças ao cliente lazy).
- Filtros de escopo montam corretamente (`official`, `all`+ws, `source`).
- `evidence.py` demo offline: PDF de 3 páginas gerado; citação
  "DIABETES MELLITUS" localizada e realçada; borda + nota por página
  (conferido por render em PNG).

## Issues remanescentes

- `/ask` ao vivo e a geração dependem de `GEMINI_API_KEY` (usuário precisa criar
  `interface/backend/.env`). Task #11 registra a verificação pendente.
- `scope=official` só filtra corretamente após re-ingestão que grava
  `owner_type=public` (índice atual não tem esse metadado). Default `all`
  funciona.
- Fases 2–6 pendentes (geração estruturada + validação de citação, persistência
  SQLite + workspace, upload privado, frontend, avaliação).

## Arquivos tocados

Novos: `interface/backend/{config,embeddings,ingest,retrieval,generation,evidence,textutils,schemas,app}.py`,
`interface/backend/{pyproject.toml,.env.example,.gitignore}`, `interface/README.md`,
`interface/5_planejamento_review_claude.md` (e revisões anteriores),
este registro e `Atualizações/README.md`.
