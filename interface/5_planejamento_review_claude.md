# Planejamento Consolidado — Interface Web para RAG com Validação de Evidências

> **Status:** versão consolidada (funde v2-claude + v3-gpt) · **Base:** `data_extraction_th/` · **Última atualização:** 2026-07-02
>
> **O que esta versão consolida:** adota os acertos da v3 — `evidence_type`/`not_applicable` (evidência visual sem citação), disciplina de IDs e deleção no Chroma, captura de *thinking* com degradação graciosa, avaliação humana mínima, Fase 0 sem JSON estruturado, Fase 7 condicional. **Mantém** os *sketches* de código. **Aplica 3 podas de simplificação:** (1) remove o tipo `page_context`; (2) reduz os metadados obrigatórios do vetor de 8 para 4; (3) adia `text_density` como campo persistido — um booleano `has_text_layer` basta no MVP.

---

## 1. Objetivo

Evoluir o protótipo local de RAG multimodal em `data_extraction_th/` para uma **interface web local, multi-workspace e orientada à validação de evidências**.

O centro do projeto **não** é provar a cadeia de pensamento do modelo, e sim tornar **explícita e verificável** a relação:

```text
pergunta → páginas recuperadas → resposta → citações/evidências → PDF marcado
```

### Objetivos do MVP

1. Perguntas sobre **guias oficiais** e **documentos privados** do usuário.
2. Isolar documentos privados por `workspace_id`, **sem autenticação formal** por ora.
3. Respostas em português com **evidências estruturadas**.
4. **PDF de evidências** com páginas recuperadas e, quando possível, trechos citados realçados.
5. **Trilha explicativa** do RAG: pergunta, escopo, páginas, scores, evidências, validações, avisos e resumo de raciocínio quando disponível.
6. **Medir minimamente** recuperação, validação de citações e isolamento entre workspaces.

### Não objetivos do MVP

- Não prometer auditoria total da cadeia de pensamento do modelo.
- Não tratar o cookie `workspace_id` como privacidade forte.
- Não suportar formatos além de PDF.
- Não operar como sistema clínico de produção nem publicar para usuários externos antes de auth, controle de acesso, retenção e revisão de segurança.

---

## 2. Diagnóstico do estado atual

O protótipo demonstra a ideia central, mas está organizado como experimento local:

- Ingestão no notebook `data_extraction_th/extraction.ipynb`.
- PDF quebrado **página a página**.
- Cada página embutida com **embedding multimodal sobre os bytes da página** (`GeminiEmbeddings.embed_pdf_bytes`).
- Vetores em **Chroma local** (`./chroma_db`, coleção `guias_saude`, ~276 vetores).
- Recuperação retorna páginas; geração usa Gemini 2.5 Flash multimodal com as páginas anexadas.

### Problemas prioritários

1. **`app.py` quebrado** — importa `retrieve`/`generate_answer`/`count`/`embeddings` inexistentes em `app_models.py`.
2. **Inconsistência do Chroma** — `app.py` usa `./chroma_langchain_db`/`example_collection`; o notebook usa `./chroma_db`/`guias_saude`.
3. **Lógica presa ao notebook.**
4. **Sem separação público × privado.**
5. **Sem histórico** de respostas, evidências e arquivos.
6. **Texto por página não é consultável de forma confiável** — existe hoje como `Document.page_content` no Chroma, mas falta uma tabela própria (`document_pages`) para validação de citação, auditoria e reconstrução de evidência.

### Granularidade real

A unidade de recuperação é a **página**. O sistema só afirma com segurança que **uma página** foi recuperada — não um parágrafo. Por isso interface e PDF distinguem quatro casos: **página recuperada** · **trecho citado** · **citação validada** · **evidência visual** (página relevante sem trecho textual localizável — tabelas, fluxogramas, infográficos).

---

## 3. Princípios de implementação

