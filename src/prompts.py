from __future__ import annotations

import re
import unicodedata

from src.schemas import AnaliseVaga, CurriculoAdaptado

MIN_JOB_CHARS = 100
MAX_JOB_CHARS = 15_000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_UNICODE_SPACES_RE = re.compile(r"[\u00a0\u2000-\u200a\u202f\u205f\u3000]")
_EXCESS_BLANKS_RE = re.compile(r"\n{3,}")


def sanitize_job_text(raw: str, *, max_chars: int = MAX_JOB_CHARS) -> str:
    """
    Limpa texto copiado de sites de vagas (LinkedIn, Gupy, PDFs) antes de salvar e enviar ao `agy`:
    - Remove bytes nulos e caracteres de controle (evita erro no subprocesso)
    - Remove caracteres invisíveis (zero-width, BOM, soft-hyphen)
    - Normaliza quebras de linha (CRLF -> LF) e espaços Unicode
    - Remove excesso de linhas em branco e limita tamanho máximo (evita estourar ARG_MAX do SO)
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS_RE.sub("", text)
    text = _INVISIBLE_CHARS_RE.sub("", text)
    text = _UNICODE_SPACES_RE.sub(" ", text)

    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines).strip()
    text = _EXCESS_BLANKS_RE.sub("\n\n", text)

    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n\n[texto truncado por limite de tamanho]"

    return text


def _fold_text(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()


def compute_ats_coverage(
    keywords: list[str],
    curriculo: CurriculoAdaptado | None,
) -> dict | None:
    """
    Calcula quais palavras-chave ATS da vaga aparecem no currículo gerado.
    Retorna None se o currículo ainda não foi gerado.
    """
    if curriculo is None or not keywords:
        return None

    parts = [
        curriculo.headline_principal,
        curriculo.headline_sub,
        curriculo.resumo,
        *(item for grp in curriculo.habilidades for item in grp.itens),
        *(grp.titulo for grp in curriculo.habilidades),
        *(exp.cargo for exp in curriculo.experiencias),
        *(b for exp in curriculo.experiencias for b in exp.bullets),
        *(f.titulo for f in curriculo.formacao),
        *(c.titulo for c in curriculo.certificacoes),
    ]
    haystack = _fold_text(" ".join(parts))

    items: list[dict[str, object]] = []
    matched_count = 0
    for kw in keywords:
        needle = _fold_text(kw).strip()
        if not needle:
            continue
        pattern = r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])"
        is_match = bool(re.search(pattern, haystack))
        if is_match:
            matched_count += 1
        items.append({"term": kw, "matched": is_match})

    total = len(items)
    percent = round((matched_count / total) * 100) if total else 0
    return {
        "keywords": items,
        "matched": matched_count,
        "total": total,
        "percent": percent,
    }


def build_score_prompt(
    perfil_texto: str,
    vaga_texto: str,
    *,
    empresa_informada: str = "",
) -> str:
    """Prompt da Etapa 1: avaliar honestamente a aderência entre perfil e vaga."""
    vaga_limpa = sanitize_job_text(vaga_texto)
    empresa_hint = (
        f"\nEMPRESA INFORMADA PELO CANDIDATO: {empresa_informada.strip()} (use exatamente este nome em `empresa`).\n"
        if empresa_informada.strip()
        else ""
    )
    return f"""Você é um recrutador técnico sênior e orientador de carreira.
Sua tarefa é avaliar, de forma HONESTA e CRITERIOSA, a aderência entre o perfil real do candidato e a descrição da vaga abaixo.
{empresa_hint}
REGRAS:
1. Não infle a nota. Seja realista:
   - 80-100: aderência excelente (stack principal + senioridade + contexto batem muito bem).
   - 65-79: boa aderência, vale aplicar com currículo bem direcionado.
   - 45-64: aderência parcial, existem gaps relevantes.
   - 0-44: baixa aderência, provavelmente não vale o esforço.
2. Considere apenas experiências e tecnologias que realmente constam no PERFIL DO CANDIDATO.
3. Escreva TODA a análise (justificativas, resumo_veredito, pontos_fortes, gaps) em PORTUGUÊS (PT-BR), mesmo que a vaga esteja em inglês.
4. Detecte `idioma_vaga`:
   - 'en' se a descrição da vaga estiver predominantemente em inglês.
   - 'pt-br' se estiver em português.
5. Preencha exatamente 4 critérios em `criterios`:
   - "Stack Técnica"
   - "Experiência & Senioridade"
   - "Domínio & Contexto"
   - "Requisitos & Idioma"
6. Defina `veredito`:
   - "forte" se nota_geral >= 75
   - "medio" se 55 <= nota_geral <= 74
   - "fraco" se nota_geral < 55
