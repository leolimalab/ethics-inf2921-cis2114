# Planejamento Revisado — Interface Web para RAG Auditável de Guias de Saúde

> **Status:** revisão crítica do planejamento original · **Base:** `data_extraction_th/` · **Última atualização:** 2026-07-02

---

## 1. Objetivo revisado

Evoluir o protótipo local de RAG multimodal em `data_extraction_th/` para uma interface web local, multi-workspace e orientada à validação de evidências.

O foco principal do projeto deve ser permitir que o usuário confronte a resposta gerada com as fontes usadas pelo RAG. A contribuição ética mais forte não é expor uma suposta cadeia completa de pensamento do modelo, mas tornar explícita e verificável a relação:

```text
pergunta -> páginas recuperadas -> resposta -> citações -> evidências no PDF
```

### Objetivos do MVP

1. Permitir perguntas sobre guias oficiais e documentos privados enviados pelo usuário.
2. Isolar documentos privados por `workspace_id`, ainda sem autenticação formal.
3. Gerar respostas com citações estruturadas.
4. Produzir um PDF de evidências com páginas recuperadas e, quando possível, trechos citados realçados.
5. Exibir uma trilha explicativa do RAG: query, documentos recuperados, scores, citações, avisos e resumo de raciocínio quando disponível.

### Não objetivos do MVP

- Não prometer auditoria total da cadeia de pensamento interna do modelo.
- Não tratar `workspace_id` por cookie como privacidade forte.
- Não suportar formatos além de PDF.
- Não escalar para produção pública antes de autenticação, controle de acesso e política de retenção.

---

## 2. Diagnóstico do estado atual

O protótipo atual já demonstra a ideia central do sistema, mas ainda está organizado como experimento local:

- A ingestão está no notebook `data_extraction_th/extraction.ipynb`.
- O PDF é quebrado por página.
- Cada página é embutida usando embedding multimodal sobre os bytes do PDF.
- Os vetores são persistidos em Chroma local.
- A recuperação retorna páginas relevantes.
- A geração usa Gemini multimodal com as páginas recuperadas anexadas ao prompt.

### Problemas prioritários

1. `app.py` está desalinhado com o restante do código, pois importa funções que não existem em `app_models.py`.
2. Há inconsistência entre diretórios e nomes de coleção do Chroma.
3. A lógica reaproveitável ainda está presa ao notebook.
4. Não há separação clara entre documentos públicos e privados.
5. Não há histórico de perguntas, respostas, documentos, citações ou evidências.
6. O sistema ainda não armazena texto extraído por página, o que dificulta validar citações e realçar trechos no PDF.

### Decisão importante sobre granularidade

A unidade real de recuperação hoje é a página. Portanto, o sistema só pode afirmar com segurança que uma página foi recuperada, não que um parágrafo específico foi recuperado.

Por isso, o PDF anotado deve distinguir:

- **Página recuperada:** evidência fiel ao comportamento atual do RAG.
- **Trecho citado:** evidência adicional, dependente de extração textual e localização do trecho.
- **Citação validada:** trecho citado que foi encontrado literalmente ou por busca aproximada na página.

---

## 3. Princípios de implementação

### Evidência antes de explicação

O projeto deve priorizar fontes verificáveis. A interface deve destacar o que foi recuperado, o que foi citado e o que foi validado no documento.

### Linguagem cuidadosa sobre raciocínio

Em vez de prometer "auditabilidade total do raciocínio", o sistema deve falar em:

- trilha explicativa;
- resumo de raciocínio quando disponível;
- metadados do processo de RAG;
- evidências recuperadas e validadas.

Isso evita uma promessa técnica e epistemológica excessiva sobre o funcionamento interno do modelo.

### MVP local, mas com boas fronteiras

Mesmo rodando localmente, o sistema deve nascer com fronteiras claras:

- documentos públicos versus privados;
- `workspace_id` em todos os registros privados;
- configuração centralizada;
- metadados persistidos;
- contratos de API explícitos.

---

## 4. Arquitetura alvo revisada

