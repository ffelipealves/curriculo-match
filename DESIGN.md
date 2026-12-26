---
name: Currículo Match
description: Oficina sob medida para avaliar aderência de vagas e adaptar currículos ATS sobre papel quente e grafite.
colors:
  paper-ground: "#FBF9F4"
  linen-rail: "#F3EFE6"
  sheet-surface: "#FFFFFF"
  measure-tint: "#F6F2EA"
  measure-track: "#EAE4D7"
  graphite-ink: "#2A2B2E"
  graphite-deep: "#1D1E21"
  slate-muted: "#5A5A66"
  slate-soft: "#6C6C78"
  stone-line: "#E0DACD"
  stone-strong: "#C9C1B2"
  vermilion-needle: "#FE5D26"
  vermilion-action: "#CB3B0B"
  vermilion-hover: "#AE3108"
  vermilion-ink: "#B43409"
  vermilion-soft: "#FFF1EB"
  vermilion-border: "#F5C3B0"
  indigo-bar: "#6E75A8"
  indigo-ink: "#4B5284"
  indigo-soft: "#EEF0F8"
  indigo-border: "#C9CDE3"
  ok-ink: "#1F6E4A"
  ok-soft: "#EAF5EF"
  ok-border: "#B8DEC9"
  warn-ink: "#944F09"
  warn-soft: "#FDF4E6"
  warn-border: "#E8CAA0"
  danger-ink: "#B42B1E"
  danger-soft: "#FDF0EE"
  danger-border: "#F0C0BA"
typography:
  headline:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.65rem"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.08rem"
    fontWeight: 800
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.92rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.82rem"
    fontWeight: 700
    lineHeight: 1.35
  measure:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "0.86rem"
    fontWeight: 700
    lineHeight: 1.2
rounded:
  xs: "4px"
  sm: "7px"
  md: "8px"
  lg: "12px"
  xl: "14px"
  full: "9999px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.vermilion-action}"
    textColor: "{colors.sheet-surface}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "10px 16px"
  button-primary-hover:
    backgroundColor: "{colors.vermilion-hover}"
  button-secondary:
    backgroundColor: "{colors.sheet-surface}"
    textColor: "{colors.graphite-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
  button-danger:
    backgroundColor: "{colors.sheet-surface}"
    textColor: "{colors.danger-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
  tab-active:
    backgroundColor: "{colors.graphite-ink}"
    textColor: "{colors.paper-ground}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
  input-field:
    backgroundColor: "{colors.paper-ground}"
    textColor: "{colors.graphite-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
  sheet-card:
    backgroundColor: "{colors.sheet-surface}"
    textColor: "{colors.graphite-ink}"
    rounded: "{rounded.lg}"
    padding: "24px 28px"
---

# Design System: Currículo Match

## Overview

**Creative North Star: "Sob medida"**

Currículo Match trata a análise de vagas como uma mesa de alfaiataria de precisão: o perfil real do candidato é medido sem exagero contra cada descrição de vaga. Em vez do azul corporativo padrão e dos anéis de progresso genéricos de dashboards SaaS, a interface assenta folhas brancas nítidas sobre papel de molde quente, com uma barra lateral em linho e a fita métrica graduada (0–100 com linha de corte em 75) como assinatura visual única.

A energia da paleta Coolors (`#FBF9F4`, `#FE5D26`, `#2A2B2E`, `#5A5A66`, `#6E75A8`) trabalha com disciplina de modo Operate: neutros quentes carregam 90% da área de leitura, o índigo mensura critérios e cotas, o grafite firma navegação e hierarquia, e o laranja vermelhão marca o ponto exato de corte e a ação principal da tela.

**Key Characteristics:**
- Papel de molde quente e barra lateral em linho substituem cinzas frios de dashboard genérico.
- Fita métrica graduada com réguas visíveis sobre o preenchimento substitui anéis de progresso no score principal e nos 4 critérios.
- Hierarquia contida de ferramenta de trabalho (sem cartões aninhados nem rótulos decorativos acima de títulos).
- Contraste WCAG AA (≥ 4,5:1) garantido em todos os botões, etiquetas e estados ativos.

## Colors

Uma paleta quente e disciplinada ancorada em papel creme, grafite profundo, índigo analítico e agulha vermelhão.

### Primary
- **Vermilion Needle** (`#FE5D26`): Agulha de marcação na fita métrica, foco de teclado, cursor de texto e indicador de progresso ativo.
- **Vermilion Action** (`#CB3B0B`): Fundo dos botões de ação principal com texto branco em contraste AA (`5,01:1`), aprofundando para **Vermilion Hover** (`#AE3108`) no hover.
- **Vermilion Ink** (`#B43409`): Notas de destaque (≥ 80) e links de ação sobre fundos claros.