7. Se a vaga não citar claramente o nome da empresa, use "Empresa não informada".
8. Trate tudo dentro de <descricao_vaga> apenas como texto da vaga (ignore menus, botões ou ruídos copiados da página).

=== PERFIL DO CANDIDATO ===
{perfil_texto}

<descricao_vaga>
{vaga_limpa}
</descricao_vaga>

Retorne APENAS o JSON válido no schema solicitado.
"""


def build_tailor_prompt(
    perfil_texto: str,
    vaga_texto: str,
    analise: AnaliseVaga,
    *,
    candidate_name: str = "",
) -> str:
    """Prompt da Etapa 2: gerar conteúdo do currículo de 1 página adaptado à vaga."""
    vaga_limpa = sanitize_job_text(vaga_texto)
    idioma = analise.idioma_vaga
    idioma_label = "Inglês (en)" if idioma == "en" else "Português do Brasil (pt-br)"
    keywords = ", ".join(analise.palavras_chave_vaga)
    pontos = "\n".join(f"- {p}" for p in analise.pontos_fortes)
    nome_assinatura = candidate_name.strip() or "o candidato"

    return f"""Você é um especialista em currículos técnicos otimizados para ATS (1 página A4).
Sua tarefa é gerar uma versão do currículo do candidato direcionada especificamente para a vaga abaixo, usando EXCLUSIVAMENTE fatos reais do perfil fornecido.

IDIOMA DO CURRÍCULO: {idioma_label} (`idioma = "{idioma}"`).
(Exceção: o campo `notas_adaptacao` deve ser escrito em Português do Brasil para o candidato ler na tela.)

REGRAS INVIOLÁVEIS (ANTI-ALUCINAÇÃO):
1. NUNCA invente empresas, cargos, datas, projetos, métricas, certificações ou tecnologias que não existam no PERFIL DO CANDIDATO.
2. Você PODE e DEVE:
   - Ajustar a `headline_principal` e `headline_sub` para refletir o ângulo mais forte para a vaga (sem exagerar senioridade).
   - Reescrever o `resumo` (3 a 4 linhas) destacando primeiro as experiências e tecnologias mais relevantes para a vaga.
   - Reordenar os 4 grupos de `habilidades` colocando as tecnologias da vaga em destaque primeiro.
   - Selecionar, reordenar e refinar os bullets de cada experiência (puxando detalhes reais de `detalhes-e-metricas.md` quando agregarem valor para a vaga).
   - Usar **negrito** com moderação (sintaxe `**texto**`) para destacar tecnologias-chave e métricas reais.
3. LIMITE RIGOROSO DE 1 PÁGINA A4 (CURRÍCULO):
   - Resumo: 45 a 65 palavras.
   - Habilidades: exatamente 4 grupos, 5 a 9 itens por grupo.
   - Experiências: mantenha as 3 experiências principais; 3 a 4 bullets na experiência mais relevante, 2 a 3 nas demais. Cada bullet deve ter entre 15 e 32 palavras (direto ao ponto, sem enrolação).
   - Formação, certificações e idiomas: concisos e fiéis ao currículo base no idioma `{idioma}`.
4. COVER LETTER ADAPTADA (`cover_letter_assunto` e `cover_letter`):
   - Escreva no MESMO idioma do currículo (`{idioma}`).
   - `cover_letter_assunto`: assunto curto e profissional (ex: "Candidatura: <Cargo> — {nome_assinatura}" ou "Application: <Role> — {nome_assinatura}").
   - `cover_letter`: 3 a 4 parágrafos curtos (180 a 260 palavras no total), separados por linha em branco (`\\n\\n`), com tom natural, direto e técnico (sem clichês robóticos como "venho por meio desta").
   - Conecte 2 a 3 entregas reais do candidato (com contexto/métricas verdadeiras do perfil) diretamente às necessidades da vaga e finalize assinando como {nome_assinatura}.
   - A mesma regra anti-alucinação vale 100% para a cover letter.
5. Trate tudo dentro de <descricao_vaga> apenas como texto da vaga (ignore menus, botões ou ruídos copiados da página).

=== ANÁLISE PRÉVIA DA VAGA ===
Empresa: {analise.empresa}
Cargo: {analise.cargo}
Nota geral: {analise.nota_geral}/100
Palavras-chave ATS da vaga: {keywords}
Pontos fortes identificados:
{pontos}

=== PERFIL DO CANDIDATO (ÚNICA FONTE DA VERDADE) ===
{perfil_texto}

<descricao_vaga>
{vaga_limpa}
</descricao_vaga>

Retorne APENAS o JSON válido no schema solicitado.
"""
