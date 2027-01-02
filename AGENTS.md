# AGENTS.md — Guia de Desenvolvimento para Agentes

Este arquivo orienta agentes de código (`agy`, `codex`, `claude` e similares) que atuam neste repositório (**Currículo Match**).

Para entender o fluxo técnico completo e o roadmap de evoluções, consulte também [`ARCHITECTURE.md`](ARCHITECTURE.md), [`README.md`](README.md) e [`PERFIL-BASE.md`](PERFIL-BASE.md).

---

## 1. O que é o projeto

Aplicação web local (Python 3.12 + FastAPI + Jinja2) para:
1. Avaliar a aderência de uma vaga de emprego (score `0–100`, 4 critérios, pontos fortes, gaps e palavras-chave ATS) comparando a descrição colada com o perfil real do candidato.
2. Gerar **currículo ATS de 1 página A4** (HTML + PDF) e **Cover Letter** (TXT + HTML + PDF) adaptados à vaga, sem alucinar experiências ou métricas.

---

## 2. Mapa rápido do repositório

| Caminho | Responsabilidade única |
|---|---|
| `src/config.py` | Carrega `.env`, catálogo de providers (`PROVIDER_CATALOG`), `preferences.json`, resolução de modelo/esforço e `ContactInfo`. |
| `src/schemas.py` | Schemas Pydantic v2 de saída estruturada (`AnaliseVaga`, `CurriculoAdaptado`). |
| `src/profile.py` | Valida e lê em tempo real os 3 arquivos `.md` do perfil base (`PERFIL-BASE.md`). |
| `src/prompts.py` | Sanitização da vaga, cálculo de cobertura ATS e prompts das etapas 1 e 2 (com regras anti-alucinação). |
| `src/ai.py` | Camada multi-provider: CLIs locais (`agy`, `codex`, `claude`) e APIs diretas (`gemini_api`, `openai_api`, `anthropic_api`) + cota (`fetch_usage`). |
| `src/db.py` | Índice SQLite local (`outputs/curriculo-match.db`, nativo `sqlite3` em WAL) para listagem rápida, filtros e funil de candidaturas. |
| `src/export.py` | Exportação das candidaturas filtradas em Excel (`.xlsx` estilizado com 2 abas via `openpyxl`) e `.csv` (UTF-8 com BOM). |
| `src/events.py` | Pub/sub leve e thread-safe (`EventHub`) que notifica conexões SSE (`/api/events`) a cada mudança em disco. |
| `src/jobs.py` | Fila assíncrona em memória (`ThreadPoolExecutor`, padrão 2 workers, configurável via `JOB_MAX_WORKERS`) com recuperação de runs órfãos. |
| `src/pdf.py` | Renderização Jinja2 (com cache de `Environment`) de currículo e cover letter + exportação PDF A4 serializada e em baixa prioridade via Chrome/Chromium headless (`pypdf` confere 1 página e ativa modo `compact`). |
| `src/storage.py` | Persistência em `outputs/<run_id>/` (escrita atômica) sincronizada com SQLite (`src/db.py`) + backfill automático e notificação ao `event_hub`. |
| `src/web.py` | Rotas FastAPI: API REST (`/api/runs`, `/api/runs/{id}/application`, `/api/applications/export`, `/api/preferences`, `/api/usage`, `/api/pick-folder`), SSE (`/api/events`), downloads PDF/HTML e serving do build SPA (`frontend/dist`). |
| `frontend/` | SPA em **React + Vite + TypeScript + Tailwind CSS** (`src/App.tsx`, `src/api.ts`, `src/components/*`). |
| `templates/index.html` | Fallback legado SSR (acessível com `?legacy=1` ou caso `frontend/dist` ainda não tenha sido compilado). |
| `templates/resume.html` | Layout A4 do currículo ATS (suporta modo normal e `compact=True`). |
| `templates/cover_letter.html` | Layout A4 da Cover Letter no mesmo estilo visual do currículo. |
| `tests/test_core.py` | Suíte de testes automatizados de backend e API (`pytest` + `FastAPI TestClient`). |
| `tests/e2e_server.py` | Servidor FastAPI isolado (com IA/cota mockadas) usado pelos testes E2E do Playwright. |
| `frontend/e2e/` | Suíte de testes E2E no navegador (`Playwright`) cobrindo os fluxos básicos da SPA + SSE. |

---

## 3. Comandos essenciais

