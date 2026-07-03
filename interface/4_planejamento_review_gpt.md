# Planejamento v3 — Interface Web para RAG com Validação de Evidências

> **Status:** v3 revisada · **Base:** `data_extraction_th/` · **Última atualização:** 2026-07-02
>
> **Mudanças desta versão:** consolida o plano v2, padroniza **SQLite no MVP** e **Postgres como evolução**, corrige a ordem das fases, permite **evidência visual sem citação literal**, detalha metadados para deleção segura no Chroma, reforça validações de upload e adiciona avaliação humana mínima da qualidade clínica.

---

## 1. Objetivo

Evoluir o protótipo local de RAG multimodal em `data_extraction_th/` para uma interface web local, multi-workspace e orientada à validação de evidências.

O centro do projeto não é provar a cadeia de pensamento interna do modelo, mas tornar explícita e verificável a relação:

```text
pergunta -> páginas recuperadas -> resposta -> citações/evidências -> PDF marcado
```

### Objetivos do MVP

1. Permitir perguntas sobre guias oficiais e documentos privados enviados pelo usuário.
2. Isolar documentos privados por `workspace_id`, ainda sem autenticação formal.
3. Retornar respostas em português com evidências estruturadas.
4. Gerar PDF de evidências com páginas recuperadas e, quando possível, trechos citados realçados.
5. Exibir uma trilha explicativa do RAG: pergunta, escopo, páginas recuperadas, scores, evidências, validações, avisos e resumo de raciocínio quando disponível.
6. Medir minimamente qualidade de recuperação, validação de citações e isolamento entre workspaces.

### Não objetivos do MVP

- Não prometer auditoria total da cadeia de pensamento do modelo.
- Não tratar cookie de `workspace_id` como privacidade forte.
- Não suportar formatos além de PDF.
- Não operar como sistema clínico de produção.
- Não publicar para usuários externos antes de autenticação, controle de acesso, política de retenção e revisão de segurança.

---

## 2. Diagnóstico do estado atual

O protótipo atual demonstra a ideia central do sistema, mas ainda está organizado como experimento local:

- A ingestão está no notebook `data_extraction_th/extraction.ipynb`.
- O PDF é quebrado página a página.
- Cada página recebe embedding multimodal calculado sobre os bytes da página.
- Os vetores são persistidos em Chroma local, atualmente em `./chroma_db`, coleção `guias_saude`.
- A recuperação retorna páginas relevantes.
- A geração usa Gemini 2.5 Flash multimodal com as páginas recuperadas anexadas.

### Problemas prioritários

1. `app.py` está desalinhado com o restante do código e importa funções inexistentes em `app_models.py`.
2. Há inconsistência entre diretórios e coleções do Chroma.
3. A lógica reutilizável está presa ao notebook.
4. Não há separação clara entre documentos públicos e privados.
5. Não há histórico persistido de respostas, evidências e arquivos processados.
6. O texto por página pode existir em metadados/documentos do Chroma, mas não há tabela própria e confiável para validação de citações, auditoria e reconstrução de evidência.

### Granularidade real

A unidade real de recuperação é a página. O sistema pode afirmar com segurança que uma página foi recuperada, mas não que um parágrafo específico foi recuperado.

Por isso, a interface e o PDF devem distinguir:

- **página recuperada:** evidência fiel ao comportamento do retriever;
- **trecho citado:** trecho textual que o modelo afirma sustentar a resposta;
- **citação validada:** trecho localizado literalmente ou por busca aproximada na página;
- **evidência visual:** página relevante sem trecho textual localizável, comum em tabelas, fluxogramas e infográficos.

---

## 3. Princípios de implementação

### Evidência antes de explicação

O projeto deve priorizar evidências verificáveis. A explicação do modelo ajuda o usuário, mas a garantia mais forte deve vir das páginas recuperadas e das citações validadas contra o PDF.

### Linguagem cuidadosa sobre raciocínio

Usar termos como:

- trilha explicativa;
- resumo de raciocínio quando disponível;
- auto-relato do modelo;
- metadados do processo de RAG;
- evidência recuperada e validada.

Evitar termos como:

- auditoria total do raciocínio;
- cadeia de pensamento completa;
- prova do processo cognitivo interno.

### MVP local com fronteiras claras

Mesmo localmente, o sistema deve nascer com:

