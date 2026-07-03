# Planejamento v2 — Interface Web para RAG Auditável de Guias de Saúde

> **Status:** v2 consolidada (funde o planejamento original + revisão crítica) · **Base:** `data_extraction_th/` · **Última atualização:** 2026-07-02
>
> **O que mudou da v1:** enquadramento **evidência-primeiro**; linguagem calibrada sobre *thinking* (sem prometer fidelidade interna); roadmap resequenciado (PDF de evidências cedo); Redis/worker adiados; `quote_status` em 4 estados; segurança mínima do modo sem-login; **nova** seção sobre o descasamento *embedding multimodal × camada de texto*; **nova** seção de metodologia de avaliação. Mantém os *sketches* de código técnico da v1.

---

## 1. Objetivo

Evoluir o protótipo local de RAG multimodal em `data_extraction_th/` para uma **interface web local, multi-workspace e orientada à validação de evidências**.

O centro do projeto **não** é provar a cadeia de pensamento do modelo, e sim tornar **explícita e verificável** a relação:

```text
pergunta → páginas recuperadas → resposta → citações → evidências marcadas no PDF
```

### Objetivos do MVP

1. Perguntas sobre **guias oficiais** e **documentos privados** enviados pelo usuário.
2. Isolamento de documentos privados por `workspace_id`, **sem autenticação formal** por ora.
3. Respostas com **citações estruturadas** (JSON).
4. **PDF de evidências** com páginas recuperadas e, quando possível, trechos citados realçados.
5. **Trilha explicativa** do RAG: query, páginas recuperadas, scores, citações, status de validação, avisos e — quando a API fornecer — resumo de raciocínio.

### Não objetivos do MVP

- Não prometer auditoria total da cadeia de pensamento interna do modelo.
- Não tratar `workspace_id` por cookie como privacidade forte.
- Não suportar formatos além de PDF.
- Não ir a produção pública antes de autenticação, controle de acesso e política de retenção.

---

## 2. Diagnóstico do estado atual

O protótipo já demonstra a ideia central, mas está organizado como experimento local:

- Ingestão no notebook `data_extraction_th/extraction.ipynb`.
- PDF quebrado **página a página**.
- Cada página embutida com **embedding multimodal sobre os bytes do PDF** (`GeminiEmbeddings.embed_pdf_bytes`).
- Vetores persistidos em **Chroma local** (coleção `guias_saude`, cosine, `./chroma_db`, ~276 vetores).
- Recuperação retorna páginas relevantes; geração usa Gemini 2.5 Flash multimodal com as páginas anexadas.

### Problemas prioritários

1. **`app.py` quebrado** — importa `retrieve`/`generate_answer`/`count`/`embeddings` inexistentes em `app_models.py`.
2. **Inconsistência do Chroma** — `app.py` usa `./chroma_langchain_db` / coleção `example_collection`; o notebook usa `./chroma_db` / `guias_saude`.
3. **Lógica presa ao notebook** — `pipeline()` e query sem módulo reutilizável.
4. **Sem separação público × privado.**
5. **Sem histórico** de perguntas, respostas, documentos, citações ou evidências.
6. **Texto por página não é persistido de forma consultável.** *(Nuance: o texto extraído já existe hoje como `Document.page_content` no Chroma — o que falta é uma tabela relacional própria, `document_pages`, para validar citações e realçar trechos com segurança.)*

### Decisão sobre granularidade

A unidade real de recuperação é a **página**. O sistema só pode afirmar com segurança que **uma página** foi recuperada — não que um parágrafo específico o foi. Por isso o PDF anotado distingue três estados (seção 8).

---

## 3. Princípios de implementação

- **Evidência antes de explicação.** Priorizar fontes verificáveis: destacar o que foi recuperado, o que foi citado e o que foi validado no documento.
- **Linguagem cuidadosa sobre raciocínio.** Falar em *trilha explicativa*, *resumo de raciocínio quando disponível*, *metadados do processo de RAG* e *evidências validadas* — nunca "auditoria total do raciocínio".
- **MVP local com boas fronteiras.** Mesmo local, nascer com público × privado, `workspace_id` em todo registro privado, config centralizada, metadados persistidos e contratos de API explícitos.