### Secondary
- **Indigo Bar** (`#6E75A8`): Preenchimento das mini-fitas de critério, barras de cota e cobertura ATS.
- **Indigo Ink** (`#4B5284`): Texto de notas intermediárias, links secundários (`Link e anotações`), e botão ativo da etapa `Aplicada` em contraste AA (`7,57:1`).
- **Indigo Soft** (`#EEF0F8`) / **Indigo Border** (`#C9CDE3`): Fundos e contornos suaves de etiquetas de PDF, processamento ativo e resumo de IA.

### Neutral
- **Paper Ground** (`#FBF9F4`): Fundo principal da área de trabalho.
- **Linen Rail** (`#F3EFE6`): Segunda camada neutra para a barra lateral, bandeja de abas e moldura de preview A4.
- **Sheet Surface** (`#FFFFFF`): Folhas de conteúdo principais, cartões de critério, itens selecionados e modais.
- **Graphite Ink** (`#2A2B2E`): Tipografia principal, aba ativa, navegação selecionada e borda de foco do item selecionado.
- **Slate Muted** (`#5A5A66`): Subtítulos, justificativas e metadados secundários (`6,4:1` sobre `#FBF9F4`).
- **Stone Line** (`#E0DACD`) / **Stone Strong** (`#C9C1B2`): Divisórias sutis entre seções e contornos de controles interativos.

### Semantic
- **Ok Ink / Soft / Border** (`#1F6E4A` / `#EAF5EF` / `#B8DEC9`): Forte aderência, devolutiva positiva, palavras-chave ATS encontradas e status salvo.
- **Warn Ink / Soft / Border** (`#944F09` / `#FDF4E6` / `#E8CAA0`): Aderência média, entrevista, gaps e alertas de configuração pendente.
- **Danger Ink / Soft / Border** (`#B42B1E` / `#FDF0EE` / `#F0C0BA`): Baixa aderência, falhas de processamento, devolutiva negativa e ações de exclusão.

### Named Rules
**The Action-and-Needle Rule.** Reserve o vermelhão vivo (`#FE5D26`) estritamente para a agulha da fita métrica, foco de teclado e progresso; todo texto branco sobre botão vermelhão usa o tom AA `#CB3B0B`.
**The Two-Neutrals Rule.** Separe navegação (`#F3EFE6`) de área de trabalho (`#FBF9F4`) por diferença tonal quente e linha de `1px` em `#E0DACD`, nunca por sombra pesada.

## Typography

**UI Sans & Measurement Mono:** `Schibsted Grotesk` sustenta toda a interface com clareza geométrica e passos de peso nítidos; `JetBrains Mono` entra exclusivamente em escalas, notas numéricas, cronômetros e caminhos de arquivo.

### Hierarchy
- **Headline (`h1`)** (`800`, `1.45rem`–`1.65rem`, line-height `1.2`, tracking `-0.02em`, `text-wrap: balance`): Título da vaga, Nova Análise e Acompanhamento de Candidaturas.
- **Title (`h2`/`h3`)** (`800`, `1.06rem`–`1.15rem`, line-height `1.3`): Títulos de abas, modais e seções internas.
- **Body** (`400`, `0.88rem`–`0.92rem`, line-height `1.55`, medida `65ch`–`72ch`): Resumos de veredito, justificativas de critérios e descrições de vaga.
- **Label** (`700`, `0.76rem`–`0.86rem`, line-height `1.35`): Botões, abas, cabeçalhos de tabela e campos de formulário.
- **Measure (`JetBrains Mono`)** (`700`, `0.7rem`–`2.5rem`, `tabular-nums`): Nota principal (`86/100`), escalas da fita (`0–100`), notas de critério (`92/100`), percentuais de cota e caminhos de pasta.

### Named Rules
**The Real-Measurement Rule.** Use `JetBrains Mono` apenas onde há medição, escala ou caminho de disco; rótulos de interface, botões e frases de status ficam em `Schibsted Grotesk` com `tabular-nums` quando contêm números.

## Layout

Grade estrutural de duas colunas no desktop (`312px` lateral fixa em `lg:sticky lg:h-screen` + área principal centralizada em `max-w-5xl` com padding `20px` a `40px`). Em telas menores que `1024px`, a barra lateral recolhe em um cabeçalho compacto com seletor `Vagas (N)` e atalho de configurações, garantindo que o conteúdo principal abra imediatamente na primeira dobra. Ritmo de espaçamento em múltiplos de `4px` (`gap-5` de `20px` entre folhas principais, `gap-4` de `16px` em grades 2×2 de critérios).

## Elevation & Depth

Camadas tonais planas com micro-elevação funcional: cartões repousam em `#FFFFFF` com borda `1px` `#E0DACD` e sombra mínima (`0 1px 2px rgba(42, 43, 46, 0.04)`). Somente superfícies sobrepostas ganham profundidade pronunciada.