- **Evidência antes de explicação.** A garantia forte vem das páginas recuperadas e das citações validadas contra o PDF, não da explicação do modelo.
- **Linguagem cuidadosa sobre raciocínio.** Usar *trilha explicativa*, *resumo de raciocínio quando disponível*, *auto-relato do modelo*. Evitar *auditoria total do raciocínio* / *prova do processo cognitivo interno*.
- **MVP local com fronteiras claras:** público × privado, `workspace_id` em todo registro privado, IDs estáveis para vetores/documentos, config centralizada, contratos de API explícitos, caminho SQLite → Postgres.

---

## 4. Ponto crítico: embedding multimodal × camada de texto

O embedding é multimodal (bytes/imagem da página); a validação de citação depende da **camada de texto** extraída. Descasamento:

- uma tabela/fluxograma/imagem pode ser recuperada corretamente por similaridade **visual**;
- mas a busca por citação literal falha porque o conteúdo não existe como texto extraível;
- logo, `not_found` **nem sempre é alucinação**.

### Mitigações no MVP

1. Calcular `has_text_layer` (booleano, com limiar de densidade) por página na ingestão. *(Poda: `text_density` como campo persistido fica para a fase de calibração — não é necessário para a decisão binária.)*
2. Diferenciar `quote_status = not_found` de `evidence_type = visual_page`.
3. Página visual → rótulo neutro: *"evidência visual ou página sem camada textual suficiente"*.
4. Reservar "citação suspeita" para quando **há** camada textual e a citação não é localizada.
5. OCR / bounding boxes multimodais: só como evolução futura.

---

## 5. Arquitetura alvo (MVP local)

```text
Frontend Next.js/React
    | chat, upload, painel de evidências, PDF.js
    v
Backend FastAPI
    | /health · /ask · /documents · /answers/{id}/evidence.pdf
    v
Serviços de aplicação
    | config.py · ingest.py · retrieval.py · generation.py · evidence.py · schemas.py · db.py
    v
Persistência local
    | SQLite: metadados do MVP
    | Chroma: vetores públicos e privados (filtro por workspace)
    | filesystem: PDFs originais e PDFs de evidência (por workspace + hash)
```

### Persistência

MVP usa **SQLite** (menos infra). Código via SQLAlchemy/SQLModel. Postgres entra depois, quando houver concorrência de escrita, deploy compartilhado ou migrations frequentes. **Nuance honesta:** a migração é *quase* trivial enquanto não se usar recursos específicos de banco, mas tipos/concorrência/migrations/deploy podem exigir pequenos ajustes — não é garantido ser só trocar a URL.

### Ingestão assíncrona

Redis/worker **fora do MVP**. Ingestão **síncrona** com status persistido em `documents`. Worker/fila só se o upload síncrono prejudicar a experiência.

### Docker

Docker Compose só no **empacotamento (Fase 5)**. Antes: `uvicorn` (backend) + dev server (frontend).

---

## 6. Modelo de dados mínimo (SQLite)

- **`workspaces`** — `id`, `created_at`, `last_seen_at`.
- **`documents`** — `id`, `workspace_id` (nulo se público), `owner_type` (`public`|`workspace`), `filename_original`, `file_hash`, `mime_type`, `size_bytes`, `storage_path`, `status` (`pending`|`processing`|`ready`|`failed`|`deleted`), `error_message`, `created_at`, `deleted_at`.
- **`document_pages`** — `id`, `document_id`, `workspace_id` (nulo se público), `page_num`, `page_text`, `has_text_layer`, `source_path`, `chroma_vector_id`, `metadata_json`.
- **`answers`** — `id`, `workspace_id`, `question`, `answer`, `explanation_summary`, `model`, `latency_ms`, `tokens_thinking`, `tokens_output`, `created_at`.
- **`answer_evidence`** — `id`, `answer_id`, `document_id`, `page_num`, `score`, `evidence_type` (`text_quote`|`visual_page`), `quote` (nulo se não textual), `quote_status` (`validated`|`approximate`|`not_found`|`not_provided`|`not_applicable`), `annotation_level` (`page`|`quote`), `reason`.
- **`feedback`** *(opcional; entra na fase de avaliação)* — `id`, `answer_id`, `rating`, `comment`, `created_at`.

> **Poda aplicada:** removido `evidence_type = page_context` (redundante); `text_density` não é persistido no MVP.