---

## 4. ⚠️ O descasamento embedding-multimodal × camada de texto (ponto crítico, novo)

Este é o furo que os planejamentos anteriores não nomeavam e que **precisa ser tratado desde a Fase 1**.

- O **embedding** é calculado sobre os **bytes/imagem da página** (multimodal).
- Mas a **validação de citação** (`quote_status`, seção 8) depende da **camada de texto** extraída.

**Consequência:** uma página pode ser **fortemente recuperada por semelhança visual** (tabela, fluxograma, figura, infográfico — comuns nesses guias) e ainda assim dar `not_found` em *todas* as citações — não porque o modelo alucinou, mas porque o conteúdo relevante é **visual e sem texto extraível**.

**Se ignorado**, a UI marcaria boas recuperações como "suspeitas", minando justamente a confiança que o projeto quer construir.

**Mitigações:**

1. Distinguir **"citação não localizada"** de **"página sem/com pouca camada de texto"**. Detectar via cobertura de `page.get_text()` (ex.: densidade de caracteres por área).
2. Nessas páginas, usar **Nível A (página inteira)** com destaque **neutro** e rótulo *"evidência visual — sem camada de texto para realce fino"*, em vez de bandeira de suspeita.
3. Roadmap futuro: **OCR** (Tesseract/serviço) ou *bounding boxes* multimodais para recuperar coordenadas de trechos em páginas-imagem.

---

## 5. Arquitetura alvo (MVP local)

```text
Frontend Next.js/React
    | chat, upload, visualizador PDF (PDF.js), painel de evidências, painel explicativo
    v
Backend FastAPI (async, streaming SSE)
    | /ask, /documents, /answers/{id}/evidence.pdf, workspace_id (cookie assinado)
    v
Serviços de aplicação
    | config.py · ingest.py · retrieval.py · generation.py · evidence.py · schemas.py
    v
Persistência local (Docker Compose)
    | Postgres: workspaces, documents, document_pages, messages, answers, answer_evidence, feedback
    | Chroma: vetores públicos e privados (filtro por workspace)
    | filesystem: PDFs originais e PDFs de evidência, organizados por workspace + hash
```

**Componentes:** FastAPI · Next.js/React · Chroma (vetores) · Postgres (metadados) · PyMuPDF (PDF anotado) · Docker Compose (local).

**Ingestão assíncrona (Redis + worker): ADIADA.** Para o primeiro MVP, ingestão **síncrona** (ou fila simples em processo) com **campo de status** no documento é suficiente. Redis/worker entram só quando o upload bloqueante virar problema real. Isso reduz complexidade e valida o fluxo principal mais cedo.

**Isolamento sem login:** cada visitante recebe um `workspace_id` (cookie **assinado**, `HttpOnly`). Uploads vão para coleção privada filtrada por esse id; guias oficiais ficam numa coleção pública. Todo registro carrega `owner`/`workspace` desde já → auth futura (Google OAuth ou e-mail/senha) só preenche `owner` **sem migração**.

---

## 6. Modelo de dados mínimo (Postgres)

Metadados suficientes para **rastrear cada resposta até as evidências**.

- **`workspaces`** — `id`, `created_at`, `last_seen_at`.
- **`documents`** — `id`, `workspace_id` (nulo se público), `owner_type` (`public`|`workspace`), `filename_original`, `file_hash`, `storage_path`, `status` (`pending`|`processing`|`ready`|`failed`), `error_message`, `created_at`.
- **`document_pages`** — `id`, `document_id`, `page_num`, `page_text`, `has_text_layer` (bool + densidade), `page_pdf_path`/ref ao original, `metadata_json`. *(Habilita validação de citação e o tratamento do descasamento da seção 4.)*
- **`messages`** — `id`, `workspace_id`, `role` (`user`|`assistant`), `content`, `created_at`.
- **`answers`** — `id`, `workspace_id`, `question`, `answer`, `explanation_summary`, `model`, `latency_ms`, `tokens_thinking`, `tokens_output`, `created_at`.
- **`answer_evidence`** — `id`, `answer_id`, `document_id`, `page_num`, `score`, `quote`, `quote_status` (`validated`|`approximate`|`not_found`|`not_provided`), `annotation_level` (`page`|`quote`).
- **`feedback`** — `id`, `answer_id`, `rating` (👍/👎), `comment`, `created_at`.