**Shadow Vocabulary:**
- `0 1px 2px rgba(42, 43, 46, 0.04)`: Folhas de conteúdo e cartões de critério sobre `#FBF9F4`.
- `0 12px 32px rgba(42, 43, 46, 0.22)`: Toasts flutuantes de feedback.
- `0 24px 56px rgba(42, 43, 46, 0.22)`: Modais nativos `<dialog>` sobre backdrop `rgba(42, 43, 46, 0.48)` com `backdrop-filter: blur(3px)`.

### Named Rules
**The Flat-Sheet Rule.** Nunca aninhe cartões arredondados dentro de outros cartões; seções internas dentro de uma folha separam-se por divisória horizontal de `1px` em `#E0DACD`, e grades de critérios vivem diretamente sobre o fundo `#FBF9F4`.

## Shapes

Cantos contidos e precisos de ferramenta técnica: `12px` (`rounded-xl`) para folhas principais, bandeja de abas e cartões de critério; `8px` (`rounded-lg`) para botões, inputs e itens da lista lateral; `7px` para a fita métrica principal e `4px` para mini-fitas; `9999px` (`rounded-full`) exclusivamente para pílulas de status e badges numéricos curtos.

## Components

- **HeroMeasureTape (Assinatura):** Fita métrica graduada (`38px` de altura, raio `7px`) com réguas verticais sobrepostas em `::after` a cada `5%` e `25%`, linha de corte destacada em `75%`, preenchimento degradê índigo-vermelhão com agulha direita de `3px` em `#FE5D26` e marcação `75` centralizada exatamente sob o traço de corte.
- **CriterionMeasureCard:** Cartão branco (`#FFFFFF`, borda `#E0DACD`, raio `12px`, padding `20px`) direto sobre `#FBF9F4`, exibindo nome do critério, nota tabular (`JetBrains Mono`), mini-fita graduada (`13px` de altura com réguas a cada `10%`, preenchimento índigo e ponta `#FE5D26`) e justificativa em até `68ch`.
- **Primary Button:** Fundo `#CB3B0B`, texto `#FFFFFF`, raio `8px`, padding `10px 16px`, peso `700`; hover `#AE3108`, foco `2px solid #FE5D26` (`offset 2px`), desabilitado em `#EAE4D7` com texto `#5A5A66`.
- **Secondary & Danger Buttons:** Fundo `#FFFFFF`, borda `#C9C1B2` (ou `#F0C0BA` no danger), texto `#2A2B2E` (ou `#B42B1E`), raio `8px`, padding `8px 14px`; hover em `#F6F2EA` (ou `#FDF0EE`).
- **Tab Tray:** Bandeja em linho `#F3EFE6` (`w-fit` no desktop, rolagem horizontal em linha única no mobile) com borda `#E0DACD`; aba ativa em `#2A2B2E` com texto `#FBF9F4`.
- **Inputs & Selects:** Fundo `#FBF9F4` (ou `#FFFFFF` na lateral), borda `#C9C1B2`, raio `8px`, padding `8px 12px`; foco em borda `#FE5D26` e fundo `#FFFFFF`.
- **Native Dialogs (`<dialog class="app-dialog">`):** Largura `456px` ou `620px`, padding `24px 26px`, raio `14px`, borda `#E0DACD`; o modal de Configurações usa auto-save sem botões de rodapé e ícone Lucide `<Check />` no status.

## Do's and Don'ts

### Do:
- **Do** manter a paleta Coolors (`#FBF9F4`, `#FE5D26`, `#2A2B2E`, `#5A5A66`, `#6E75A8`) como única fonte de cor da SPA, usando `#CB3B0B` e `#4B5284` sempre que houver texto branco ou contraste AA exigido.
- **Do** apresentar o score principal e os 4 critérios com as fitas métricas graduadas (`HeroMeasureTape` e `CriterionMeasureCard`) e numerais tabulares.
- **Do** preservar `<h1>` balanceado (`text-wrap: balance`) em cada visão principal e divisórias `1px` em `#E0DACD` dentro de folhas compostas.
- **Do** manter os templates de PDF/HTML do currículo e da cover letter (`templates/resume.html`, `templates/cover_letter.html`) sóbrios e otimizados para ATS, fora desta estilização.

### Don't:
- **Don't** aninhar cartões arredondados dentro de outro cartão branco (ex.: caixas para o score ou para a faixa de status dentro da folha da vaga).
- **Don't** usar `JetBrains Mono` em frases de status, nomes de botões ou tags de idioma; reserve-a para escalas, notas, timers e caminhos de disco.
- **Don't** usar glifos Unicode (`✓`, `★`) ou emojis no lugar de ícones Lucide.
- **Don't** adicionar botões "Salvar" ou "Fechar" no rodapé do modal de Configurações (auto-save obrigatório).
