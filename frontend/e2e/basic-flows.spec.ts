import { expect, test } from '@playwright/test';

const LONG_VAGA_STRONG =
  'Desenvolvedor Full Stack Python & React\n' +
  'Buscamos profissional com experiência em Python (FastAPI), React, TypeScript, PostgreSQL, ' +
  'Docker, AWS e testes automatizados para evoluir plataformas SaaS de alto impacto.';

const LONG_VAGA_LOW =
  'Engenheiro COBOL Mainframe LowFit\n' +
  'Atuação em sistemas bancários legados com COBOL, JCL, Mainframe z/OS, rotinas batch ' +
  'e integração com bancos relacionais em ambiente corporativo.';

test.describe.serial('Currículo Match — Fluxos básicos E2E', () => {
  test('1. Nova análise de vaga, validação de caracteres mínimos e atualização via SSE', async ({
    page,
  }) => {
    await page.goto('/');

    await expect(page.getByRole('heading', { name: 'Nova Análise de Vaga' })).toBeVisible();
    await expect(page.getByText('Cole sua primeira vaga ao lado')).toBeVisible();

    const submitBtn = page.getByRole('button', { name: 'Analisar Vaga' });
    await expect(submitBtn).toBeDisabled();

    // Texto curto mantém botão bloqueado
    const textarea = page.getByLabel('Descrição da vaga');
    await textarea.fill('Texto curto demais');
    await expect(page.getByText(/18 \/ 100 caracteres mínimos/)).toBeVisible();
    await expect(submitBtn).toBeDisabled();

    // Preenche empresa e descrição válida
    await page.getByLabel('Nome da empresa').fill('Nubank');
    await textarea.fill(LONG_VAGA_STRONG);
    await expect(page.getByText(/pronto para analisar/)).toBeVisible();
    await expect(submitBtn).toBeEnabled();

    await submitBtn.click();

    // SSE atualiza a barra lateral até concluir com score 86 e toast
    const sidebar = page.getByLabel('Histórico de vagas');
    const nubankItem = sidebar.locator('a', { hasText: 'Nubank' });
    await expect(nubankItem).toBeVisible();
    await expect(nubankItem).toContainText('86');
    await expect(page.getByRole('status')).toContainText('Análise concluída: Nubank (86/100)');

    // Abre detalhe da vaga clicando na sidebar
    await nubankItem.click();
    await expect(page).toHaveURL(/\/runs\//);
    await expect(
      page.getByRole('heading', { name: 'Desenvolvedor Full Stack Python & React' })
    ).toBeVisible();
    await expect(page.getByText('Forte aderência')).toBeVisible();
    await expect(page.getByLabel('Score 86 de 100')).toBeVisible();
    await expect(page.getByText('Stack Técnica')).toBeVisible();
  });

  test('2. Filtros da barra lateral (busca por texto e filtro >= 75)', async ({ page }) => {
    await page.goto('/');

    // Envia segunda vaga com score médio (58)
    await page.getByLabel('Nome da empresa').fill('LowFit Corp');
    await page.getByLabel('Descrição da vaga').fill(LONG_VAGA_LOW);
    await page.getByRole('button', { name: 'Analisar Vaga' }).click();

    const sidebar = page.getByLabel('Histórico de vagas');
    const lowFitItem = sidebar.locator('a', { hasText: 'LowFit Corp' });
    const nubankItem = sidebar.locator('a', { hasText: 'Nubank' });

    await expect(lowFitItem).toContainText('58');
    await expect(nubankItem).toContainText('86');

    // Filtro >= 75 oculta LowFit Corp (58) e mantém Nubank (86)
    const strongBtn = page.getByRole('button', { name: '≥ 75' });
    await strongBtn.click();
    await expect(strongBtn).toHaveAttribute('aria-pressed', 'true');
    await expect(nubankItem).toBeVisible();
    await expect(lowFitItem).toBeHidden();

    // Desativa >= 75 e testa busca textual
    await strongBtn.click();
    await expect(lowFitItem).toBeVisible();

    const searchInput = page.getByLabel('Filtrar vagas por empresa ou cargo');
    await searchInput.fill('COBOL');
    await expect(lowFitItem).toBeVisible();
    await expect(nubankItem).toBeHidden();

    await searchInput.fill('nao-existe-xyz');
    await expect(page.getByText('Nenhuma vaga encontrada com esse filtro.')).toBeVisible();

    await searchInput.fill('');
    await expect(nubankItem).toBeVisible();
  });

  test('3. Configurações com auto-save (multi-provider, modelo agy sem ambiguidade e chave mascarada)', async ({
    page,
  }) => {
    await page.goto('/');

    // Cota mockada do agy aparece na sidebar
    const sidebar = page.getByLabel('Histórico de vagas');
    await expect(sidebar.getByText('Cota Gemini')).toBeVisible();
    await expect(sidebar.getByText('72%')).toBeVisible();

    await page.getByRole('button', { name: /Configurações/ }).click();
    const dialog = page.getByRole('dialog', { name: 'Configurações' });
    await expect(dialog).toBeVisible();

    // Garante que NÃO existem botões de Salvar nem Fechar no rodapé
    await expect(dialog.getByRole('button', { name: /Salvar/ })).toHaveCount(0);
    await expect(dialog.getByRole('button', { name: /^Fechar$/ })).toHaveCount(0);

    // Família do modelo agy normalizada (sem -medium)
    const agyModelInput = dialog.locator('#settings-agy-model');
    await expect(agyModelInput).toHaveValue('gemini-4-neon');

    // Altera esforço Score -> High e Currículo -> Low (auto-save imediato)
    const scoreHighBtn = dialog.getByRole('radio', { name: /High Mais profundo/ });
    const tailorLowBtn = dialog.getByRole('radio', { name: /Low Mais rápido/ }).nth(1);
    await scoreHighBtn.click();
    await expect(dialog.getByText('Salvo automaticamente')).toBeVisible();
    await expect(dialog.getByText('gemini-4-neon-high')).toBeVisible();

    await tailorLowBtn.click();
    await expect(dialog.getByText('gemini-4-neon-low')).toBeVisible();
    await expect(page.getByRole('button', { name: /agy · High \/ Low/ })).toBeVisible();

    // Troca para Codex CLI (auto-save imediato)
    await dialog.getByRole('radio', { name: /codex/i }).click();
    await expect(dialog.getByText('Salvo automaticamente')).toBeVisible();
    await expect(page.getByText('IA ativa: codex')).toBeVisible();

    // Seleciona Gemini API sem chave -> avisa e foca campo; colar chave salva mascarada
    await dialog.getByRole('radio', { name: /Gemini API/i }).click();
    await expect(dialog.getByText(/Cole a chave de API abaixo/)).toBeVisible();

    const secretKey = 'AIzaSyE2ETestKey999988887777';
    const keyInput = dialog.locator('#settings-gemini_api-key');
    await keyInput.fill(secretKey);
    await keyInput.blur();

    await expect(dialog.getByText('Salva na UI (AIza…7777)')).toBeVisible();
    await expect(keyInput).toHaveValue('');
    // Garante que a chave pura não aparece no DOM
    await expect(page.locator('body')).not.toContainText(secretKey);

    // Volta para agy e fecha no botão X
    await dialog.getByRole('radio', { name: /^agy/i }).click();
    await expect(dialog.getByText('Salvo automaticamente')).toBeVisible();
    await dialog.getByRole('button', { name: 'Fechar configurações' }).click();
    await expect(dialog).toBeHidden();

    // Recarrega a página e confirma persistência das configurações
    await page.reload();
    await expect(page.getByRole('button', { name: /agy · High \/ Low/ })).toBeVisible();
  });

  test('4. Modal automático de pasta de PDF, geração de currículo, abas ATS/Preview/Cover/Vaga', async ({
    page,
  }) => {
    await page.goto('/');

    const sidebar = page.getByLabel('Histórico de vagas');
    await sidebar.locator('a', { hasText: 'Nubank' }).click();
    await expect(page).toHaveURL(/\/runs\//);

    // Como pasta de PDFs ainda não foi configurada, clicar em Gerar abre o modal automático
    await page.getByRole('button', { name: 'Gerar Currículo + Cover Letter' }).click();

    const folderDialog = page.getByRole('dialog', {
      name: 'Escolher pasta padrão para gerar PDFs',
    });
    await expect(folderDialog).toBeVisible();

    const pdfDir = `/tmp/curriculo-match-e2e-pdfs-${Date.now()}`;
    await folderDialog.locator('#setup-pdf-dir').fill(pdfDir);
    await folderDialog.getByRole('button', { name: 'Salvar e continuar' }).click();
    await expect(folderDialog).toBeHidden();

    // Aguarda geração concluir via SSE e exibir preview na aba Currículo & PDF
    await expect(page.getByText('Currículo Adaptado (PT-BR)')).toBeVisible();
    await expect(page.getByText('PDF salvo na pasta padrão:')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Baixar PDF' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Abrir HTML' })).toBeVisible();

    const previewFrame = page.frameLocator('iframe[title="Preview do currículo adaptado"]');
    await expect(previewFrame.getByText('Alex Silva')).toBeVisible();

    // Aba Pontos Fortes & Gaps + cobertura ATS 100%
    await page.getByRole('tab', { name: /Pontos Fortes & Gaps/ }).click();
    await expect(page.getByText('7/7 no currículo (100%)')).toBeVisible();

    // Aba Cover Letter + edição + download PDF
    await page.getByRole('tab', { name: /Cover Letter/ }).click();
    await expect(page.getByText(/Candidatura: Desenvolvedor Full Stack/)).toBeVisible();

    const coverTextarea = page.getByLabel('Texto da Cover Letter');
    await coverTextarea.fill('Olá time da Nubank!\n\nCover letter ajustada no teste E2E.\n\nAlex Silva');

    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'Gerar PDF' }).click(),
    ]);
    expect(download.suggestedFilename()).toContain('Cover-Letter-Nubank-PT-BR.pdf');

    // Aba Descrição da Vaga + detecção de alteração não salva + reanálise
    await page.getByRole('tab', { name: 'Descrição da Vaga' }).click();
    const jobTextarea = page.getByLabel('Descrição da vaga');
    await jobTextarea.fill(`${LONG_VAGA_STRONG}\nDescrição reanalisada com foco em escala e cloud.`);
    await expect(page.getByText('Alterações não salvas')).toBeVisible();

    await page.getByRole('button', { name: 'Salvar e Reanalisar Score' }).click();
    await expect(page.getByLabel('Score 92 de 100')).toBeVisible();
  });

  test('5. Exclusão de vaga com modal de confirmação', async ({ page }) => {
    await page.goto('/');

    const sidebar = page.getByLabel('Histórico de vagas');
    const lowFitItem = sidebar.locator('a', { hasText: 'LowFit Corp' });
    await expect(lowFitItem).toBeVisible();
    await lowFitItem.click();

    await page.getByRole('button', { name: 'Excluir' }).click();
    const deleteDialog = page.getByRole('dialog', { name: 'Excluir análise?' });
    await expect(deleteDialog).toBeVisible();

    await deleteDialog.getByRole('button', { name: 'Excluir vaga' }).click();
    await expect(deleteDialog).toBeHidden();

    // Volta para a home e remove da sidebar
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole('heading', { name: 'Nova Análise de Vaga' })).toBeVisible();
    await expect(lowFitItem).toHaveCount(0);
  });

  test('6. Funil de candidaturas (tags na vaga, aba Candidaturas e exportação Excel/CSV)', async ({
    page,
  }) => {
    await page.goto('/');

    const sidebar = page.getByLabel('Histórico de vagas');
    const nubankItem = sidebar.locator('a', { hasText: 'Nubank' });
    await nubankItem.click();
    await expect(page).toHaveURL(/\/runs\//);

    // Marca a vaga como Aplicada direto no card da vaga
    const statusGroup = page.getByRole('group', { name: 'Status da candidatura' });
    await statusGroup.getByRole('button', { name: 'Aplicada' }).click();
    await expect(statusGroup.getByRole('button', { name: 'Aplicada' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    await expect(page.getByText(/Aplicada em/)).toBeVisible();
    await expect(nubankItem).toContainText('Aplicada');

    // Abre Link e anotações e salva
    await page.getByRole('button', { name: /Link e anotações/ }).click();
    await page.getByLabel('Link da vaga (opcional)').fill('https://example.com/vagas/nubank');
    const notesInput = page.getByLabel(/Anotações/);
    await notesInput.fill('Conversa inicial agendada');
    await notesInput.blur();
    await expect(page.getByRole('status')).toContainText('Link e anotações salvos.');

    // Navega para a aba Candidaturas pela sidebar
    await page.getByRole('link', { name: /Candidaturas/ }).click();
    await expect(page).toHaveURL(/\/candidaturas$/);
    await expect(
      page.getByRole('heading', { name: 'Acompanhamento de Candidaturas' })
    ).toBeVisible();
    await expect(page.getByText('Conversa inicial agendada')).toBeVisible();

    // Troca etapa inline na tabela (Aplicada -> Entrevista)
    const statusSelect = page.getByLabel('Status de Nubank');
    await statusSelect.selectOption('entrevista');
    await expect(nubankItem).toContainText('Entrevista');

    // Recarrega /candidaturas diretamente e confirma persistência via SQLite
    await page.reload();
    await expect(page.getByLabel('Status de Nubank')).toHaveValue('entrevista');

    // Exporta planilha Excel (.xlsx)
    const [xlsxDownload] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('link', { name: 'Exportar Excel (.xlsx)' }).click(),
    ]);
    expect(xlsxDownload.suggestedFilename()).toMatch(/^curriculo-match-candidaturas-\d{4}-\d{2}-\d{2}\.xlsx$/);
  });

  test('7. Sidebar atualiza sem F5 mesmo quando SSE falha (nova análise e troca de status)', async ({
    page,
  }) => {
    // Bloqueia /api/events para simular SSE indisponível ou desconectado
    await page.route('**/api/events', (route) => route.abort());

    await page.goto('/');
    await page.getByLabel('Nome da empresa').fill('NoSSE Tech');
    await page.getByLabel('Descrição da vaga').fill(LONG_VAGA_STRONG);
    await page.getByRole('button', { name: 'Analisar Vaga' }).click();

    // Mesmo sem SSE, o fallback de polling atualiza a sidebar até o score 86 aparecer
    const sidebar = page.getByLabel('Histórico de vagas');
    const item = sidebar.locator('a', { hasText: 'NoSSE Tech' });
    await expect(item).toBeVisible();
    await expect(item).toContainText('86', { timeout: 10000 });

    // Abre a vaga e muda o status da candidatura: sidebar deve refletir na hora sem F5
    await item.click();
    await expect(page).toHaveURL(/\/runs\//);
    const statusGroup = page.getByRole('group', { name: 'Status da candidatura' });
    await statusGroup.getByRole('button', { name: 'Testes' }).click();
    await expect(item).toContainText('Testes');
  });
});
