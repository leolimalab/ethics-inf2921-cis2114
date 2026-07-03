# Planejamento — Interface Web Multiusuário para o RAG de Guias de Saúde

> **Status:** planejamento (MVP local) · **Base:** `data_extraction_th/` · **Última atualização:** 2026-07-02

---

## 1. Contexto e objetivo

O `data_extraction_th` é um protótipo de **RAG multimodal** sobre guias rápidos de saúde do Ministério da Saúde (Diabetes Mellitus e Pré-Natal). Hoje ele funciona só localmente, para um usuário, a partir de um notebook.

O objetivo deste planejamento é evoluí-lo para uma **interface web multiusuário** que permita:

1. **Incluir novos documentos** pela própria interface (upload).
2. **Analisar toda a camada de *thinking*** do modelo durante o RAG (raciocínio auditável).
3. **Gerar um PDF anotado** com os trechos recuperados marcados, para o usuário **validar e confrontar** a resposta com a fonte.
4. Demais melhorias de qualidade, transparência e robustez.

### Decisões do MVP

| Tema | Decisão |
|------|---------|
| **Deploy** | Roda **localmente** (Docker Compose). |
| **Upload** | **Qualquer usuário** pode subir documentos **privados**; guias oficiais ficam num acervo público compartilhado. |
| **Login** | **Sem autenticação por enquanto** — identificação por `workspace_id` (sessão/cookie). O modelo de dados já carrega o campo `owner` para plugar auth depois **sem migração**. |

---

## 2. Diagnóstico do estado atual

### Como funciona hoje

- **Ingestão** (`extraction.ipynb`): quebra o PDF **página a página** → gera embedding **multimodal** de cada página (`GeminiEmbeddings.embed_pdf_bytes`, sobre os *bytes* do PDF) → persiste no **Chroma local** (coleção `guias_saude`, espaço cosine, `./chroma_db`). Hoje há 276 vetores.
- **Recuperação + geração** (`agent.py::answer_question`): busca semântica top-k (com filtro opcional por `source`) → anexa cada página recuperada como PDF ao prompt do **Gemini 2.5 Flash** (multimodal) → resposta em português com citações `(pág. N)` e lista de fontes com *score*.

### Problemas a corrigir

1. **`app.py` está quebrado**: importa `retrieve`, `generate_answer`, `count` e `embeddings` que **não existem** em `app_models.py` (que só define os modelos Pydantic).
2. **Inconsistência de armazenamento**: `app.py` usa `persist_directory="./chroma_langchain_db"` e coleção `example_collection`, enquanto o notebook grava em `./chroma_db`, coleção `guias_saude`.
3. **Lógica presa no notebook**: `pipeline()` (ingestão) e a query só existem no `.ipynb`, sem módulo reutilizável.
4. **Single-user, sem estado**: sem sessões, histórico, isolamento entre usuários nem upload.
5. **A camada de *thinking* é descartada**: hoje só se guarda `resp.text`; o raciocínio do Gemini 2.5 é perdido.

### ⚠️ Granularidade da recuperação = página

O embedding é **por página inteira**. Logo, "o trecho recuperado" que o sistema realmente conhece **é a página**, não um parágrafo. Isso é decisivo para o desenho do **PDF anotado** (seção 6).

---

## 3. Arquitetura alvo (MVP local)

```
┌─────────────┐     ┌──────────────────────────┐     ┌─────────────────┐
│  Frontend   │────▶│  Backend FastAPI (async) │────▶│  Gemini API     │
│  Next.js/   │     │  /ask (SSE streaming)    │     │  2.5 Flash +    │
│  React      │◀────│  /documents (upload)     │◀────│  thinking       │
└─────────────┘     │  /ingest (worker/fila)   │     └─────────────────┘
                    │  /answers/{id}/evidence  │     ┌─────────────────┐
                    │  workspace_id (sessão)   │────▶│ Chroma + Postgres│
                    └──────────────────────────┘     │ (público/privado)│
                                                      └─────────────────┘
```

**Stack:**