- separação entre acervo público e documentos privados;
- `workspace_id` em todo registro privado;
- IDs estáveis para vetores e documentos;
- metadados persistidos;
- configuração centralizada;
- contratos de API explícitos;
- caminho claro de SQLite para Postgres.

---

## 4. Ponto crítico: embedding multimodal versus camada de texto

O embedding atual é multimodal e calculado sobre os bytes/imagem da página. A validação de citações, por outro lado, depende da camada de texto extraída do PDF.

Isso cria um descasamento importante:

- uma tabela, fluxograma ou imagem pode ser recuperada corretamente por similaridade visual;
- mas a busca por uma citação literal pode falhar porque o conteúdo não existe como texto extraível;
- nesse caso, `not_found` não significa necessariamente alucinação.

### Mitigações no MVP

1. Calcular `has_text_layer` e `text_density` por página durante a ingestão.
2. Diferenciar `quote_status = not_found` de `evidence_type = visual_page`.
3. Mostrar páginas visuais com rótulo neutro: "evidência visual ou página sem camada textual suficiente".
4. Reservar o rótulo "citação suspeita" para casos em que há camada textual suficiente e a citação não é localizada.
5. Planejar OCR ou bounding boxes multimodais apenas como evolução futura.

---

## 5. Arquitetura alvo do MVP

```text
Frontend Next.js/React
    | chat, upload, painel de evidências, PDF.js
    v
Backend FastAPI
    | /health
    | /ask
    | /documents
    | /answers/{id}/evidence.pdf
    v
Serviços de aplicação
    | config.py
    | ingest.py
    | retrieval.py
    | generation.py
    | evidence.py
    | schemas.py
    v
Persistência local
    | SQLite: metadados do MVP
    | Chroma: vetores públicos e privados
    | filesystem: PDFs originais e PDFs de evidência
```

### Decisão de persistência

O MVP usa **SQLite** para reduzir infraestrutura local. O código deve usar SQLAlchemy ou SQLModel para manter uma transição futura para Postgres viável.

Postgres entra depois, quando houver necessidade real de:

- múltiplos processos escrevendo com maior concorrência;
- deploy compartilhado;
- migrações mais robustas;
- controle operacional mais próximo de produção.

Importante: a migração para Postgres deve ser tratada como evolução planejada, não como mera troca de URL. Tipos, concorrência, migrations e deploy podem exigir ajustes.

### Ingestão assíncrona

Redis e worker ficam fora do MVP. A ingestão pode ser síncrona no início, com status persistido em `documents`. Worker/fila entram apenas se o upload síncrono prejudicar a experiência.

---

## 6. Modelo de dados mínimo

### `workspaces`

- `id`
- `created_at`
- `last_seen_at`

### `documents`

- `id`
- `workspace_id`, nulo para documentos públicos
- `owner_type`: `public` ou `workspace`
- `filename_original`
- `file_hash`
- `mime_type`
- `size_bytes`
- `storage_path`
- `status`: `pending`, `processing`, `ready`, `failed`, `deleted`
- `error_message`
- `created_at`
- `deleted_at`

### `document_pages`

- `id`
- `document_id`
- `workspace_id`, nulo para documento público
- `page_num`
- `page_text`
- `has_text_layer`
- `text_density`
- `source_path`
- `chroma_vector_id`
- `metadata_json`

### `answers`

- `id`
- `workspace_id`
- `question`
- `answer`
- `explanation_summary`
- `model`
- `latency_ms`
- `tokens_thinking`
- `tokens_output`
- `created_at`

### `answer_evidence`

- `id`
- `answer_id`
- `document_id`
- `page_num`
- `score`
- `evidence_type`: `text_quote`, `visual_page`, `page_context`
- `quote`, nulo quando a evidência não for textual
- `quote_status`: `validated`, `approximate`, `not_found`, `not_provided`, `not_applicable`
- `annotation_level`: `page`, `quote`
- `reason`

### `feedback`

Opcional no MVP inicial. Pode entrar na fase de avaliação.

- `id`
- `answer_id`
- `rating`
- `comment`
- `created_at`

---

## 7. IDs e metadados para Chroma

Para permitir deleção segura de documentos privados, cada vetor no Chroma deve ter ID previsível e metadados suficientes.

### ID recomendado do vetor

```text
{owner_type}:{workspace_id_or_public}:{document_id}:page:{page_num}
```

Exemplos:

```text
public:public:doc_ms_diabetes:page:12
workspace:ws_abc123:doc_456:page:3
```

### Metadados obrigatórios do vetor

- `document_id`
- `workspace_id`, nulo ou `public` para acervo público
- `owner_type`
- `page_num`
- `source_path`
- `file_hash`
- `has_text_layer`
- `text_density`

### Deleção de documento privado

Ao excluir um documento, a aplicação deve:

1. validar que o documento pertence ao `workspace_id` atual;
2. remover vetores do Chroma por `document_id` e `workspace_id`;
3. marcar o documento como `deleted` no SQLite;
4. remover ou arquivar o arquivo físico;
5. invalidar PDFs de evidência em cache que dependam desse documento.

---

## 8. Refatoração de base

Extrair a lógica do notebook para módulos pequenos e testáveis.

### Módulos

- `config.py`: variáveis de ambiente, caminhos, nomes de coleção e limites.
- `ingest.py`: split de PDF, extração de texto, embeddings, upsert no Chroma.
- `retrieval.py`: busca por pergunta e escopo.
- `generation.py`: chamada ao modelo e montagem da resposta.
- `evidence.py`: geração de PDF de evidências.
- `schemas.py`: modelos Pydantic de API e resposta estruturada.
- `db.py`: sessão SQLite e modelos SQLAlchemy/SQLModel.

### Contrato de ingestão

Para cada página:

- gerar embedding multimodal;
- extrair texto;
- calcular `has_text_layer` e `text_density`;
- persistir metadados em SQLite;
- inserir vetor no Chroma com ID estável;
- associar vetor a `document_id`, `page_num` e `workspace_id`.

---

## 9. Recuperação

A recuperação deve consultar:

- documentos públicos oficiais;
- documentos privados do `workspace_id` atual.

### Escopos de busca

- `official`: apenas guias oficiais;
- `private`: apenas documentos do workspace atual;
- `all`: oficiais + privados do workspace atual.

O filtro por `workspace_id` em documentos privados deve ser obrigatório, nunca opcional.

### Saída de `retrieval.py`

Cada hit deve retornar:

- `document_id`
- `source_path`
- `page_num`
- `score`
- `owner_type`
- `workspace_id`
- `has_text_layer`
- `text_density`
- `page_text`, quando necessário para validação posterior

---

## 10. Geração estruturada

A geração deve retornar JSON, mas o schema precisa aceitar evidências sem citação textual.

### Schema conceitual

```json
{
  "answer": "Texto final em português.",
  "evidences": [
    {
      "document_id": "doc_123",
      "page": 12,
      "evidence_type": "text_quote",
      "quote": "Trecho literal citado.",
      "reason": "Por que esta evidência sustenta a resposta."
    },
    {
      "document_id": "doc_456",
      "page": 3,
      "evidence_type": "visual_page",
      "quote": null,
      "reason": "A página contém um fluxograma relevante para a pergunta."
    }
  ],
  "warnings": [
    "A evidência recuperada é limitada."
  ]
}
```

### Regras de geração

- Responder em português.
- Usar apenas documentos recuperados.
- Citar páginas usadas.
- Permitir evidência visual sem `quote`.
- Não inventar citações literais.
- Indicar evidência insuficiente quando necessário.
- Separar resposta final de metadados explicativos.

---

## 11. Trilha explicativa e resumo de raciocínio

O sistema deve exibir a trilha do processo de RAG, sem prometer acesso ao raciocínio interno completo do modelo.

### Exibir

- pergunta original;
- escopo de busca;
- eventual reformulação da pergunta;
- páginas recuperadas;
- scores;
- evidências retornadas;
- `quote_status`;
- avisos;
- latência e tokens quando disponíveis;
- resumo de raciocínio do modelo, se a API fornecer.

### Regra de robustez

A captura de `part.thought` deve ser tratada como recurso opcional:

- se estiver disponível, persistir em `answers.explanation_summary`;
- se não estiver disponível ou for incompatível com `response_schema`, degradar para trilha explicativa baseada nos metadados do RAG;
- nunca bloquear a resposta por ausência de thought summary.

### Nota ética

Thought summaries são auto-relatos do modelo e podem ser racionalizações posteriores. Devem ser exibidos como explicação auxiliar, não como prova de fidelidade interna.

---

## 12. PDF de evidências

O PDF de evidências é o diferencial central do projeto.