```text
Frontend Next.js/React
    |
    | chat, upload, visualizador PDF, painel de evidências
    v
Backend FastAPI
    |
    | /ask
    | /documents
    | /answers/{id}/evidence.pdf
    v
Serviços de aplicação
    |
    | ingest.py
    | retrieval.py
    | generation.py
    | evidence.py
    v
Persistência local
    |
    | Postgres: workspaces, documentos, mensagens, citações, feedback
    | Chroma: vetores públicos e privados
    | filesystem: PDFs originais e PDFs de evidência
```

### Componentes

- **Backend:** FastAPI.
- **Frontend:** Next.js/React.
- **Vetores:** Chroma.
- **Metadados:** Postgres.
- **Arquivos:** volume local organizado por workspace e hash do documento.
- **PDF anotado:** PyMuPDF.
- **Ingestão assíncrona:** começar simples; Redis e worker entram quando o upload bloqueante virar problema real.
- **Deploy local:** Docker Compose.

### Observação sobre Redis e worker

Redis e worker são úteis, mas podem ser adiados. Para o primeiro MVP, é aceitável uma ingestão síncrona ou uma fila simples em processo, desde que a API exponha status de documento. Isso reduz complexidade inicial e permite validar o fluxo principal mais cedo.

---

## 5. Modelo de dados mínimo

O sistema deve persistir metadados suficientes para rastrear cada resposta até as evidências usadas.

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
- `storage_path`
- `status`: `pending`, `processing`, `ready`, `failed`
- `error_message`
- `created_at`

### `document_pages`

- `id`
- `document_id`
- `page_num`
- `page_text`
- `page_pdf_path` ou referência ao PDF original
- `metadata_json`

### `messages`

- `id`
- `workspace_id`
- `role`: `user` ou `assistant`
- `content`
- `created_at`

### `answers`

- `id`
- `workspace_id`
- `question`
- `answer`
- `explanation_summary`
- `model`
- `created_at`

### `answer_evidence`

- `id`
- `answer_id`
- `document_id`
- `page_num`
- `score`
- `quote`
- `quote_status`: `validated`, `approximate`, `not_found`, `not_provided`
- `annotation_level`: `page` ou `quote`

---

## 6. Refatoração de base

Antes da interface, a lógica do notebook deve virar módulos pequenos e testáveis.

### Módulos propostos

- `config.py`: carrega variáveis de ambiente e caminhos locais.
- `ingest.py`: recebe PDF, extrai páginas, texto e embeddings.
- `retrieval.py`: consulta Chroma com filtro por documentos públicos e `workspace_id`.
- `generation.py`: chama o modelo, gera resposta e citações estruturadas.
- `evidence.py`: cria PDF de evidências com marcações.
- `schemas.py`: modelos Pydantic compartilhados pela API.

### Contrato de ingestão

Para cada página, a ingestão deve salvar:

- embedding multimodal da página;
- texto extraído da página;
- número da página;
- documento de origem;
- `workspace_id` ou marcador público;
- hash do arquivo;
- metadados necessários para reconstruir a evidência.

Essa mudança é central para que o PDF anotado seja confiável.

---

## 7. Recuperação e escopo dos documentos

A busca deve combinar:

1. documentos públicos oficiais;
2. documentos privados do `workspace_id` atual.

O usuário deve poder filtrar:

- apenas guias oficiais;
- apenas meus documentos;
- ambos.

### Segurança mínima no MVP sem login

Mesmo sem autenticação, o sistema deve implementar:

- cookie `workspace_id` assinado;
- cookie `HttpOnly`;
- isolamento por filtro obrigatório em toda query privada;
- endpoint para limpar dados do workspace;
- aviso na UI de que o ambiente local não possui autenticação formal.

---

## 8. Geração de resposta estruturada

A resposta do modelo deve ser solicitada em formato estruturado.

Exemplo conceitual:

```json
{
  "answer": "Texto final em português.",
  "citations": [
    {
      "document_id": "doc_123",
      "page": 12,
      "quote": "Trecho literal citado.",
      "reason": "Por que esta página sustenta a resposta."
    }
  ],
  "warnings": [
    "A evidência recuperada é limitada."
  ]
}
```

### Regras de geração

- Responder em português.
- Citar páginas usadas.
- Não responder fora do escopo dos documentos.
- Indicar quando a evidência for insuficiente.
- Não inventar citações.
- Separar resposta final de metadados explicativos.