- **Backend:** FastAPI (async), streaming via **SSE**.
- **Persistência de metadados:** Postgres (workspaces, conversas/mensagens, documentos, feedback).
- **Vetores:** Chroma — coleção **pública** (guias oficiais) + coleção/filtro **privado por `workspace`**.
- **Fila/worker:** Redis + worker para ingestão assíncrona (upload não bloqueia o request).
- **Frontend:** Next.js/React com chat, painel de raciocínio, visualizador de PDF (PDF.js).
- **Orquestração:** **Docker Compose** (backend, worker, postgres, redis, frontend).

**Isolamento sem login:** cada visitante recebe um `workspace_id` (cookie/sessão). Uploads vão para uma coleção privada filtrada por esse id; os guias oficiais ficam numa coleção pública lida por todos. Todo vetor/registro carrega `owner` desde já → auth (Google OAuth ou e-mail/senha) entra depois só preenchendo `owner` com o usuário real.

---

## 4. Refatoração de base (Fase 0)

Extrair a lógica do notebook para módulos reutilizáveis, consumidos tanto pela API quanto pelo worker:

- `ingest.py` — `split_pdf`, `GeminiEmbeddings`, `pipeline()` parametrizados por `path`, `owner`/coleção.
- `retrieval.py` — busca semântica com filtro por `workspace`/`source`.
- `generation.py` — `answer_question` com *thinking* e citações estruturadas (seções 5 e 6).
- `config.py` — carregamento de `.env`/secrets (hoje a API key vem de `load_dotenv` solto).

E **religar `app.py`** a esses módulos, corrigindo `persist_directory`/coleção.

---

## 5. ⭐ Camada de *thinking* (transparência do raciocínio)

O Gemini 2.5 Flash é um **modelo de raciocínio**: pensa antes de responder. Hoje esse raciocínio é jogado fora. O plano é **capturá-lo, persisti-lo e exibi-lo**.

### Captura

```python
from google.genai import types

config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    thinking_config=types.ThinkingConfig(
        include_thoughts=True,   # devolve o resumo do raciocínio
        thinking_budget=-1,      # ou orçamento fixo para controlar custo/latência
    ),
)
# Na resposta, separar as partes:
#   part.thought == True  -> raciocínio (persistir)
#   part.thought != True  -> resposta final
```

### Exibição

Painel recolhível **"🧠 Ver raciocínio"** por resposta, com **streaming SSE** em tempo real, mostrando o raciocínio de cada estágio do RAG:

1. **Reformulação da query** — por que a pergunta foi reescrita.
2. **Recuperação** — quais páginas voltaram, com *scores*, e por que são relevantes.
3. **Geração** — o *thought summary* que levou à resposta e às citações.

Também expõe **tokens de *thinking*** usados e a trilha completa: `query → chunks → thinking → resposta → citações`.

> **Valor ético/acadêmico:** auditabilidade total do raciocínio — diretamente relevante para um projeto de ética em IA.

---

## 6. ⭐ PDF anotado com trechos recuperados (validação)

Permite ao usuário **confrontar a resposta com a fonte**, marcando no próprio PDF o que foi usado. Como a recuperação é **por página**, usam-se **dois níveis** de marcação:

| Nível | O que marca | Fidelidade | Custo |
|-------|-------------|-----------|-------|
| **A — Página** | As páginas efetivamente recuperadas (borda/realce) | 100% fiel ao que o RAG usou | trivial |
| **B — Passagem** | As frases citadas, realçadas dentro da página | depende de *grounding* | +1 chamada estruturada |

### Grounding das citações (nível B)

A geração passa a retornar **JSON estruturado**, com as citações **verbatim**:

```python
config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    thinking_config=types.ThinkingConfig(include_thoughts=True),
    response_mime_type="application/json",
    response_schema=AnswerSchema,  # {answer, citations:[{source, page, quote}]}
)
```

Cada `quote` é um recorte **literal** do texto da página, que depois é localizado e realçado.

### Construção do PDF (PyMuPDF / `fitz`)