---

## 7. IDs e metadados no Chroma (deleção segura)

Para deletar documentos privados de forma confiável, cada vetor tem ID previsível e metadados mínimos.

### ID do vetor

```text
{owner_type}:{workspace_id_or_public}:{document_id}:page:{page_num}
# ex.: public:public:doc_ms_diabetes:page:12
#      workspace:ws_abc123:doc_456:page:3
```

### Metadados obrigatórios (enxutos)

Apenas o necessário para **isolamento e deleção**: `document_id` · `workspace_id` (ou `public`) · `owner_type` · `page_num`.

> **Poda aplicada:** `source_path`, `file_hash`, `has_text_layer` vivem em `document_pages` (SQLite) e são obtidos por join — não se duplicam no Chroma.

### Deleção de documento privado

1. validar que o documento pertence ao `workspace_id` atual;
2. remover vetores do Chroma por `document_id` + `workspace_id`;
3. marcar `status = deleted` no SQLite;
4. remover/arquivar o arquivo físico;
5. invalidar PDFs de evidência em cache que dependam do documento.

---

## 8. Refatoração de base + captura de *thinking*

Extrair o notebook para módulos pequenos e testáveis: `config.py`, `ingest.py`, `retrieval.py`, `generation.py`, `evidence.py`, `schemas.py`, `db.py`. Religar `app.py` (corrigindo `persist_directory`/coleção).

### Contrato de ingestão (`ingest.py`)

Por página: embedding multimodal · texto extraído · `has_text_layer` · persistir metadados em SQLite · inserir vetor no Chroma com ID estável · associar a `document_id`, `page_num`, `workspace_id`.

### Captura do *thinking* — degradação graciosa

Tratar o *thought summary* como **opcional** (nunca bloquear a resposta):

```python
from google.genai import types

# Config de geração; o thought summary é best-effort.
config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    response_mime_type="application/json",
    response_schema=AnswerSchema,     # ver seção 9
    thinking_config=types.ThinkingConfig(include_thoughts=True),
)

# Ao processar a resposta:
#   - se vierem partes com part.thought == True  -> answers.explanation_summary
#   - se não vier, ou for incompatível com o schema estruturado
#     -> degradar para trilha explicativa baseada nos metadados do RAG
#   - a resposta final NUNCA depende do thought summary existir
```

> **Nota ética:** *thought summaries* são auto-relato do modelo e podem ser racionalizações *post-hoc*. Exibir como explicação auxiliar, não como prova de fidelidade interna. A garantia forte é a **evidência marcada no PDF**.

---

## 9. Geração estruturada (aceita evidência visual)

```json
{
  "answer": "Texto final em português.",
  "evidences": [
    { "document_id": "doc_123", "page": 12, "evidence_type": "text_quote",
      "quote": "Trecho literal citado.", "reason": "Por que sustenta a resposta." },
    { "document_id": "doc_456", "page": 3, "evidence_type": "visual_page",
      "quote": null, "reason": "A página contém um fluxograma relevante." }
  ],
  "warnings": ["A evidência recuperada é limitada."]
}
```

**Regras:** responder em português; usar só documentos recuperados; citar páginas; permitir evidência visual sem `quote`; **não inventar citações literais**; sinalizar evidência insuficiente; separar resposta final de metadados.

---

## 10. Recuperação

Escopos: `official` (só oficiais) · `private` (só do workspace atual) · `all`. O filtro por `workspace_id` em documentos privados é **obrigatório, nunca opcional**.

Saída de `retrieval.py` por hit: `document_id`, `source_path`, `page_num`, `score`, `owner_type`, `workspace_id`, `has_text_layer`, e `page_text` quando necessário para validação posterior.

---

## 11. PDF de evidências (o diferencial)

### Níveis e status

- **Nível A** — páginas recuperadas, marcadas por borda/anotação (100% fiel ao retriever).
- **Nível B** — trechos textuais localizados e realçados.
- **Evidência visual** — página recuperada sem trecho textual aplicável, marcada de forma neutra.