---

## 9. Trilha explicativa em vez de "thinking" total

O planejamento original trata a camada de *thinking* como raciocínio auditável. A revisão propõe uma formulação mais robusta:

> Exibir uma trilha explicativa do processo de RAG, incluindo query, páginas recuperadas, scores, citações, validação das citações e, quando a API disponibilizar, um resumo de raciocínio do modelo.

### O que exibir

- pergunta original;
- eventual reformulação da pergunta;
- documentos e páginas recuperados;
- scores de similaridade;
- citações retornadas pelo modelo;
- status de validação das citações;
- alertas de evidência fraca;
- custo, latência e tokens quando disponíveis;
- resumo de raciocínio do modelo, se fornecido pela API.

### O que não prometer

- cadeia completa de pensamento;
- prova de fidelidade interna do modelo;
- auditoria total do processo cognitivo;
- explicação causal garantida da resposta.

---

## 10. PDF de evidências

O PDF anotado é o diferencial principal do sistema.

### Nível A: páginas recuperadas

Sempre possível quando há acesso ao PDF original. O sistema gera um pacote com as páginas retornadas na recuperação, marcadas com borda ou anotação.

Esse nível é 100% fiel ao que o RAG efetivamente recuperou.

### Nível B: trechos citados

Possível quando:

- há texto extraído da página;
- o modelo retorna uma citação textual;
- o trecho é localizado no PDF por busca exata ou aproximada.

### Status da citação

Cada citação deve receber um status:

- `validated`: encontrada literalmente na página;
- `approximate`: encontrada por busca aproximada;
- `not_found`: não localizada;
- `not_provided`: o modelo não forneceu trecho textual.

Na UI, citações `not_found` devem aparecer como suspeitas, não como evidência confirmada.

### Entregas

- `GET /answers/{id}/evidence.pdf`
- botão para baixar pacote de evidências;
- visualização inline via PDF.js;
- link de cada citação para a página correspondente;
- cache do PDF gerado por resposta.

---

## 11. Upload de documentos

O upload deve ser simples no MVP, mas com controles mínimos.

### Fluxo

1. Usuário envia PDF.
2. Backend valida tipo, tamanho e integridade.
3. Arquivo é salvo por hash.
4. Registro `documents` é criado com status `pending`.
5. Ingestão extrai páginas, texto e embeddings.
6. Documento muda para `ready` ou `failed`.
7. Documento passa a aparecer no escopo privado do workspace.

### Validações mínimas

- aceitar apenas PDF;
- limitar tamanho do arquivo;
- sanitizar nome original;
- calcular hash para evitar duplicatas;
- registrar erro de ingestão;
- permitir excluir documento privado;
- não misturar documentos privados com acervo público.

---

## 12. Interface

A interface deve favorecer validação e leitura crítica.

### Áreas principais

- chat;
- seletor de escopo: guias oficiais, meus documentos, ambos;
- lista de documentos privados;
- painel de evidências por resposta;
- visualizador de PDF;
- painel explicativo recolhível.

### Para cada resposta

Mostrar:

- resposta final;
- páginas usadas;
- citações clicáveis;
- status de validação das citações;
- botão para PDF de evidências;
- avisos de baixa evidência;
- feedback do usuário.

---

## 13. Guardrails clínicos e éticos

Como o domínio é saúde, o sistema deve ser explícito sobre seus limites.

### Regras

- Não substituir avaliação profissional.
- Responder apenas com base nos documentos recuperados.
- Informar quando a pergunta estiver fora do escopo.
- Sinalizar evidência insuficiente.
- Evitar recomendações clínicas não sustentadas por fonte.
- Mostrar as fontes de forma acessível ao usuário.

### Mensagem de limite

Uma formulação possível:

> Esta resposta foi gerada com base nos documentos disponíveis no sistema. Ela não substitui avaliação de um profissional de saúde. Verifique as páginas citadas antes de tomar decisões clínicas.

---

## 14. Roadmap revisado

### Fase 0 — Fundação do RAG