---

## 7. Refatoração de base + captura de *thinking*

Extrair a lógica do notebook para módulos pequenos e testáveis: `config.py`, `ingest.py`, `retrieval.py`, `generation.py`, `evidence.py`, `schemas.py`, e **religar `app.py`** (corrigindo `persist_directory`/coleção).

### Contrato de ingestão (`ingest.py`)

Para **cada página**, salvar: embedding multimodal · **texto extraído** · `has_text_layer`/densidade · `page_num` · documento de origem · `workspace_id` ou marcador público · `file_hash` · metadados de reconstrução de evidência.

### Captura do *thinking* (linguagem calibrada)

O Gemini 2.5 Flash é um modelo de raciocínio. Capturamos o **resumo de raciocínio** — rotulado honestamente como *auto-relato do modelo, não prova de processo interno* (ver seção 9).

```python
from google.genai import types

config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    thinking_config=types.ThinkingConfig(
        include_thoughts=True,   # devolve o resumo do raciocínio
        thinking_budget=-1,      # ou orçamento fixo p/ controlar custo/latência
    ),
    response_mime_type="application/json",
    response_schema=AnswerSchema,   # ver seção 8
)
# Separar as partes da resposta:
#   part.thought == True  -> resumo de raciocínio (persistir em answers.explanation_summary)
#   part.thought != True  -> resposta final estruturada
```

---

## 8. Geração estruturada + PDF de evidências

### Resposta estruturada

```json
{
  "answer": "Texto final em português.",
  "citations": [
    { "document_id": "doc_123", "page": 12,
      "quote": "Trecho literal citado.",
      "reason": "Por que esta página sustenta a resposta." }
  ],
  "warnings": ["A evidência recuperada é limitada."]
}
```

**Regras de geração:** responder em português; citar páginas usadas; não sair do escopo dos documentos; sinalizar evidência insuficiente; **não inventar citações**; separar resposta final de metadados explicativos.

### PDF de evidências — três estados

| Estado | Significado | Fidelidade |
|--------|-------------|-----------|
| **Página recuperada (Nível A)** | Páginas que o retriever retornou, marcadas com borda/anotação | 100% fiel ao que o RAG usou |
| **Trecho citado (Nível B)** | Frase citada, localizada e realçada dentro da página | depende de texto extraível |
| **Citação validada** | Trecho encontrado literal (`validated`) ou por busca aproximada (`approximate`) | verificado |

`quote_status`: `validated` (literal) · `approximate` (fuzzy) · `not_found` (não localizada → **suspeita** na UI, salvo se a página não tiver camada de texto, cf. seção 4) · `not_provided` (modelo não deu trecho).

### Construção (PyMuPDF / `fitz`)

```python
import fitz  # dependência nova: pymupdf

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

**Robustez:** `search_for` falha por hifenização/quebra/espaços → fallback fuzzy contra `page.get_text("words")`; se falhar, cai para Nível A. Página sem camada de texto → Nível A com rótulo neutro (seção 4), **não** suspeita.

**Entrega web:** `GET /answers/{id}/evidence.pdf` (sob demanda + cache); botões *"Baixar pacote de evidências"* e *"Ver no documento completo"*; visualizador PDF.js abrindo na página realçada (`#page=N`); citações clicáveis.

---

## 9. Trilha explicativa (em vez de "thinking total")

Exibir a trilha do processo de RAG — **não** uma prova de cognição interna.

**O que exibir:** pergunta original; eventual reformulação; documentos/páginas recuperados; scores; citações retornadas; **status de validação** de cada citação; alertas de evidência fraca; custo/latência/tokens quando disponíveis; **resumo de raciocínio do modelo, se fornecido pela API**.

**O que NÃO prometer:** cadeia completa de pensamento; prova de fidelidade interna; auditoria do processo cognitivo; explicação causal garantida.