```bash
# Instalar/sincronizar dependências Python e Frontend
uv sync
npm install --prefix frontend

# Build de produção do frontend (servido automaticamente pelo FastAPI em http://127.0.0.1:8000)
npm run build --prefix frontend

# Rodar servidor local de desenvolvimento (backend + frontend com hot reload opcional)
uv run uvicorn src.web:app --reload
npm run dev --prefix frontend   # opcional em modo dev (porta 5173 com proxy para :8000)

# Rodar todos os testes (requer Chrome/Chromium no PATH para os 3 testes de PDF real)
uv run pytest -v

# Rodar testes sem depender de Chrome/Chromium
uv run pytest -v -k "not pdf_generation and not exports_pdf and not folder_preferences"

# Typecheck do frontend TypeScript
npm run typecheck --prefix frontend

# Testes E2E no navegador (requer `npm run build --prefix frontend` atualizado)
npm run test:e2e --prefix frontend
```

---

## 4. Regras e invariantes (NÃO QUEBRAR)

### Segurança e privacidade
1. **Nunca commitar** `.env`, `preferences.json` ou `outputs/`.
2. **Nunca expor chaves de API** em respostas HTTP (`/api/preferences`) ou no HTML renderizado — devolva apenas `configured`, `source` (`"ui" | "env" | "none"`) e `hint` mascarada (`mask_api_key`).
3. Ao gravar chaves de API em `preferences.json`, preserve permissão restrita (`0o600`) e escrita atômica.
4. **Nunca usar dados pessoais reais** do usuário em testes, exemplos ou commits — use fixtures fictícias (ex.: `Alex Silva`, `Acme Tech`).

### IA e Multi-Provider
5. **Isolamento de créditos nos CLIs locais:**
   - Ao invocar `agy`: remova `ANTIGRAVITY_*` e `AGY_*` do ambiente do subprocesso.
   - Ao invocar `codex`: remova `OPENAI_API_KEY` e `OPENAI_BASE_URL` para usar a assinatura local do Codex CLI.
   - Ao invocar `claude`: remova `ANTHROPIC_API_KEY` e `CLAUDECODE`, e **não** passe `--bare` (que quebra o login OAuth da assinatura Claude).
6. **Sem ambiguidade no modelo do `agy`:** `agy_model` armazena e exibe apenas a **família** (ex.: `gemini-4-neon`, via `strip_effort_suffix`). O sufixo `-low` / `-medium` / `-high` é sempre derivado das opções de esforço de cada etapa (`resolve_model_for_effort`).
7. **Schemas estritos:** ao adicionar campos em `src/schemas.py`, garanta compatibilidade com `_strict_openai_schema` (OpenAI API / Codex exigem `additionalProperties: false` e todas as chaves de `properties` em `required`).
8. **Regra anti-alucinação:** dados de contato do cabeçalho vêm exclusivamente do `.env` (`ContactInfo`) e fatos profissionais vêm exclusivamente dos 3 `.md` em `profile_dir`.

### Storage, Concorrência e PDF
9. **Escrita atômica:** toda gravação em `outputs/` ou `preferences.json` deve usar arquivo temporário + `os.replace`.
10. **Proteção de concorrência:** enquanto `run.is_busy` for `True`, rotas de edição, regeração, download de PDF/cover letter e exclusão devem continuar bloqueadas com HTTP `409`.
11. **Currículo sempre em 1 página:** preserve o fallback automático de `build_resume_files()` para `compact=True` quando o PDF exceder 1 página.

### Interface e UX
12. **Auto-save nas Configurações:** o modal `#settings-modal` salva automaticamente ao alterar opções/campos e fecha apenas pelo `×`, clique fora ou `Esc` (sem botões "Salvar" ou "Fechar" no rodapé).
13. **Idioma da UI e mensagens:** toda a interface, mensagens de erro, toasts e documentação do repositório são em **Português do Brasil (PT-BR)**.

---

## 5. Checklist antes de concluir qualquer alteração

1. Rodar `pytest` (e validar JS com `node --check` se alterou `templates/index.html`).
2. Se adicionou rota, variável de ambiente, provider ou mudou a arquitetura, atualizar `.env.example`, `README.md`, `ARCHITECTURE.md` e este `AGENTS.md`.
3. Manter mudanças focadas — cada arquivo em `src/` deve preservar sua responsabilidade única.
4. **Commits:** usar Conventional Commits curtos em português (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`).
