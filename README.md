# Currículo Match

Sistema pessoal enxuto para:
1. Colar uma descrição de vaga e calcular um **score detalhado (0–100)** baseado no seu perfil real.
2. Gerar um **currículo ATS de 1 página (HTML + PDF)** e uma **Cover Letter** adaptados para aquela vaga, sem inventar nada fora do seu histórico.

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
uv run uvicorn src.web:app --reload
```

Depois abra **http://127.0.0.1:8000** no navegador.

### Rodar os testes

```bash
uv run pytest -v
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
| `src/jobs.py` | Fila leve em segundo plano (`ThreadPoolExecutor`) que permite enviar várias vagas de uma vez e evita rodar duas operações na mesma vaga. |
| `src/prompts.py` | Sanitização do texto colado, cálculo de cobertura ATS e os 2 prompts do sistema: avaliar a vaga e adaptar o currículo/cover letter sem alucinar. |
| `src/pdf.py` | Renderiza `templates/resume.html` e `templates/cover_letter.html` e exporta para PDF A4 via Chrome headless (auto-ajusta currículo para modo compacto se passar de 1 página). |
| `src/storage.py` | Salva e lista análises (com status/progresso em `meta.json`) em `outputs/` sem precisar de banco de dados. |
| `src/web.py` | App FastAPI com as rotas assíncronas, `/api/status`, `/api/usage`, `/api/preferences` e a interface (`templates/index.html`). |

## Onde ficam os arquivos gerados

Cada vaga analisada cria uma pasta em `outputs/`:
- `vaga.txt` — texto original da vaga
- `analise.json` — score, critérios, pontos fortes e gaps
- `curriculo.json`, `curriculo.html`, `curriculo.pdf` — gerados quando você clica em **"Gerar Currículo"**
- `cover-letter.txt`, `cover-letter.html`, `cover-letter.pdf` — carta de apresentação adaptada