> **Nota ética (relevante ao curso):** *thought summaries* são auto-relato do modelo e podem ser racionalizações *post-hoc* — não necessariamente fiéis ao cálculo real. Tratar como **explicação auxiliar**, exibida com esse rótulo. A garantia forte do sistema é a **evidência marcada no PDF**, que é verificável independentemente do modelo.

---

## 10. Segurança mínima no MVP sem login

- Cookie `workspace_id` **assinado** e `HttpOnly`.
- **Filtro obrigatório** por `workspace_id` em toda query a documentos privados (nunca opcional).
- Escopo de busca escolhível: só guias oficiais · só meus documentos · ambos.
- Endpoint para **limpar dados do workspace**.
- Aviso na UI: o ambiente local **não** possui autenticação formal.

---

## 11. Upload de documentos

**Fluxo:** enviar PDF → validar tipo/tamanho/integridade → salvar por `file_hash` → registro `documents` `pending` → ingestão (páginas, texto, `has_text_layer`, embeddings) → `ready`/`failed` → passa a aparecer no escopo privado.

**Validações mínimas:** só PDF; limite de tamanho; sanitizar nome; hash anti-duplicata; registrar erro de ingestão; permitir excluir documento privado; nunca misturar privado com acervo público.

---

## 12. Interface

**Áreas:** chat · seletor de escopo (oficiais/meus/ambos) · lista de documentos privados · painel de evidências por resposta · visualizador PDF · painel explicativo recolhível.

**Por resposta, mostrar:** resposta final · páginas usadas · citações clicáveis · **status de validação** · botão do PDF de evidências · avisos de baixa evidência · feedback 👍/👎.

---

## 13. Guardrails clínicos e éticos

Responder **apenas** com base nos documentos recuperados; informar quando a pergunta estiver fora do escopo; sinalizar evidência insuficiente; evitar recomendação clínica não sustentada por fonte; mostrar fontes de forma acessível.

**Mensagem de limite (exemplo):**

> Esta resposta foi gerada com base nos documentos disponíveis no sistema. Ela não substitui avaliação de um profissional de saúde. Verifique as páginas citadas antes de tomar decisões clínicas.

---

## 14. Metodologia de avaliação (novo)

Sem métricas, "confiabilidade" fica retórica. Definir um mínimo mensurável:

- **Conjunto de avaliação:** ~30–50 perguntas sobre os guias, com página(s)-ouro anotada(s) por um humano.
- **Groundedness / precisão de citação:** fração de citações com `quote_status ∈ {validated, approximate}` sobre o total (proxy automático de alucinação de citação).
- **Retrieval hit rate @k:** a página-ouro está entre as `k` recuperadas?
- **Taxa de `not_found`** desagregada por `has_text_layer` (isola o descasamento da seção 4 de alucinação real).
- **Cobertura de resposta:** fração de perguntas fora do escopo em que o sistema corretamente diz "não há evidência suficiente".
- **Operacional:** latência p50/p95, tokens de thinking vs. saída, custo por query.
- **Isolamento:** teste automatizado de que documento de um workspace **nunca** aparece em outro.

---

## 15. Roadmap (resequenciado — evidência primeiro)

| Fase | Entrega |
|------|---------|
| **0 — Fundação do RAG** | Extrair notebook → módulos; padronizar Chroma/dir/coleção; corrigir `app.py`; config central; **ingestão de texto + `has_text_layer` por página**. |
| **1 — Evidência local** | `evidence.py`; PDF só com páginas recuperadas (Nível A); marcação por página; validar com guias já indexados. |
| **2 — Resposta estruturada** | Modelo retorna JSON; persistir resposta/citações/páginas; classificar `quote_status`; tratar descasamento multimodal×texto (seção 4). |
| **3 — API local** | `/ask`, `/documents`, `/answers/{id}/evidence.pdf`; Postgres; `workspace_id` + cookie assinado. |
| **4 — Interface web** | Chat; upload; painel de evidências; PDF.js; citações clicáveis; painel explicativo. |
| **5 — Ingestão assíncrona** | Worker/fila **se** o upload síncrono for lento; progresso; retentativa. |
| **6 — Qualidade e avaliação** | Feedback; métricas da seção 14; conjunto de avaliação; teste de isolamento; reranking/query rewriting. |