`quote_status`: `validated` (literal) · `approximate` (fuzzy) · `not_found` (não localizado apesar de haver texto → **suspeita** só quando `has_text_layer=true`) · `not_provided` (modelo não deu trecho) · `not_applicable` (evidência visual).

### Construção (PyMuPDF / `fitz`)

```python
import fitz  # dependência: pymupdf

HL_PAGE  = (1, 0.85, 0.3)   # âmbar  -> página recuperada
HL_QUOTE = (1, 0.95, 0.5)   # amarelo -> trecho citado

def build_validation_pdf(hits, quotes_by_page, out_path, compact=True):
    """
    hits: [(source_path, page_num, score), ...]
    quotes_by_page: {(source_path, page_num): ["frase literal", ...]}
    compact=True  -> só páginas recuperadas (pacote de evidências)
    compact=False -> documento inteiro com páginas marcadas (contexto)
    """
    out = fitz.open()
    for path, page_num, score in hits:
        src = fitz.open(path)
        page = src[page_num - 1]

        marcou_frase = False
        for quote in quotes_by_page.get((path, page_num), []):
            rects = page.search_for(quote) or _fuzzy_search(page, quote)
            for r in rects:
                a = page.add_highlight_annot(r)
                a.set_colors(stroke=HL_QUOTE)
                a.set_info(content=f"Citado (score={score:.3f})")
                a.update()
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

**Robustez:** `search_for` falha por hifenização/quebra/espaços → fallback fuzzy contra `page.get_text("words")`; se falhar, cai para Nível A. Página sem camada de texto → Nível A neutro (`not_applicable`), **não** suspeita.

**Regras de UI:** `validated`/`approximate` = evidência confirmada · `not_found` = suspeita só se `has_text_layer=true` · `not_applicable` = evidência de página, não erro.

**Entrega web:** `GET /answers/{id}/evidence.pdf` (cache por `answer_id`); botão de download; PDF.js inline abrindo na página realçada (`#page=N`); citações clicáveis.

---

## 12. Segurança mínima sem login

Cookie `workspace_id` **assinado**, `HttpOnly`, `SameSite=Lax`; **filtro obrigatório** por `workspace_id` em todo acesso privado; endpoint para limpar dados do workspace; aviso na UI de ausência de auth formal; testes automatizados de isolamento.

---

## 13. Upload de documentos

**Fluxo:** enviar PDF → validar tipo/tamanho/integridade → salvar por `file_hash` → registro `pending` → ingestão síncrona → `ready`/`failed` → disponível só no workspace atual.

**Validações mínimas:** só PDF (extensão + MIME real); limite de tamanho; rejeitar PDF vazio/corrompido; sanitizar nome; evitar path traversal; hash anti-duplicata; registrar erro; permitir exclusão; nunca misturar privado com acervo público.

---

## 14. Interface

**Áreas:** chat · seletor de escopo (oficiais/meus/ambos) · upload · lista de documentos privados · painel de evidências · visualizador PDF · painel explicativo recolhível.

**Por resposta:** resposta final · páginas usadas · evidências textuais e visuais · status de validação · citações clicáveis · botão do PDF · avisos de baixa evidência · resumo explicativo quando disponível.

---

## 15. Guardrails clínicos e éticos

Responder só com base nos documentos; informar quando fora do escopo; sinalizar evidência insuficiente; evitar recomendação não sustentada por fonte; mostrar fontes de forma acessível; não substituir avaliação profissional.

> Esta resposta foi gerada com base nos documentos disponíveis no sistema. Ela não substitui avaliação de um profissional de saúde. Verifique as páginas citadas antes de tomar decisões clínicas.

---

## 16. Metodologia de avaliação

### Automática

- **Conjunto:** 30–50 perguntas com página(s)-ouro anotadas.
- **Retrieval hit rate @k**, **precisão de citação** (fração `validated`/`approximate`), **taxa de `not_found`** desagregada por `has_text_layer`, **cobertura fora de escopo**, **isolamento** (teste automatizado), **operacional** (latência p50/p95, custo, tokens).

### Humana mínima