- Extrair lógica do notebook para módulos.
- Padronizar Chroma, diretórios e coleção.
- Corrigir `app.py`.
- Criar configuração centralizada.
- Garantir ingestão de texto por página.

### Fase 1 — Evidência local

- Criar `evidence.py`.
- Gerar PDF com páginas recuperadas.
- Adicionar marcação por página.
- Validar funcionamento com os guias já indexados.

### Fase 2 — Resposta estruturada

- Fazer o modelo retornar JSON.
- Persistir resposta, citações e páginas usadas.
- Classificar citações como validadas, aproximadas ou suspeitas.

### Fase 3 — API local

- Criar endpoints `/ask`, `/documents` e `/answers/{id}/evidence.pdf`.
- Persistir metadados em Postgres.
- Aplicar `workspace_id` em documentos privados.

### Fase 4 — Interface web

- Criar chat.
- Criar upload de documentos.
- Criar painel de evidências.
- Integrar PDF.js.
- Adicionar citações clicáveis.

### Fase 5 — Ingestão assíncrona

- Adicionar worker e fila se o upload síncrono for lento.
- Exibir progresso da ingestão.
- Permitir retentativa em falhas.

### Fase 6 — Qualidade e avaliação

- Adicionar feedback do usuário.
- Medir latência, custo, tokens e taxa de citação suspeita.
- Criar conjunto de perguntas de avaliação.
- Testar isolamento entre workspaces.
- Avaliar reranking e query rewriting.

---

## 15. Primeiro incremento recomendado

O primeiro incremento deve ser pequeno e verificável:

1. Extrair ingestão mínima para `ingest.py`.
2. Salvar texto por página junto dos metadados.
3. Criar `retrieval.py` retornando páginas, scores e caminhos.
4. Criar `evidence.py` capaz de gerar um PDF apenas com as páginas recuperadas.

Esse caminho valida o diferencial central do projeto antes de introduzir frontend, Postgres, Redis ou autenticação.

---

## 16. Dependências previstas

- `pymupdf`: marcação e geração de PDF de evidências.
- `fastapi`: API local.
- `uvicorn`: servidor local.
- `pydantic`: schemas.
- `sqlalchemy` ou `sqlmodel`: persistência relacional.
- `psycopg`: driver Postgres.
- `python-multipart`: upload.
- `chromadb`: vetores.
- `python-dotenv`: configuração local.
- `redis`: apenas quando a fila assíncrona entrar.
- `next`, `react`, `pdfjs-dist`: frontend.

---

## 17. Critérios de sucesso do MVP

O MVP deve ser considerado bem-sucedido quando:

- uma pergunta retorna resposta em português com páginas citadas;
- o usuário consegue abrir um PDF de evidências;
- as páginas recuperadas aparecem marcadas;
- citações localizadas aparecem realçadas;
- citações não localizadas são sinalizadas como suspeitas;
- documentos privados não aparecem em outro workspace;
- o sistema informa quando não há evidência suficiente;
- o fluxo roda localmente via Docker Compose ou comandos documentados.

---

## 18. Riscos principais

### Risco: confiança excessiva no resumo de raciocínio

Mitigação: tratar como explicação auxiliar, não como auditoria completa.

### Risco: citação inventada pelo modelo

Mitigação: validar `quote` contra o texto da página e sinalizar `not_found`.

### Risco: isolamento fraco sem autenticação

Mitigação: comunicar limitação, assinar cookie e filtrar todo acesso por `workspace_id`.

### Risco: PDF sem camada de texto

Mitigação: cair para marcação por página e planejar OCR como melhoria futura.

### Risco: complexidade prematura

Mitigação: validar primeiro o ciclo pergunta, recuperação, resposta e PDF de evidências antes de adicionar worker, Redis e frontend completo.

---

## 19. Síntese

O planejamento revisado mantém a ambição original, mas desloca o centro do projeto para evidências verificáveis.

A proposta mais forte é construir um RAG que não apenas responda, mas permita ao usuário inspecionar de onde a resposta veio, quais páginas foram usadas, quais citações foram confirmadas e quais pontos devem ser tratados com cautela.

Esse enquadramento é tecnicamente mais seguro, eticamente mais defensável e mais adequado para um MVP local de pesquisa.