---

## 16. Primeiro incremento recomendado (verificável)

1. Extrair ingestão mínima para `ingest.py`, salvando **texto + `has_text_layer` por página**.
2. `retrieval.py` retornando páginas, scores e caminhos.
3. `evidence.py` gerando PDF apenas com as páginas recuperadas (Nível A).
4. Rodar com os guias já indexados e inspecionar o PDF resultante.

Valida o diferencial central **antes** de frontend, Postgres, Redis ou autenticação.

---

## 17. Dependências previstas

`pymupdf` (PDF de evidências) · `fastapi` + `uvicorn` · `pydantic` · `sqlalchemy`/`sqlmodel` + `psycopg` (Postgres) · `python-multipart` (upload) · `chromadb` · `python-dotenv` · `redis` (**só** quando a fila entrar) · `next`, `react`, `pdfjs-dist` (frontend).

---

## 18. Riscos e mitigações

| Risco | Mitigação |
|------|-----------|
| Confiança excessiva no resumo de raciocínio | Tratar como explicação auxiliar rotulada, não auditoria (seção 9). |
| Citação inventada pelo modelo | Validar `quote` contra o texto da página; sinalizar `not_found`. |
| Página forte na recuperação mas sem texto → falsa "suspeita" | Detectar `has_text_layer`; Nível A neutro; OCR futuro (seção 4). |
| Isolamento fraco sem autenticação | Cookie assinado + filtro obrigatório por `workspace_id` + aviso na UI. |
| Complexidade prematura | Validar ciclo pergunta→recuperação→resposta→PDF antes de worker/Redis/frontend. |

---

## 19. Critérios de sucesso do MVP

- Pergunta retorna resposta em português com páginas citadas.
- Usuário abre um PDF de evidências com as páginas recuperadas marcadas.
- Citações localizadas aparecem realçadas; citações `not_found` são sinalizadas (respeitando o caso "sem camada de texto").
- Documento privado **não** aparece em outro workspace.
- Sistema informa quando não há evidência suficiente.
- Métricas mínimas da seção 14 coletáveis.
- Fluxo roda localmente via Docker Compose ou comandos documentados.

---

## 20. Síntese

A v2 mantém a ambição e a profundidade técnica da v1 (sketches de `evidence.py` e captura de *thinking*), adota o enquadramento **evidência-primeiro** e a linguagem calibrada sobre raciocínio da revisão crítica, e acrescenta os dois pontos que faltavam em ambas as versões: o **descasamento embedding-multimodal × camada de texto** e uma **metodologia de avaliação** mensurável.

A proposta forte é um RAG que não só responde, mas deixa o usuário **inspecionar de onde a resposta veio**, quais páginas foram usadas, quais citações foram confirmadas e o que tratar com cautela — com a garantia central ancorada na **evidência verificável no PDF**, não na introspecção do modelo.

---

## 21. Detalhamento das fases em tarefas checáveis

Cada tarefa é **elementar** (uma unidade verificável) e cada fase tem um **"Pronto quando"** que a fecha. Só o necessário — nada de infra ou etapa que ainda não paga o próprio custo.

### Simplificações aplicadas ao MVP

- **SQLite** no lugar de Postgres. Arquivo local, zero serviço extra; troca por Postgres depois é só mudar a URL do SQLAlchemy, sem mudar código.
- **Docker Compose só no empacotamento** (Fase 5). Antes disso, `uvicorn` (backend) + dev server (frontend) bastam.
- **Ingestão síncrona** (já decidido). Redis/worker: fora do MVP.
- Tabelas `messages`/`feedback` e reranking/query rewriting **só entram se e quando forem necessários** — não são pré-requisito do fluxo principal.

### Fase 0 — Fundação do RAG