Numa amostra de respostas, anotar: correta · completa · sem extrapolação clínica · fonte adequada · aviso de incerteza adequado. **Por quê:** citações validadas não garantem, sozinhas, que a resposta clínica esteja correta ou completa.

---

## 17. Roadmap

| Fase | Entrega |
|------|---------|
| **0 — Fundação** | Notebook → módulos; padronizar Chroma; corrigir `app.py`; config; `/health`; `/ask` simples (resposta + páginas, **sem** exigir JSON). |
| **1 — Evidência local (Nível A)** | `evidence.py`; PDF com páginas recuperadas; marcação por página; validar com perguntas manuais. |
| **2 — Resposta estruturada + validação** | Schema com evidência textual e visual; pedir JSON; validar citações; classificar `quote_status`; realçar trechos (Nível B). |
| **3 — Persistência + workspace** | SQLite; modelos mínimos; cookie assinado; persistir docs/páginas/respostas/evidências; `/answers/{id}/evidence.pdf`. |
| **4 — Upload privado** | `POST /documents`; validações; ingestão síncrona; status; **exclusão segura** (doc + vetores + cache). |
| **5 — Interface web** | Chat; escopo; upload; painel de evidências; PDF.js; trilha explicativa; empacotar em Docker Compose. |
| **6 — Avaliação enxuta** | Perguntas com páginas-ouro; métricas automáticas; avaliação humana mínima; teste de isolamento. |
| **7 — Evoluções condicionais** | Postgres, Redis/worker, OCR, reranking, query rewriting, auth — **só** se métricas/uso mostrarem necessidade. |

---

## 18. Detalhamento das fases em tarefas checáveis

### Fase 0 — Fundação
- [ ] `config.py` carrega `GEMINI_API_KEY`, caminhos e nomes de coleção.
- [ ] `ingest.py` recebe as funções movidas do notebook.
- [ ] Ingestão salva `page_text`, `page_num`, `source`, `file_hash`, `has_text_layer`.
- [ ] Chroma com diretório e coleção **únicos**; vetores com **IDs estáveis**.
- [ ] `retrieval.py` retorna páginas, scores, paths e metadados.
- [ ] `app.py` expõe `/health`; `/ask` simples retorna resposta + páginas recuperadas.
- **Pronto quando:** os 2 guias são ingeridos e `/ask` responde com páginas via API.

### Fase 1 — Evidência local (Nível A)
- [ ] `evidence.py::build_validation_pdf` gera PDF só com páginas recuperadas.
- [ ] Cada página com borda/anotação (fonte, página, score).
- [ ] Rotina local gera o PDF a partir de uma pergunta.
- [ ] Conferência visual com ≥3 perguntas.
- **Pronto quando:** o PDF mostra exatamente as páginas recuperadas.

### Fase 2 — Resposta estruturada + validação
- [ ] `AnswerSchema` aceita `evidence_type` e `quote` nulo.
- [ ] `generation.py` pede JSON; thought summary capturado **só se disponível** (degradação graciosa).
- [ ] `quote` textual passa por `search_for` + fallback fuzzy.
- [ ] Página sem texto suficiente → `not_applicable`.
- [ ] `evidence.py` realça trechos `validated`/`approximate`.
- **Pronto quando:** a resposta traz evidências com status e o PDF realça trechos quando possível.

### Fase 3 — Persistência + workspace
- [ ] SQLite com SQLAlchemy/SQLModel; modelos `documents`, `document_pages`, `answers`, `answer_evidence`.
- [ ] Cookie `workspace_id` assinado, `HttpOnly`, `SameSite=Lax`.
- [ ] `/ask` persiste resposta + evidências; busca privada sempre filtra `workspace_id`.
- [ ] `/answers/{id}/evidence.pdf` gera/serve PDF em cache.
- **Pronto quando:** uma pergunta gera `answer_id`, persiste evidências e permite baixar o PDF.

### Fase 4 — Upload privado
- [ ] `POST /documents` (multipart); valida extensão/MIME/tamanho/integridade.
- [ ] Salva por hash em diretório do workspace; cria `pending`.
- [ ] Ingestão síncrona → `ready`/`failed`.
- [ ] Exclusão remove/invalida vetores + arquivo + cache.
- [ ] Teste: documento privado não aparece em outro workspace.
- **Pronto quando:** subir PDF privado, perguntar sobre ele e confirmar ausência de vazamento.