```python
import fitz  # dependência nova: pymupdf

HL_PAGE  = (1, 0.85, 0.3)   # âmbar  -> página recuperada
HL_QUOTE = (1, 0.95, 0.5)   # amarelo -> trecho citado

def build_validation_pdf(hits, quotes_by_page, out_path, compact=True):
    """
    hits: [(source_path, page_num, score), ...]
    quotes_by_page: {(source_path, page_num): ["frase literal", ...]}
    compact=True  -> só as páginas recuperadas (pacote de evidências)
    compact=False -> documento inteiro com as páginas marcadas (contexto)
    """
    out = fitz.open()
    for path, page_num, score in hits:
        src = fitz.open(path)
        page = src[page_num - 1]

        marcou_frase = False
        for quote in quotes_by_page.get((path, page_num), []):
            rects = page.search_for(quote) or _fuzzy_search(page, quote)
            for r in rects:
                annot = page.add_highlight_annot(r)
                annot.set_colors(stroke=HL_QUOTE)
                annot.set_info(content=f"Citado (score={score:.3f})")
                annot.update()
                marcou_frase = True

        if not marcou_frase:                      # nunca finge marcação de frase
            page.draw_rect(page.rect, color=HL_PAGE, width=6)

        page.add_text_annot((20, 20),
                            f"Fonte: {path} · pág. {page_num} · score {score:.3f}")
        out.insert_pdf(src, from_page=page_num-1, to_page=page_num-1)
        src.close()
    out.save(out_path)
    return out_path
```

### Robustez

- **`search_for` falha por hifenização/quebra de linha/espaços** → fallback fuzzy contra `page.get_text("words")`; se ainda falhar, **cai para realce de página inteira**.
- **PDF só imagem (sem camada de texto)** → fica no nível A ou exige OCR. Os guias do MS são digitais (`extract_text()` já funciona), então o nível B deve funcionar.
- **Anti-alucinação de graça:** `quote` que **não existe** na página → sinalizada como **citação suspeita** na UI.

### Entrega na web

- `GET /answers/{id}/evidence.pdf` → PDF anotado (gerado sob demanda + cache).
- Botões **"📄 Baixar PDF com trechos marcados"** (pacote de evidências) e **"Ver no documento completo"** (contexto).
- Visualizador inline (PDF.js) abrindo **já na página realçada** (`#page=N`).

---

## 7. Inclusão de novos documentos

- `POST /documents` (multipart) → grava o arquivo, cria registro `pending` no Postgres, **enfileira** job.
- Worker executa o `pipeline()` de `ingest.py` (split → embedding multimodal → upsert com `owner`/coleção privada correta).
- Frontend mostra **progresso da ingestão** (página X/N) e status final.
- MVP: apenas PDF; arquitetura preparada para docx/imagens depois.

---

## 8. Outras melhorias

- **Streaming SSE** da resposta (resposta clínica longa não deve esperar o modelo terminar).
- **Citações clicáveis** que abrem a página exata do PDF (metadado `path#page=N` já existe).
- **Reranking / query rewriting** para melhorar a recuperação (hoje é top-k puro).
- **Feedback do usuário** (👍/👎 + comentário) por resposta → base de avaliação.
- **Observabilidade:** latência, tokens de thinking vs. resposta, custo por query.
- **Guardrails clínicos:** disclaimer + reforço do "responda só com base nas páginas".
- **Segurança/config:** `.env`/secret management; testes automatizados.

---

## 9. Roadmap em fases

| Fase | Entrega |
|------|---------|
| **0 — Fundação** | Refatorar notebook → módulos (`ingest`/`retrieval`/`generation`), corrigir `app.py`, Docker Compose, config/`.env`. |
| **1 — Backend multi-workspace** | Postgres, `workspace_id`/sessão, histórico, isolamento público/privado. |
| **2 — Thinking layer** | Capturar/persistir/exibir thought summaries com streaming SSE. |
| **3 — PDF anotado** | `evidence.py`: citações verbatim estruturadas + marcação PyMuPDF (níveis A e B). |
| **4 — Upload & ingestão async** | Endpoint de upload + fila/worker + progresso. |
| **5 — Frontend** | Chat, painel de raciocínio, citações clicáveis, visualizador do PDF anotado, gestão de docs. |
| **6 — Qualidade** | Reranking, feedback, observabilidade, avaliação. |

> **Primeiro código sugerido (isolável):** `evidence.py` autônomo (recebe `hits` + `quotes` e gera o PDF marcado com os guias já indexados) — roda sem subir toda a web.
>
> Ao iniciar a implementação, criar a branch `feature/interface-web`.

---

## 10. Dependências novas previstas

`pymupdf` (PDF anotado), `psycopg`/SQLAlchemy (Postgres), `redis`/fila, `python-multipart` (upload), stack de frontend (Next.js/React + PDF.js).