- [ ] `config.py` carrega `GEMINI_API_KEY` e caminhos de `.env` (checável: `from config import settings` sem erro).
- [ ] `ingest.py` com `split_pdf`, `GeminiEmbeddings` e `pipeline()` movidos do notebook.
- [ ] Ingestão grava, por página: embedding · `page_text` · `page_num` · `source` · `file_hash` · `has_text_layer`.
- [ ] `persist_directory` e nome de coleção **únicos**, usados por todo o código (fim da divergência `app.py` × notebook).
- [ ] `retrieval.py`: recebe pergunta + escopo → retorna lista de `(source, page, score, path)`.
- [ ] `app.py` corrigido: `/health` e `/ask` respondem usando os módulos novos.
- **Pronto quando:** rodar a ingestão dos 2 guias e `/ask` devolver resposta com citações via API.

### Fase 1 — Evidência local (Nível A)

- [ ] `evidence.py::build_validation_pdf` gera PDF só com as páginas recuperadas, com borda/anotação.
- [ ] Rotina de teste: dada uma pergunta, gera o PDF em disco.
- [ ] Conferir visualmente com 3 perguntas que as páginas certas foram marcadas.
- **Pronto quando:** abrir o PDF e ver exatamente as páginas recuperadas destacadas.

### Fase 2 — Resposta estruturada + validação de citação

- [ ] `AnswerSchema` definido (`answer`, `citations[]`, `warnings[]`).
- [ ] `generation.py` pede resposta em **JSON** e captura o resumo de raciocínio (`part.thought`).
- [ ] Cada `quote` é localizada na página (`search_for` → fallback fuzzy) e recebe `quote_status`.
- [ ] Página sem camada de texto e sem match → rotulada "sem camada de texto", **não** suspeita.
- [ ] `evidence.py` estendido para **Nível B** (realce do trecho citado).
- **Pronto quando:** a resposta traz citações com status e o PDF realça os trechos `validated`/`approximate`.

### Fase 3 — Persistência + API + workspace

- [ ] Modelos SQLite (SQLAlchemy): `documents`, `document_pages`, `answers`, `answer_evidence`.
- [ ] Cookie `workspace_id` **assinado** e `HttpOnly`.
- [ ] `/ask` grava `answers` + `answer_evidence` e filtra a recuperação por escopo/`workspace_id`.
- [ ] `GET /answers/{id}/evidence.pdf` gera/serve o PDF (cache em disco).
- **Pronto quando:** perguntar via API, obter o PDF pelo `id` e ver os dados persistidos no SQLite.

### Fase 4 — Upload de documentos

- [ ] `POST /documents` (multipart): valida ser PDF, limita tamanho, salva por `file_hash`, cria registro `pending`.
- [ ] Ingestão síncrona roda `ingest.py`; status → `ready`/`failed` (com `error_message`).
- [ ] Recuperação respeita o seletor de escopo: oficiais · meus · ambos.
- [ ] Excluir documento privado (registro + vetores + arquivo).
- **Pronto quando:** subir um PDF novo e obter resposta baseada nele, sem vazar para outro workspace.

### Fase 5 — Interface web

- [ ] Chat: pergunta → resposta + citações clicáveis.
- [ ] Visualizador PDF.js abrindo na página realçada + botão "baixar pacote de evidências".
- [ ] Upload de documento + lista de "meus documentos" + seletor de escopo.
- [ ] Painel explicativo recolhível: query, páginas, scores, `quote_status`, resumo de raciocínio.
- [ ] Empacotar tudo em **Docker Compose** (backend + frontend + volume de dados).
- **Pronto quando:** o fluxo completo (perguntar → validar evidência → subir doc) roda pelo navegador, localmente.

### Fase 6 — Avaliação (enxuta)

- [ ] Conjunto de ~30 perguntas com página(s)-ouro anotada(s).
- [ ] Script que calcula **hit rate @k** e **% de citações `validated`/`approximate`**.
- [ ] `not_found` desagregado por `has_text_layer` (separa descasamento visual de alucinação real).
- [ ] Teste automatizado de isolamento entre workspaces.
- **Pronto quando:** rodar o script e obter as métricas num relatório simples. *(Reranking/query rewriting só se as métricas mostrarem necessidade.)*
