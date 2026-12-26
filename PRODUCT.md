# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Uso pessoal: uma única pessoa candidata, rodando o app localmente no próprio computador (`http://127.0.0.1:8000`). Trabalha em **sessões de busca de emprego**, colando várias vagas em sequência (PT-BR e EN), deixando a fila processar em segundo plano e depois revisando cada vaga com calma.

## Product Purpose

Avaliar a aderência de uma vaga ao perfil real da pessoa (score 0–100 em 4 critérios, pontos fortes, gaps e palavras-chave ATS) e gerar um currículo ATS de 1 página A4 e uma cover letter adaptados à vaga, **sem inventar experiências ou métricas**. Também acompanha o funil de candidaturas (Salva → Aplicada → Testes → Entrevista → Devolutiva Positiva / Negativa) com exportação para Excel/CSV.

Sucesso = decidir rápido se vale aplicar, sair com um PDF de 1 página pronto e saber em que etapa cada candidatura está.

## Positioning

Ferramenta local e privada: os fatos profissionais vêm exclusivamente dos 3 arquivos `.md` do perfil base e os dados de contato do `.env`. Funciona com o motor de IA que a pessoa já tem (CLIs locais `agy`, `codex`, `claude` usando a própria assinatura, ou APIs diretas com chave própria).

## Operating Context

- Navegador desktop, sessões longas; a barra lateral é o histórico/fila de vagas atualizada ao vivo via SSE.
- A tela mais usada é o **detalhe da vaga** (score, critérios, gaps/ATS, currículo com preview do PDF, cover letter editável, descrição da vaga).
- Saídas reais: PDFs A4 salvos numa pasta configurada, planilha `.xlsx`/`.csv` do funil.

## Capabilities and Constraints

- Fila assíncrona (2 workers); enquanto uma vaga está ocupada, edição/regeração/exclusão ficam bloqueadas (HTTP 409).
- Configurações com auto-save (sem botões Salvar/Fechar; fecha por ×, clique fora ou Esc).
- Toda a interface e mensagens em Português do Brasil.
- **Fora do escopo visual:** os templates do PDF/HTML do currículo e da cover letter (`templates/resume.html`, `templates/cover_letter.html`) permanecem sóbrios e otimizados para ATS.

## Brand Commitments

- Nome: **Currículo Match**. Logo em `static/logo.png`, favicon em `static/favicon.png`.
- Paleta definida pelo usuário (vinculante): `#FBF9F4`, `#FE5D26`, `#2A2B2E`, `#5A5A66`, `#6E75A8` (https://coolors.co/fbf9f4-fe5d26-2a2b2e-5a5a66-6e75a8).

## Evidence on Hand

Sem depoimentos, métricas ou clientes — é uma ferramenta pessoal. Não fabricar números de uso nem claims comerciais. Dados de testes/fixtures devem ser fictícios (ex.: Alex Silva, Acme Tech).

## Product Principles

1. Verdade antes de brilho: nada que o perfil base não comprove.
2. Decisão rápida: o score e o veredito precisam ser lidos em segundos.
3. Fluxo contínuo: colar a próxima vaga nunca espera a anterior terminar.
4. Local e privado: chaves e dados pessoais nunca saem da máquina nem aparecem na interface.

## Accessibility & Inclusion

Contraste AA (texto ≥ 4.5:1), foco de teclado visível, respeito a `prefers-reduced-motion`.
