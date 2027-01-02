# Arquitetura e Roadmap — Currículo Match

Este documento descreve a arquitetura técnica atual do **Currículo Match**, seus contratos internos de dados e o roadmap de evolução incremental.

---

## 1. Visão geral do fluxo

```mermaid
flowchart LR
    UI["Frontend SPA (React + Vite + Tailwind)"] -->|"REST API (/api/*)"| WEB["FastAPI (src/web.py)"]
    WEB -->|"cria pasta queued"| STORE["Storage em Disco (outputs/)"]
    STORE -->|"event_hub.publish()"| SSE["SSE (/api/events)"]
    SSE -.->|"tempo real"| UI
    WEB -->|"enqueue_analysis / enqueue_tailor"| QUEUE["JobQueue (ThreadPoolExecutor)"]
    QUEUE -->|"lê 3 arquivos .md"| PROF["Perfil Base (src/profile.py)"]
    QUEUE -->|"monta prompt + schema"| AI["Multi-Provider IA (src/ai.py)"]
    AI -->|"CLIs locais"| CLIS["agy / codex / claude"]
    AI -->|"APIs HTTP (httpx)"| APIS["Gemini / OpenAI / Anthropic"]
    AI -->|"Pydantic validado"| QUEUE
    QUEUE -->|"Etapa 2: HTML -> PDF A4"| PDF["Chrome Headless + pypdf (src/pdf.py)"]
    PDF --> STORE
    PDF -->|"cópia opcional"| DEST["Pasta Padrão de PDFs"]
```

---

## 2. Etapas de processamento

### Etapa 1 — Análise de Aderência (`AnaliseVaga`)
1. Usuário cola a descrição da vaga (mínimo de 100 caracteres após `sanitize_job_text`).
2. `create_pending_run()` cria imediatamente `outputs/<timestamp>-<empresa>-<slug>/` com `vaga.txt` e `meta.json` (`status="queued"`).
3. `JobQueue` executa `_run_analysis()` em segundo plano:
   - Lê os 3 `.md` do perfil base via `load_profile_text()`.
   - Monta o prompt de avaliação (`build_score_prompt`) e chama `run_structured(..., AnaliseVaga, effort=prefs.score_effort)`.
   - Atualiza `meta.json` continuamente com `progress_percent` e `progress_message`.
   - Salva `analise.json` e muda o status para `ready`.

### Etapa 2 — Currículo ATS + Cover Letter (`CurriculoAdaptado`)
1. Usuário clica em **Gerar Currículo** (`POST /runs/{run_id}/generate`).
2. Se `profile_dir` estiver inválido ou `pdf_output_dir` não estiver configurado, o frontend abre automaticamente o modal de configuração de pastas antes de enviar.
3. `JobQueue` executa `_run_tailor()`:
   - Chama `run_structured(..., CurriculoAdaptado, effort=prefs.tailor_effort)`.
   - Renderiza `templates/resume.html` e exporta `curriculo.pdf` via Chrome headless; se `pages > 1`, re-renderiza automaticamente com `compact=True`.
   - Renderiza `templates/cover_letter.html` e gera `cover-letter.txt`, `cover-letter.html` e `cover-letter.pdf`.
   - Se `pdf_output_dir` estiver definido, exporta cópias nomeadas (`<Nome>-Curriculo-<Empresa>-<LANG>.pdf` e `<Nome>-Cover-Letter-<Empresa>-<LANG>.pdf`).
   - Salva `curriculo.json` e atualiza `meta.json` (`status="ready"`).

---

## 3. Camada Multi-Provider de IA (`src/ai.py` + `src/config.py`)

| Provider ID | Tipo | Mecanismo | Structured Output | Esforço |
|---|---|---|---|---|
| `agy` | CLI local | `agy --output-format stream-json` | `--json-schema <arquivo>` | Sufixo na família (`-low`/`-medium`/`-high`) ou `--effort` |
| `codex` | CLI local | `codex exec --json --sandbox read-only` (stdin) | `--output-schema` (strict) + `--output-last-message` | `-c model_reasoning_effort="<effort>"` |
| `claude` | CLI local | `claude -p --output-format json --no-session-persistence` (stdin) | `--json-schema <json>` (`structured_output`) | `--effort <effort>` |
| `gemini_api` | API HTTP | `generativelanguage.googleapis.com` (`httpx`) | `responseMimeType` + `responseJsonSchema` | N/A |
| `openai_api` | API HTTP | `{base_url}/chat/completions` (`httpx`) | `response_format: json_schema` (`strict: true`) | `reasoning_effort` (para `o1`/`o3`/`o4`/`gpt-5`) |
| `anthropic_api` | API HTTP | `api.anthropic.com/v1/messages` (`httpx`) | `tool_choice` forçado (`emit_structured_output`) | N/A |

- **Resolução de precedência:** `preferences.json` (UI) → `.env` (`Settings`) → default de `PROVIDER_CATALOG`.
- **Cota ao vivo (`GET /api/usage`):** disponível para `agy` via `agy usage --json` com cache em memória de 60s.

---

## 4. Contrato de arquivos em disco

