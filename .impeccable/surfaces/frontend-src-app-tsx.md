---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: ["frontend/src/components/RunDetailView.tsx","frontend/src/components/Sidebar.tsx","frontend/src/components/ApplicationsView.tsx","frontend/src/components/NewAnalysisView.tsx"]
---

# Surface Brief — Currículo Match SPA

- **Scope:** Toda a interface SPA React (`frontend/src/*`, `frontend/index.html`) — Sidebar, Nova Análise, Detalhe da Vaga (tela principal), Acompanhamento de Candidaturas e modais de Configurações, Pastas e Exclusão. Templates PDF/HTML ATS (`templates/resume.html`, `templates/cover_letter.html`) permanecem fora do escopo.
- **Mode:** operate
- **Audience:** Pessoa candidata rodando o app localmente em sessões intensas de busca de emprego.
- **Job:** Avaliar aderência de vagas rapidamente, decidir se aplica, gerar currículo ATS 1 página + cover letter e gerir o funil de candidaturas.
- **Constraints:** Paleta vinculante Coolors `#FBF9F4`, `#FE5D26`, `#2A2B2E`, `#5A5A66`, `#6E75A8`; PT-BR; auto-save no modal de Configurações sem botões Salvar/Fechar; bloqueio HTTP 409 enquanto `is_busy`; preservar rótulos acessíveis e cobertura E2E Playwright.

## Direction contract

- **THESIS:** Medir a aderência de cada vaga sob medida como numa oficina de alfaiataria — substituindo o anel de progresso genérico de SaaS azul por uma fita métrica graduada (0–100 com linha de corte em 75) e marcadores precisos em laranja `#FE5D26`.
- **OWN-WORLD:** Papel de molde `#FBF9F4`, barra lateral em linho `#F3EFE6`, cartões brancos nítidos `#FFFFFF` com bordas pedra `#E0DACD`, tinta grafite `#2A2B2E`, texto secundário `#5A5A66`, preenchimentos analíticos em índigo `#6E75A8`, e marcador/ação principal em laranja `#FE5D26` (com tom AA para texto). Tipografia `Schibsted Grotesk` + `JetBrains Mono` apenas para escalas, notas e caminhos.
- **STORY:** Ao abrir uma vaga, o usuário lê cargo, empresa, nota e posição na fita métrica em menos de dois segundos, confere os quatro critérios nas mini-réguas, atualiza a etapa do funil em um clique e gera/baixa o currículo PDF sem sair do fluxo.
- **FIRST VIEWPORT:** Grade fixa de duas colunas (`312px` lateral linho + área principal sobre `#FBF9F4`). No topo da área principal: folha da vaga com título, empresa, nota tabular e fita métrica 0–100 (corte 75), resumo, faixa de status do funil e barra de ações com CTA laranja; abaixo, abas em pílula escura e grade 2×2 dos critérios com mini-fitas graduadas.
- **FORM:** Sob medida (IMPECCABLE’S PICK — 1º da lista fundamentada; escolhido pelo usuário na página de decisão), `seed:49b5880c25db7216`.
- **FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