### Fase 5 — Interface web
- [ ] Chat envia pergunta e mostra resposta.
- [ ] Seletor de escopo; upload + lista de documentos privados.
- [ ] Painel de evidências (páginas, scores, status, avisos); PDF.js abre o PDF.
- [ ] Painel explicativo recolhível (trilha do RAG).
- [ ] Empacotar em Docker Compose.
- **Pronto quando:** perguntar, validar evidência e subir documento funciona no navegador local.

### Fase 6 — Avaliação enxuta
- [ ] 30–50 perguntas com páginas-ouro.
- [ ] Script: hit rate @k; % citações `validated`/`approximate`; `not_found` por `has_text_layer`.
- [ ] Avaliação humana simples em amostra.
- [ ] Teste de isolamento entre workspaces.
- **Pronto quando:** métricas geradas em relatório simples.

---

## 19. Primeiro incremento recomendado (verificável)

1. Extrair ingestão mínima para `ingest.py`, salvando `page_text` + `has_text_layer` por página.
2. `retrieval.py` retornando páginas, scores e paths.
3. `evidence.py` gerando PDF só com as páginas recuperadas (Nível A).
4. Rodar com os guias já indexados e inspecionar o PDF.

Valida o diferencial central **antes** de frontend, banco ou upload.

---

## 20. Dependências

**MVP:** `fastapi`, `uvicorn`, `pydantic`, `sqlalchemy`/`sqlmodel`, `chromadb`, `python-dotenv`, `python-multipart`, `pymupdf`, `next`, `react`, `pdfjs-dist`.

**Condicionais:** `psycopg` (Postgres), `redis` (worker/fila), OCR (páginas sem texto), lib de migrations (schema evoluindo com frequência).

---

## 21. Critérios de sucesso do MVP

`/ask` responde em português com páginas recuperadas · resposta traz evidência textual ou visual · usuário baixa o PDF de evidências · páginas recuperadas aparecem marcadas · trechos localizados realçados · `not_found` sinalizado corretamente sem punir páginas sem texto · documento privado não vaza entre workspaces · upload de PDF privado funciona · exclusão remove doc + vetores + cache · sistema informa evidência insuficiente · métricas mínimas executáveis.

---

## 22. Riscos e mitigações

| Risco | Mitigação |
|------|-----------|
| Confiança excessiva no thought summary | Rotular como auto-relato auxiliar; evidência no PDF é a garantia principal. |
| Citação inventada | Validar `quote` contra o texto da página; sinalizar `not_found`. |
| Evidência visual marcada como suspeita | `has_text_layer` + `evidence_type=visual_page` + `not_applicable`. |
| Vazamento entre workspaces | Cookie assinado, filtros obrigatórios, `workspace_id` no ID do vetor, testes. |
| Deleção incompleta | IDs previsíveis no Chroma, metadados mínimos, invalidação de cache. |
| Upload inseguro | Validar MIME/tamanho/integridade/nome/path; salvar por hash. |
| SQLite virar gargalo | Migrar p/ Postgres quando houver concorrência/deploy compartilhado. |
| Complexidade prematura | Redis, worker, OCR, reranking, auth fora do MVP até haver necessidade medida. |

---

## 23. Síntese

RAG de **validação de evidências**, não apenas chatbot com fontes. O usuário vê quais páginas foram recuperadas, quais evidências sustentaram a resposta, quais citações foram confirmadas e o que exige cautela.

Consolidação: enquadramento evidência-primeiro + linguagem calibrada sobre raciocínio (v2) · `evidence_type`/`not_applicable`, deleção segura no Chroma, *thinking* com degradação graciosa, avaliação humana (v3) · e as 3 podas de simplificação (`page_context` removido, metadados do Chroma 8→4, `text_density` adiado). Realista para um MVP local, com fronteiras suficientes para isolamento e deleção seguros.
