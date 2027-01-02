# Currículo Match

Sistema pessoal enxuto para:
1. Colar uma descrição de vaga e calcular um **score detalhado (0–100)** baseado no seu perfil real.
2. Gerar um **currículo ATS de 1 página (HTML + PDF)** e uma **Cover Letter** adaptados para aquela vaga, sem inventar nada fora do seu histórico.
3. Acompanhar o **funil de candidaturas** (*Salva → Aplicada → Testes → Entrevista → Devolutiva Positiva / Negativa*) com índice SQLite local e **exportação para Excel (`.xlsx`) / CSV**.

## Providers de IA suportados

Você pode alternar o motor de IA a qualquer momento pela engrenagem (**Configurações**) na interface ou via `.env`:

- **CLIs locais (aproveitando os créditos da sua conta/assinatura):**
  - `agy` — Antigravity CLI (com monitoramento de cota ao vivo na barra lateral)
  - `codex` — OpenAI Codex CLI (`codex exec`)
  - `claude` — Claude Code CLI (`claude -p`)
- **APIs diretas (com sua chave de API):**
  - `gemini_api` — Google Gemini API
  - `openai_api` — OpenAI API ou endpoints compatíveis (OpenRouter, DeepSeek, Ollama local via `Base URL`)
  - `anthropic_api` — Anthropic API (Claude)

> Nos modos CLI (`codex` e `claude`), o app remove automaticamente chaves de API do ambiente do subprocesso para garantir que sejam usados os créditos da sua assinatura autenticada localmente.

## Como rodar

```bash
cp .env.example .env   # preencha seus dados de contato e o caminho do currículo base
uv sync
npm install --prefix frontend && npm run build --prefix frontend
uv run uvicorn src.web:app
```

Depois abra **http://127.0.0.1:8000** no navegador.

> **Modo desenvolvimento (hot reload):** use `uv run uvicorn src.web:app --reload` no backend e `npm run dev --prefix frontend` em outro terminal (acessando `http://127.0.0.1:5173`, já configurado com proxy para `:8000`). No uso diário, rodar sem `--reload` economiza CPU/memória; você também pode definir `JOB_MAX_WORKERS=1` no `.env` para limitar a fila a 1 vaga por vez.

### Rodar os testes

```bash
# Testes unitários e de API (Python)
uv run pytest -v

# Testes E2E completos no navegador (Playwright + servidor isolado)
npm run test:e2e --prefix frontend
```

## Documentação do repositório

- [`PERFIL-BASE.md`](PERFIL-BASE.md) — estrutura exigida dos arquivos `.md` do seu currículo base e pastas de PDFs.
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — arquitetura técnica, fluxo de dados, rotas e roadmap de melhorias.
- [`AGENTS.md`](AGENTS.md) (e [`CLAUDE.md`](CLAUDE.md)) — guia de desenvolvimento, invariantes e comandos para agentes de código (`agy`, `codex`, `claude`).

## Como o projeto funciona (arquivo por arquivo)

Cada arquivo em `src/` tem **uma única responsabilidade**:

| Arquivo | O que faz |
|---|---|
| `src/config.py` | Lê o `.env`, gerencia `preferences.json` (provider ativo, modelos, esforço, chaves opcionais e pastas) e guarda os dados fixos do cabeçalho. |
| `src/schemas.py` | Define com Pydantic o formato exato das 2 respostas da IA (`AnaliseVaga` e `CurriculoAdaptado`). |
| `src/profile.py` | Lê seus arquivos base (`curriculo/pt-br.md`, `curriculo/en.md`, `experiencias/detalhes-e-metricas.md`) direto da pasta configurada (veja [`PERFIL-BASE.md`](PERFIL-BASE.md)). |
| `src/ai.py` | Camada multi-provider de IA: CLIs locais (`agy`, `codex`, `claude`) e APIs diretas (Gemini, OpenAI/compatível e Anthropic) com structured output e progresso ao vivo. |
| `src/db.py` | Índice SQLite local (`outputs/curriculo-match.db`) sincronizado com `outputs/` para listagem rápida, filtros e funil de candidaturas. |
| `src/export.py` | Gera planilha Excel (`.xlsx` com aba de candidaturas + resumo do funil) e `.csv` das vagas filtradas. |
| `src/events.py` | Pub/sub thread-safe para empurrar atualizações em tempo real via Server-Sent Events (`/api/events`). |
| `src/jobs.py` | Fila leve em segundo plano (`ThreadPoolExecutor`) que permite enviar várias vagas de uma vez e evita rodar duas operações na mesma vaga. |
| `src/prompts.py` | Sanitização do texto colado, cálculo de cobertura ATS e os 2 prompts do sistema: avaliar a vaga e adaptar o currículo/cover letter sem alucinar. |
| `src/pdf.py` | Renderiza `templates/resume.html` e `templates/cover_letter.html` e exporta para PDF A4 via Chrome headless (auto-ajusta currículo para modo compacto se passar de 1 página). |
| `src/storage.py` | Salva e lista análises em `outputs/` com escrita atômica e sincronização automática com SQLite. |
| `src/web.py` | App FastAPI com API REST (`/api/runs`, `/api/runs/{id}/application`, `/api/applications/export`, `/api/preferences`, `/api/usage`), SSE (`/api/events`), downloads de PDF e serving do frontend React. |
| `frontend/` | Interface SPA em **React + Vite + TypeScript + Tailwind CSS** com aba **Candidaturas**, auto-save e progresso ao vivo via SSE. |

## Onde ficam os arquivos gerados

Cada vaga analisada cria uma pasta em `outputs/`:
- `vaga.txt` — texto original da vaga
- `analise.json` — score, critérios, pontos fortes e gaps
- `curriculo.json`, `curriculo.html`, `curriculo.pdf` — gerados quando você clica em **"Gerar Currículo"**
- `cover-letter.txt`, `cover-letter.html`, `cover-letter.pdf` — carta de apresentação adaptada
