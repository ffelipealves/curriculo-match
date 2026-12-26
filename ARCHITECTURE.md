# Arquitetura e Roadmap — Currículo Match

Este documento descreve a arquitetura técnica atual do **Currículo Match**, seus contratos internos de dados e o roadmap de evolução incremental.

---

## 1. Visão geral do fluxo

```mermaid
flowchart LR
    UI["Interface Web (templates/index.html)"] -->|"POST /api/analyze"| WEB["FastAPI (src/web.py)"]
    WEB -->|"cria pasta queued"| STORE["Storage em Disco (outputs/)"]
    WEB -->|"enqueue_analysis / enqueue_tailor"| QUEUE["JobQueue (ThreadPoolExecutor)"]
    QUEUE -->|"lê 3 arquivos .md"| PROF["Perfil Base (src/profile.py)"]
    QUEUE -->|"monta prompt + schema"| AI["Multi-Provider IA (src/ai.py)"]
    AI -->|"CLIs locais"| CLIS["agy / codex / claude"]
    AI -->|"APIs HTTP (httpx)"| APIS["Gemini / OpenAI / Anthropic"]
    AI -->|"Pydantic validado"| QUEUE
    QUEUE -->|"Etapa 2: HTML -> PDF A4"| PDF["Chrome Headless + pypdf (src/pdf.py)"]
    PDF --> STORE
    PDF -->|"cópia opcional"| DEST["Pasta Padrão de PDFs"]
    UI -.->|"polling /api/status"| WEB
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
| `GET /` | Tela inicial (formulário de nova vaga + histórico na sidebar). |
| `GET /runs/{run_id}` | Visualização detalhada com abas (`score`, `gaps`, `curriculo`, `cover`, `vaga`). |
| `POST /api/analyze` / `POST /analyze` | Enfileira análise de nova vaga (com deduplicação via `submission_id`). |
| `GET /api/status` | Retorna estado e progresso de todas as vagas para atualização ao vivo. |
| `GET /api/usage` | Consulta cota de modelos do `agy` (cache 60s, `?refresh=1` força atualização). |
| `GET / POST /api/preferences` | Lê/salva configurações de provider, modelos, esforço, chaves (mascaradas no GET) e pastas. |
| `POST /api/pick-folder` | Abre seletor nativo de pastas do SO (`zenity`/`kdialog`/`yad`/`osascript`). |
| `POST /runs/{run_id}/generate` | Enfileira geração/regeração do currículo + cover letter + PDFs. |
| `POST /runs/{run_id}/retry` | Reenfileira análise após falha. |
| `POST /runs/{run_id}/update-job` | Atualiza `vaga.txt` e reanalisa ou regera currículo. |
| `GET /runs/{run_id}/preview` | Preview HTML do currículo gerado. |
| `GET /runs/{run_id}/pdf` | Download do PDF do currículo. |
| `GET /runs/{run_id}/cover-letter` | Download da cover letter em `.txt`. |
| `GET / POST /runs/{run_id}/cover-letter/pdf` | Download ou regeração do PDF da cover letter após edição manual. |
| `POST /runs/{run_id}/delete` | Exclui pasta da vaga em `outputs/` (bloqueado se `is_busy`). |

---

## 6. Roadmap de melhorias graduais

- [x] **1. Multi-provider de IA:** suporte a CLIs locais (`agy`, `codex`, `claude`) e APIs diretas (Gemini, OpenAI/compatível, Anthropic) com auto-save nas configurações.
- [ ] **2. Modularização do Frontend + SSE:** extrair CSS e JS de `templates/index.html` para `static/` + partials Jinja2 e trocar polling de `/api/status` por Server-Sent Events (SSE).
- [ ] **3. Indexação em SQLite + Funil de Candidaturas:** indexar metadados de `outputs/` em SQLite para listagem/busca rápida e acompanhamento de status (*Salva → Aplicada → Entrevista → Oferta*).
- [ ] **4. Geração de PDF portável:** avaliar `WeasyPrint` ou `Playwright` como alternativa/fallback ao Chrome headless no `PATH`.
- [ ] **5. Produtividade & cross-platform:** importação de vaga por URL, editor do perfil base na UI e suporte a Windows no seletor nativo de pastas.