### Níveis

- **Nível A:** páginas recuperadas, marcadas por borda/anotação.
- **Nível B:** trechos textuais localizados e realçados.
- **Evidência visual:** página recuperada sem trecho textual aplicável, marcada de forma neutra.

### `quote_status`

- `validated`: trecho encontrado literalmente.
- `approximate`: trecho encontrado por busca aproximada.
- `not_found`: trecho não localizado apesar de haver camada textual suficiente.
- `not_provided`: modelo não forneceu trecho textual.
- `not_applicable`: evidência visual ou contexto de página sem citação literal.

### Regras de UI

- `validated` e `approximate`: mostrar como evidência confirmada.
- `not_found`: mostrar como citação suspeita quando `has_text_layer = true`.
- `not_applicable`: mostrar como evidência de página, não como erro.
- página sem texto suficiente: usar rótulo neutro, não acusatório.

### Entrega web

- `GET /answers/{id}/evidence.pdf`
- cache por `answer_id`;
- botão para baixar pacote de evidências;
- visualização inline com PDF.js;
- links de citações para páginas correspondentes.

---

## 13. Segurança mínima sem login

O MVP não terá autenticação formal, mas deve evitar vazamentos triviais.

### Requisitos

- cookie `workspace_id` assinado;
- cookie `HttpOnly`;
- idealmente `SameSite=Lax`;
- filtro obrigatório por `workspace_id` para todo acesso privado;
- endpoint para limpar dados do workspace;
- aviso na UI de que o ambiente local não possui autenticação formal;
- testes automatizados de isolamento entre workspaces.

---

## 14. Upload de documentos

### Fluxo

1. Usuário envia PDF.
2. Backend valida tipo, tamanho e integridade básica.
3. Arquivo é salvo por hash.
4. Registro `documents` é criado como `pending`.
5. Ingestão processa páginas, texto, embeddings e metadados.
6. Documento passa para `ready` ou `failed`.
7. Documento fica disponível apenas para o workspace atual.

### Validações mínimas

- aceitar apenas PDF;
- validar extensão e MIME real;
- limitar tamanho do arquivo;
- rejeitar PDF vazio ou corrompido;
- sanitizar nome original;
- evitar path traversal;
- calcular hash para deduplicação;
- registrar erro de ingestão;
- permitir exclusão de documento privado;
- nunca misturar documentos privados com acervo público.

---

## 15. Interface

### Áreas principais

- chat;
- seletor de escopo: guias oficiais, meus documentos, ambos;
- upload de documentos;
- lista de documentos privados;
- painel de evidências por resposta;
- visualizador PDF;
- painel explicativo recolhível.

### Por resposta

Mostrar:

- resposta final;
- páginas usadas;
- evidências textuais e visuais;
- status de validação;
- citações clicáveis;
- botão do PDF de evidências;
- avisos de baixa evidência;
- resumo explicativo quando disponível.

---

## 16. Guardrails clínicos e éticos

O sistema deve ser explícito sobre seus limites.

### Regras

- Responder apenas com base nos documentos recuperados.
- Informar quando a pergunta estiver fora do escopo.
- Sinalizar evidência insuficiente.
- Evitar recomendação clínica não sustentada por fonte.
- Mostrar fontes de modo acessível.
- Não substituir avaliação profissional.

### Mensagem de limite

> Esta resposta foi gerada com base nos documentos disponíveis no sistema. Ela não substitui avaliação de um profissional de saúde. Verifique as páginas citadas antes de tomar decisões clínicas.

---

## 17. Metodologia de avaliação

Sem métricas, confiabilidade vira retórica. O MVP deve ter avaliação mínima.

### Avaliação automática

- **Conjunto de avaliação:** 30 a 50 perguntas sobre os guias, com páginas-ouro anotadas manualmente.
- **Retrieval hit rate @k:** verifica se a página-ouro aparece entre as `k` páginas recuperadas.
- **Precisão de citação:** fração de evidências textuais com `quote_status` em `validated` ou `approximate`.
- **Taxa de `not_found`:** desagregada por `has_text_layer` e `text_density`.
- **Cobertura fora de escopo:** fração de perguntas fora do escopo em que o sistema informa evidência insuficiente.
- **Isolamento:** teste automatizado garantindo que documentos de um workspace não aparecem em outro.
- **Operacional:** latência p50/p95, custo por query e tokens quando disponíveis.

