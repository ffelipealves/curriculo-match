# Currículo Match

Sistema pessoal enxuto para:
1. Colar uma descrição de vaga e calcular um **score detalhado (0–100)** baseado no seu perfil real.
2. Gerar um **currículo ATS de 1 página (HTML + PDF)** adaptado para aquela vaga, sem inventar nada fora do seu histórico.

## Como rodar

```bash
cp .env.example .env   # preencha seus dados de contato e o caminho do currículo base
uv sync
uv run uvicorn src.web:app --reload
```

Depois abra **http://127.0.0.1:8000** no navegador.

## Como o projeto funciona (arquivo por arquivo)

Cada arquivo em `src/` tem **uma única responsabilidade**:

| Arquivo | O que faz |
|---|---|
| `src/config.py` | Lê o `.env` (`PROFILE_DIR`, configs do `agy`) e guarda os dados fixos do cabeçalho. |
| `src/schemas.py` | Define com Pydantic o formato exato das 2 respostas da IA (`AnaliseVaga` e `CurriculoAdaptado`). |
| `src/profile.py` | Lê seus arquivos base (`curriculo/pt-br.md`, `curriculo/en.md`, `experiencias/detalhes-e-metricas.md`) direto da pasta configurada (veja [`PERFIL-BASE.md`](PERFIL-BASE.md)). |
| `src/ai.py` | Chama o `agy` CLI com `--output-format stream-json` e `--json-schema`, reportando progresso ao vivo. **Se um dia quiser trocar por API do Gemini/OpenAI, só muda este arquivo.** |
| `src/jobs.py` | Fila leve em segundo plano (`ThreadPoolExecutor`) que permite enviar várias vagas de uma vez e evita rodar duas operações na mesma vaga. |
| `src/prompts.py` | Sanitização do texto colado + os 2 prompts do sistema: avaliar a vaga e adaptar o currículo sem alucinar. |
| `src/pdf.py` | Renderiza `templates/resume.html` e exporta para PDF A4 via Chrome headless (auto-ajusta para modo compacto se passar de 1 página). |
| `src/storage.py` | Salva e lista análises (com status/progresso em `meta.json`) em `outputs/` sem precisar de banco de dados. |
| `src/web.py` | App FastAPI com as rotas assíncronas, `/api/status` para progresso ao vivo e a tela única (`templates/index.html`). |

## Onde ficam os arquivos gerados

Cada vaga analisada cria uma pasta em `outputs/`:
- `vaga.txt` — texto original da vaga
- `analise.json` — score, critérios, pontos fortes e gaps
- `curriculo.json`, `curriculo.html`, `curriculo.pdf` — gerados quando você clica em **"Gerar Currículo"**