### `outputs/curriculo-match.db` (SQLite)
Índice local (modo WAL, com conexões reutilizadas por thread e cache de sincronização baseado no estado de `outputs/`) sincronizado automaticamente com todas as pastas de `outputs/` (inclusive backfill de análises anteriores). Guarda metadados de listagem e os campos do funil de candidaturas (`application_status`, `applied_at`, `application_updated_at`, `application_url`, `application_notes`), também espelhados em `meta.json`. Atualizações de progresso (`set_run_status`) gravam `meta.json` e atualizam o SQLite diretamente sem reler `analise.json`.

### `outputs/<run_id>/`
- `vaga.txt` — texto sanitizado da vaga
- `meta.json` — estado do job (`queued | analyzing | generating | ready | error`), progresso, timestamps, `pdf_pages` e caminhos exportados
- `analise.json` — JSON validado de `AnaliseVaga`
- `curriculo.json` — JSON validado de `CurriculoAdaptado`
- `curriculo.html` / `curriculo.pdf` — artefatos do currículo (1 página A4)
- `cover-letter.txt` / `cover-letter.html` / `cover-letter.pdf` — artefatos da cover letter

### `preferences.json` (ignorado pelo Git, `chmod 0600` quando há chaves)
Armazena `ai_provider`, `score_effort`, `tailor_effort`, `profile_dir`, `pdf_output_dir`, modelos customizados por provider, `openai_base_url` e chaves de API opcionais inseridas pela UI.

---

## 5. Rotas principais (`src/web.py`)

| Método e Rota | Função |
|---|---|
| `GET /`, `GET /candidaturas` e `GET /runs/{run_id}` | Serve o build SPA em `frontend/dist/index.html` (ou fallback `templates/index.html` com `?legacy=1`). |
| `GET /assets/{path}` | Serve os bundles JS/CSS compilados pelo Vite (`frontend/dist/assets`). |
| `GET /api/events` | Stream **Server-Sent Events (SSE)** com atualizações instantâneas de status/progresso (`?once=1` para testes). |
| `GET /api/runs` / `GET /api/status` | Retorna snapshot JSON de todas as vagas (lido do índice SQLite). |
| `GET /api/runs/{run_id}` | Retorna detalhe completo de uma análise (`analise`, `curriculo`, `ats_coverage`, `vaga_texto`, status de candidatura, caminhos PDF). |
| `PATCH /api/runs/{run_id}/application` | Atualiza status no funil (`salva`, `aplicada`, `testes`, `entrevista`, `devolutiva_positiva`, `devolutiva_negativa`), link da vaga e anotações. |
| `GET /api/applications/export` | Exporta candidaturas filtradas (`status`, `q`, `min_score`) em Excel (`format=xlsx`, 2 abas) ou CSV (`format=csv`). |
| `POST /api/analyze` | Enfileira análise de nova vaga (com deduplicação via `submission_id`). |
| `POST /api/runs/{run_id}/generate` | Enfileira geração/regeração do currículo + cover letter + PDFs. |
| `POST /api/runs/{run_id}/retry` | Reenfileira análise após falha. |
| `POST /api/runs/{run_id}/update-job` | Atualiza `vaga.txt` e reanalisa ou regera currículo. |
| `DELETE /api/runs/{run_id}` | Exclui pasta da vaga em `outputs/` (bloqueado se `is_busy`). |
| `GET /api/usage` | Consulta cota de modelos do `agy` (cache 60s, `?refresh=1` força atualização). |
| `GET / POST /api/preferences` | Lê/salva configurações de provider, modelos, esforço, chaves (mascaradas no GET) e pastas. |
| `POST /api/pick-folder` | Abre seletor nativo de pastas do SO (`zenity`/`kdialog`/`yad`/`osascript`). |
| `GET /runs/{run_id}/preview` | Preview HTML do currículo gerado. |
| `GET /runs/{run_id}/pdf` | Download do PDF do currículo. |
| `GET /runs/{run_id}/cover-letter` | Download da cover letter em `.txt`. |
| `GET / POST /runs/{run_id}/cover-letter/pdf` | Download ou regeração do PDF da cover letter após edição manual. |

---

## 6. Roadmap de melhorias graduais

- [x] **1. Multi-provider de IA:** suporte a CLIs locais (`agy`, `codex`, `claude`) e APIs diretas (Gemini, OpenAI/compatível, Anthropic) com auto-save nas configurações.
- [x] **2. Novo Frontend (React + Vite + TypeScript + Tailwind CSS) + SSE:** paridade 100% da interface em SPA modular servido pelo FastAPI + atualizações em tempo real via Server-Sent Events (`/api/events`).
- [ ] **2b. Editor interativo de currículo lado a lado:** edição direta dos campos do `CurriculoAdaptado` (headline, resumo, skills, bullets) com preview HTML/PDF ao vivo.
- [x] **3. Indexação em SQLite + Funil de Candidaturas + Exportação Excel:** banco local `outputs/curriculo-match.db` com backfill automático, tags (*Salva*, *Aplicada*, *Testes*, *Entrevista*, *Devolutiva Positiva*, *Devolutiva Negativa*), link/anotações, aba `/candidaturas` e exportação `.xlsx`/`.csv`.
- [ ] **4. Geração de PDF portável:** avaliar `WeasyPrint` ou `Playwright` como alternativa/fallback ao Chrome headless no `PATH`.
- [ ] **5. Produtividade & cross-platform:** importação de vaga por URL, editor do perfil base na UI e suporte a Windows no seletor nativo de pastas.