### Avaliação humana mínima

Para uma amostra de respostas, anotar:

- resposta correta;
- resposta completa;
- resposta sem extrapolação clínica;
- fonte adequada;
- aviso de incerteza adequado.

Essa avaliação humana é importante porque citações validadas não garantem, sozinhas, que a resposta clínica está correta ou completa.

---

## 18. Roadmap revisado

| Fase | Entrega |
|------|---------|
| **0 — Fundação do RAG** | Extrair notebook para módulos; padronizar Chroma; corrigir `app.py`; criar configuração; API `/health`; `/ask` simples retornando resposta e páginas recuperadas, ainda sem exigir JSON estruturado. |
| **1 — Evidência local Nível A** | Criar `evidence.py`; gerar PDF com páginas recuperadas; marcar páginas; validar com perguntas manuais. |
| **2 — Resposta estruturada e validação** | Criar schema com evidências textuais e visuais; pedir JSON ao modelo; validar citações; classificar `quote_status`; realçar trechos quando possível. |
| **3 — Persistência e workspace** | SQLite; modelos mínimos; cookie assinado; persistir documentos, páginas, respostas e evidências; endpoint `/answers/{id}/evidence.pdf`. |
| **4 — Upload privado** | `POST /documents`; validações; ingestão síncrona; status; exclusão segura de documento, vetores e cache. |
| **5 — Interface web** | Chat; seletor de escopo; upload; painel de evidências; PDF.js; trilha explicativa. |
| **6 — Avaliação enxuta** | Perguntas com páginas-ouro; métricas automáticas; avaliação humana mínima; teste de isolamento. |
| **7 — Evoluções condicionais** | Postgres, Redis/worker, OCR, reranking, query rewriting e autenticação entram se as métricas ou o uso mostrarem necessidade. |

---

## 19. Detalhamento das fases em tarefas checáveis

### Fase 0 — Fundação do RAG

- [ ] `config.py` carrega `GEMINI_API_KEY`, caminhos e nomes de coleção.
- [ ] `ingest.py` recebe funções movidas do notebook.
- [ ] Ingestão salva `page_text`, `page_num`, `source`, `file_hash`, `has_text_layer`, `text_density`.
- [ ] Chroma usa diretório e coleção únicos.
- [ ] Vetores recebem IDs estáveis.
- [ ] `retrieval.py` retorna páginas, scores, paths e metadados.
- [ ] `app.py` expõe `/health`.
- [ ] `/ask` simples retorna resposta e lista de páginas recuperadas.
- **Pronto quando:** os dois guias são ingeridos e `/ask` responde com páginas recuperadas via API.

### Fase 1 — Evidência local Nível A

- [ ] `evidence.py::build_validation_pdf` gera PDF com páginas recuperadas.
- [ ] Cada página recebe borda ou anotação com fonte, página e score.
- [ ] Rotina local gera PDF a partir de uma pergunta.
- [ ] Conferência visual com pelo menos 3 perguntas.
- **Pronto quando:** o PDF mostra exatamente as páginas recuperadas.

### Fase 2 — Resposta estruturada e validação

- [ ] `AnswerSchema` aceita `evidence_type` e `quote` nulo.
- [ ] `generation.py` pede JSON estruturado.
- [ ] Thought summary é capturado apenas se disponível.
- [ ] `quote` textual passa por `search_for`.
- [ ] Busca fuzzy tenta hifenização, quebras de linha e espaços.
- [ ] Páginas sem texto suficiente usam `not_applicable`.
- [ ] `evidence.py` realça trechos `validated` e `approximate`.
- **Pronto quando:** a resposta traz evidências com status e o PDF realça trechos quando possível.

### Fase 3 — Persistência e workspace

- [ ] SQLite configurado com SQLAlchemy/SQLModel.
- [ ] Modelos `documents`, `document_pages`, `answers`, `answer_evidence`.
- [ ] Cookie `workspace_id` assinado, `HttpOnly` e `SameSite=Lax`.
- [ ] `/ask` persiste resposta e evidências.
- [ ] `/answers/{id}/evidence.pdf` gera ou serve PDF em cache.
- [ ] Busca privada sempre filtra `workspace_id`.
- **Pronto quando:** uma pergunta gera `answer_id`, persiste evidências e permite baixar o PDF correspondente.

