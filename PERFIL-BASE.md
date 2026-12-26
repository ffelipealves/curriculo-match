# Como Funciona a Pasta de Currículo Base (`profile_dir`)

Este documento explica como o **Currículo Match** lê seus arquivos de perfil para calcular o score das vagas e gerar os PDFs adaptados (currículo de 1 página e cover letter).

---

## 1. Leitura em tempo real

Sempre que você inicia uma **análise de vaga** ou uma **geração de currículo/PDF**, o sistema lê diretamente os arquivos da pasta configurada em `profile_dir` (via `src/profile.py`), concatena todo o conteúdo em um único bloco de contexto e envia para a IA (`agy`) como a **única fonte da verdade**.

- Você **não precisa reiniciar o servidor** após editar seus arquivos `.md` ou trocar a pasta nas configurações — a alteração vale imediatamente para a próxima análise ou geração.
- **Cabeçalho fixo:** nome, e-mail, LinkedIn, GitHub e localização exibidos no topo do PDF vêm das variáveis `CONTACT_*` do seu `.env` (carregadas em `ContactInfo` em `src/config.py`, nunca inventadas nem alteradas pela IA).

---

## 2. Estrutura exigida e mínimo de arquivos

Atualmente, a pasta selecionada precisa conter **exatamente estes 3 arquivos** (todos obrigatórios):

```text
<pasta-do-curriculo-base>/
├── curriculo/
│   ├── pt-br.md                  # Currículo base em Português
│   └── en.md                     # Currículo base em Inglês
└── experiencias/
    └── detalhes-e-metricas.md    # Brag Document com detalhes técnicos e métricas
```

- **Mínimo de arquivos:** 3 arquivos, nesses caminhos exatos.
- **Formato do texto interno:** livre (texto UTF-8). O sistema não faz parser rígido de seções Markdown — ele lê o texto completo e entrega para a IA interpretar.

---

## 3. Configuração na interface e pasta de destino dos PDFs

Na barra lateral, clique no botão de **engrenagem (`Configurações`)** para definir:

1. **Pasta do currículo base (origem):** de onde o sistema lê os 3 arquivos `.md` atualizados.
2. **Pasta padrão para gerar PDFs (destino):** pasta local onde os PDFs gerados (`<Seu-Nome>-Curriculo-<Empresa>-<LANG>.pdf` e `<Seu-Nome>-Cover-Letter-<Empresa>-<LANG>.pdf`) são salvos automaticamente, além do histórico interno em `outputs/`.

### Modal automático na hora da geração
- Caso a **pasta destino dos PDFs** ainda não esteja configurada — ou a **pasta do currículo base** esteja inválida/incompleta — ao clicar para gerar ou regerar o currículo/PDF, o sistema abre automaticamente um **modal** pedindo para escolher as pastas padrão antes de prosseguir.
- Depois de salvar no modal, as preferências ficam persistidas em `preferences.json` e a geração continua automaticamente.

---

## 4. O que acontece se faltar arquivo ou informação?

### Se faltar qualquer um dos 3 arquivos
- **Ao configurar na engrenagem ou no modal:** o salvamento é bloqueado com uma mensagem listando exatamente quais arquivos estão ausentes.
- **Se algum arquivo for apagado/movido depois:** a análise ou geração falha com `FileNotFoundError` e a vaga aparece com status **Erro** na barra lateral indicando os arquivos não encontrados.

### Se os 3 arquivos existirem, mas faltarem informações no conteúdo
- **Skill, projeto ou métrica ausente:** o prompt em `src/prompts.py` impõe uma **regra anti-alucinação** estrita — a IA não pode inventar empresas, cargos, datas, projetos, métricas ou tecnologias que não constem nos `.md`. O que não estiver escrito entra como **gap** na análise e fica fora do currículo gerado.
- **Seções obrigatórias vs. opcionais no schema (`src/schemas.py`):**
  - **Opcional:** `certificacoes` (pode ficar vazia sem problema).
  - **Obrigatórias para gerar o PDF:**
    - `habilidades`: exatamente **4 grupos** (2 a 12 itens por grupo)
    - `experiencias`: mínimo **1 experiência** (2 a 4 bullets cada)
    - `formacao`: mínimo **1 item**
    - `idiomas`: mínimo **1 item**
  - Se o conteúdo base estiver vazio ou incompleto a ponto de não fornecer esses dados mínimos, a validação do JSON (Pydantic) pode falhar ou a IA pode acabar preenchendo valores genéricos para atender ao schema.

---

## 5. Boas práticas

- Mantenha `experiencias/detalhes-e-metricas.md` bem rico (contexto, arquitetura, resultados e números reais): é de lá que a IA puxa detalhes extras para adaptar os bullets a cada vaga.
- Mantenha `curriculo/pt-br.md` e `curriculo/en.md` sincronizados para garantir consistência tanto em vagas em português quanto em inglês.
