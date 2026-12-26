from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CriterioScore(BaseModel):
    nome: str = Field(description="Nome curto do critério (ex: Stack Técnica)")
    nota: int = Field(ge=0, le=100, description="Nota de 0 a 100 para este critério")
    justificativa: str = Field(description="Explicação objetiva em 1-2 frases")


class AnaliseVaga(BaseModel):
    """Resultado estruturado da etapa 1: análise de aderência e score da vaga."""

    empresa: str = Field(description="Nome da empresa extraído da vaga, ou 'Empresa não informada'")
    cargo: str = Field(description="Título da vaga extraído da descrição")
    idioma_vaga: Literal["pt-br", "en"] = Field(
        description="Idioma principal da descrição da vaga: 'pt-br' ou 'en'"
    )
    nota_geral: int = Field(ge=0, le=100, description="Score geral de aderência de 0 a 100")
    veredito: Literal["forte", "medio", "fraco"] = Field(
        description="'forte' (>=75), 'medio' (55-74) ou 'fraco' (<55)"
    )
    resumo_veredito: str = Field(
        description="Resumo direto em 2-3 frases (em português) dizendo se vale aplicar e qual ângulo destacar"
    )
    criterios: list[CriterioScore] = Field(
        min_length=4,
        max_length=4,
        description="Breakdown com 4 critérios: Stack Técnica, Experiência & Senioridade, Domínio & Contexto, Requisitos & Idioma",
    )
    pontos_fortes: list[str] = Field(
        min_length=2,
        max_length=6,
        description="Pontos reais do perfil que batem forte com a vaga",
    )
    gaps: list[str] = Field(
        default_factory=list,
        max_length=6,
        description="Requisitos da vaga que faltam ou são parciais no perfil",
    )
    palavras_chave_vaga: list[str] = Field(
        min_length=4,
        max_length=15,
        description="Principais termos técnicos e palavras-chave ATS presentes na vaga",
    )


class SkillGroup(BaseModel):
    titulo: str = Field(description="Nome do grupo de habilidades (ex: Backend & APIs)")
    itens: list[str] = Field(min_length=2, max_length=12, description="Lista de tecnologias/skills")


class ExperienciaItem(BaseModel):
    cargo: str = Field(description="Cargo ocupado (fiel ao histórico real)")
    empresa: str = Field(description="Nome da empresa (fiel ao histórico real)")
    periodo_local: str = Field(description="Período e local (ex: 'Set 2026 – Atual')")
    bullets: list[str] = Field(
        min_length=2,
        max_length=4,
        description="2 a 4 bullets concisos e de impacto (pode usar **negrito** em tecnologias/resultados)",
    )


class FormacaoItem(BaseModel):
    titulo: str = Field(description="Nome do curso ou certificação")
    instituicao: str = Field(description="Instituição emissora")
    periodo_local: str = Field(description="Data de conclusão/emissão e local")


class IdiomaItem(BaseModel):
    idioma: str = Field(description="Nome do idioma")
    nivel: str = Field(description="Nível de proficiência")


class CurriculoAdaptado(BaseModel):
    """Resultado estruturado da etapa 2: conteúdo pronto para renderizar o currículo de 1 página."""

    idioma: Literal["pt-br", "en"]
    headline_principal: str = Field(
        description="Título principal sob o nome (ex: 'Engenheiro de Software Full Stack & Backend')"
    )
    headline_sub: str = Field(
        description="3 a 4 pilares separados por ' · ' (ex: 'Python · FastAPI · Cloud · IA')"
    )
    resumo: str = Field(
        description="Resumo profissional em 3-4 linhas (pode usar **negrito** na stack principal)"
    )
    habilidades: list[SkillGroup] = Field(
        min_length=4,
        max_length=4,
        description="Exatamente 4 grupos de habilidades para o grid 2x2",
    )
    experiencias: list[ExperienciaItem] = Field(
        min_length=1,
        max_length=4,
        description="Experiências profissionais reais, priorizando bullets aderentes à vaga",
    )
    formacao: list[FormacaoItem] = Field(min_length=1, max_length=3)
    certificacoes: list[FormacaoItem] = Field(default_factory=list, max_length=3)
    idiomas: list[IdiomaItem] = Field(min_length=1, max_length=4)
    notas_adaptacao: list[str] = Field(
        min_length=2,
        max_length=5,
        description="Notas em português explicando o que foi priorizado ou adaptado para esta vaga",
    )
    cover_letter_assunto: str = Field(
        default="",
        description="Linha de assunto curta para e-mail ou mensagem no idioma do currículo",
    )
    cover_letter: str = Field(
        default="",
        description="Cover letter concisa (3-4 parágrafos, 180-260 palavras, separados por \\n\\n) no idioma do currículo, conectando entregas reais à vaga sem inventar nada",
    )