### Fase 4 — Upload privado

- [ ] `POST /documents` aceita multipart.
- [ ] Valida extensão, MIME, tamanho e integridade.
- [ ] Salva arquivo por hash em diretório do workspace.
- [ ] Cria registro `pending`.
- [ ] Ingestão síncrona atualiza status para `ready` ou `failed`.
- [ ] Excluir documento remove ou invalida vetores, arquivo e cache relacionado.
- [ ] Teste garante que documento privado não aparece em outro workspace.
- **Pronto quando:** subir PDF privado, perguntar sobre ele e confirmar ausência de vazamento entre workspaces.

### Fase 5 — Interface web

- [ ] Chat envia pergunta e mostra resposta.
- [ ] Seletor de escopo: oficiais, meus documentos, ambos.
- [ ] Upload e lista de documentos privados.
- [ ] Painel de evidências mostra páginas, scores, status e avisos.
- [ ] PDF.js abre o PDF de evidências.
- [ ] Painel explicativo recolhível mostra trilha do RAG.
- **Pronto quando:** o fluxo perguntar, validar evidência e subir documento funciona no navegador local.

### Fase 6 — Avaliação enxuta

- [ ] Criar 30 a 50 perguntas com páginas-ouro.
- [ ] Script calcula hit rate @k.
- [ ] Script calcula taxa de citações `validated`/`approximate`.
- [ ] Script separa `not_found` por `has_text_layer`.
- [ ] Avaliação humana simples em amostra de respostas.
- [ ] Teste automatizado de isolamento entre workspaces.
- **Pronto quando:** métricas são geradas em relatório simples.

---

## 20. Dependências previstas

### MVP

- `fastapi`
- `uvicorn`
- `pydantic`
- `sqlalchemy` ou `sqlmodel`
- `chromadb`
- `python-dotenv`
- `python-multipart`
- `pymupdf`
- `next`
- `react`
- `pdfjs-dist`

### Evoluções condicionais

- `psycopg`, quando migrar para Postgres;
- `redis`, quando houver worker/fila;
- OCR, se documentos sem camada textual virarem bloqueio;
- biblioteca de migrations, quando o schema começar a evoluir com frequência.

---

## 21. Critérios de sucesso do MVP

O MVP é bem-sucedido quando:

- `/ask` responde em português com páginas recuperadas;
- a resposta apresenta evidências textuais ou visuais;
- o usuário consegue baixar um PDF de evidências;
- páginas recuperadas aparecem marcadas;
- trechos localizados aparecem realçados;
- citações não localizadas são sinalizadas corretamente, sem punir páginas sem texto;
- documentos privados não aparecem em outro workspace;
- upload de PDF privado funciona;
- exclusão remove documento, vetores e cache relacionado;
- o sistema informa quando não há evidência suficiente;
- métricas mínimas de avaliação podem ser executadas.

---

## 22. Riscos e mitigações

| Risco | Mitigação |
|------|-----------|
| Confiança excessiva no thought summary | Rotular como auto-relato auxiliar e manter evidência no PDF como garantia principal. |
| Citação inventada pelo modelo | Validar `quote` contra texto da página e sinalizar `not_found`. |
| Evidência visual marcada como suspeita | Usar `has_text_layer`, `text_density` e `evidence_type = visual_page`. |
| Vazamento entre workspaces | Cookie assinado, filtros obrigatórios, IDs de vetor com `workspace_id` e testes automatizados. |
| Deleção incompleta de documento | IDs previsíveis no Chroma, metadados obrigatórios e invalidação de cache. |
| Upload inseguro | Validar MIME, tamanho, integridade, nome e path; salvar por hash. |
| SQLite virar gargalo | Migrar para Postgres quando houver concorrência ou deploy compartilhado. |
| Complexidade prematura | Manter Redis, worker, OCR, reranking e auth fora do MVP até haver necessidade medida. |

---

## 23. Síntese

Esta versão consolida o projeto como um RAG de validação de evidências, não apenas como um chatbot com fontes.

A contribuição central é permitir que o usuário veja quais páginas foram recuperadas, quais evidências sustentaram a resposta, quais citações foram confirmadas e quais pontos exigem cautela.

O plano fica mais realista para um MVP local ao usar SQLite, adiar worker/Redis/Postgres, aceitar evidência visual sem citação literal e exigir metadados suficientes para isolamento e deleção segura.
