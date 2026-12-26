from __future__ import annotations

import argparse
import atexit
import shutil
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import src.pdf as pdf_module
import src.web as web_module
from src.config import ContactInfo, get_settings
from src.jobs import JobQueue
from src.schemas import (
    AnaliseVaga,
    CriterioScore,
    CurriculoAdaptado,
    ExperienciaItem,
    FormacaoItem,
    IdiomaItem,
    SkillGroup,
)

# PDF mínimo válido de 1 página (fallback caso Chrome headless não esteja no PATH)
_MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >> endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000058 00000 n \n"
    b"0000000115 00000 n \n"
    b"trailer << /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
)

TEST_CONTACT = ContactInfo(
    nome="Alex Silva",
    email="alex.silva@example.com",
    linkedin_url="https://www.linkedin.com/in/alex-silva-dev",
    linkedin_label="linkedin.com/in/alex-silva-dev",
    github_url="https://github.com/alexsilva-dev",
    github_label="github.com/alexsilva-dev",
    localizacao_pt="São Paulo, SP",
    localizacao_en="São Paulo, SP, Brazil",
)


def _create_temp_profile(base_dir: Path) -> Path:
    (base_dir / "curriculo").mkdir(parents=True, exist_ok=True)
    (base_dir / "experiencias").mkdir(parents=True, exist_ok=True)
    (base_dir / "curriculo" / "pt-br.md").write_text(
        "# Alex Silva\nEngenheiro Full Stack com Python, FastAPI, React, TypeScript, PostgreSQL, Docker e AWS.\n",
        encoding="utf-8",
    )
    (base_dir / "curriculo" / "en.md").write_text(
        "# Alex Silva\nFull Stack Engineer with Python, FastAPI, React, TypeScript, PostgreSQL, Docker and AWS.\n",
        encoding="utf-8",
    )
    (base_dir / "experiencias" / "detalhes-e-metricas.md").write_text(
        "# Entregas\n- Plataforma SaaS multi-tenant para 20+ empresas.\n- Telemetria IoT na AWS para 160+ localidades.\n",
        encoding="utf-8",
    )
    return base_dir


def _fake_analise(prompt: str) -> AnaliseVaga:
    is_low_fit = "lowfit" in prompt.lower()
    is_reanalyzed = "reanalisada" in prompt.lower()
    if is_low_fit:
        return AnaliseVaga(
            empresa="LowFit Corp",
            cargo="Engenheiro COBOL Mainframe",
            idioma_vaga="pt-br",
            nota_geral=58,
            veredito="medio",
            resumo_veredito="Aderência parcial: boa base de engenharia, mas stack principal diverge.",
            criterios=[
                CriterioScore(nome="Stack Técnica", nota=45, justificativa="Sem experiência em COBOL."),
                CriterioScore(nome="Experiência & Senioridade", nota=68, justificativa="Boa senioridade geral."),
                CriterioScore(nome="Domínio & Contexto", nota=55, justificativa="Contexto bancário legado."),
                CriterioScore(nome="Requisitos & Idioma", nota=65, justificativa="Idioma compatível."),
            ],
            pontos_fortes=[
                "Experiência sólida com backend e bancos relacionais",
                "Vivência em ambientes corporativos de produção",
            ],
            gaps=["Falta experiência com COBOL e Mainframe z/OS"],
            palavras_chave_vaga=["COBOL", "Mainframe", "SQL", "JCL"],
        )

    nota = 92 if is_reanalyzed else 86
    return AnaliseVaga(
        empresa="Acme Tech",
        cargo="Desenvolvedor Full Stack Python & React",
        idioma_vaga="pt-br",
        nota_geral=nota,
        veredito="forte",
        resumo_veredito="Excelente aderência em Python/FastAPI, React, TypeScript, PostgreSQL e AWS.",
        criterios=[
            CriterioScore(nome="Stack Técnica", nota=92, justificativa="FastAPI, React e AWS batem direto."),
            CriterioScore(nome="Experiência & Senioridade", nota=84, justificativa="Entregas sólidas em produção."),
            CriterioScore(nome="Domínio & Contexto", nota=85, justificativa="Vivência em SaaS e nuvem."),
            CriterioScore(nome="Requisitos & Idioma", nota=88, justificativa="Português nativo e inglês avançado."),
        ],
        pontos_fortes=[
            "Experiência prática com Python/FastAPI e PostgreSQL",
            "React e TypeScript em produção",
        ],
        gaps=["Vaga cita Kubernetes como desejável"],
        palavras_chave_vaga=["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "AWS", "Docker"],
    )


def _fake_curriculo() -> CurriculoAdaptado:
    return CurriculoAdaptado(
        idioma="pt-br",
        headline_principal="Engenheiro de Software Full Stack",
        headline_sub="Python · FastAPI · React · AWS",
        resumo=(
            "Engenheiro de Computação com experiência ponta a ponta em **Python (FastAPI)**, "
            "**TypeScript/React**, **PostgreSQL**, **Docker** e **AWS** em produtos SaaS."
        ),
        habilidades=[
            SkillGroup(titulo="Backend & APIs", itens=["Python", "FastAPI", "SQLAlchemy", "REST"]),
            SkillGroup(titulo="Frontend", itens=["TypeScript", "React", "Next.js", "Tailwind CSS"]),
            SkillGroup(titulo="Dados & Cloud", itens=["PostgreSQL", "Redis", "AWS", "Docker"]),
            SkillGroup(titulo="Qualidade", itens=["Pytest", "Vitest", "CI/CD", "Git"]),
        ],
        experiencias=[
            ExperienciaItem(
                cargo="Desenvolvedor Full Stack",
                empresa="NovaCloud SaaS",
                periodo_local="Set 2026 – Atual",
                bullets=[
                    "Evolução de plataforma SaaS com **Python/FastAPI**, **React/TypeScript** e **PostgreSQL**.",
                    "Infraestrutura em nuvem na **AWS** com containers **Docker** e testes automatizados.",
                ],
            ),
        ],
        formacao=[
            FormacaoItem(
                titulo="Bacharelado em Engenharia de Computação",
                instituicao="Universidade Estadual de Exemplo",
                periodo_local="Concluído em Dez 2026 | São Paulo, SP",
            ),
        ],
        certificacoes=[],
        idiomas=[
            IdiomaItem(idioma="Inglês", nivel="Avançado"),
        ],
        notas_adaptacao=[
            "Destacada experiência em Python/FastAPI, React, TypeScript, PostgreSQL, Docker e AWS.",
            "Fatos 100% baseados no perfil fictício de teste.",
        ],
        cover_letter_assunto="Candidatura: Desenvolvedor Full Stack Python & React — Alex Silva",
        cover_letter=(
            "Olá equipe,\n\n"
            "Tenho grande interesse na vaga de Desenvolvedor Full Stack Python & React. "
            "Na NovaCloud SaaS atuo com Python/FastAPI, React/TypeScript, PostgreSQL, Docker e AWS.\n\n"
            "Fico à disposição para conversarmos.\n\n"
            "Abraços,\nAlex Silva"
        ),
    )


def _fake_run_structured(prompt: str, response_model, cfg, *, effort: str = "low", on_progress=None):
    if on_progress:
        on_progress("IA analisando contexto...", 45)
    time.sleep(0.35)
    if on_progress:
        on_progress("Estruturando resposta JSON...", 82)
    time.sleep(0.25)
    if response_model is AnaliseVaga:
        return _fake_analise(prompt)
    return _fake_curriculo()


def _fake_usage(cfg):
    return {
        "fetched_at": time.time(),
        "groups": [
            {
                "name": "Gemini Models",
                "description": "Gemini Neon",
                "buckets": [
                    {
                        "id": "gemini-5h",
                        "window": "5h",
                        "label": "Janela 5h",
                        "remaining_percent": 72,
                        "reset_time": "",
                    },
                    {
                        "id": "gemini-weekly",
                        "window": "weekly",
                        "label": "Semanal",
                        "remaining_percent": 88,
                        "reset_time": "",
                    },
                ],
            }
        ],
    }


def _safe_export_pdf(html_path: Path, pdf_path: Path) -> int:
    pdf_path.write_bytes(_MINIMAL_PDF)
    return 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    tmp_root = Path(tempfile.mkdtemp(prefix="curriculo-match-e2e-"))
    atexit.register(lambda: shutil.rmtree(tmp_root, ignore_errors=True))

    profile_dir = _create_temp_profile(tmp_root / "profile")
    test_settings = replace(
        get_settings(),
        profile_dir=profile_dir,
        outputs_dir=tmp_root / "outputs",
        preferences_path=tmp_root / "preferences.json",
        ai_provider="agy",
        agy_model="gemini-4-neon-medium",
        agy_score_effort="low",
        agy_tailor_effort="medium",
        gemini_api_key="",
        openai_api_key="",
        anthropic_api_key="",
        contact=TEST_CONTACT,
    )

    web_module.settings = test_settings
    web_module.job_queue = JobQueue(max_workers=2)
    web_module.run_structured = _fake_run_structured
    web_module.fetch_usage = _fake_usage
    web_module._usage_cache = None
    web_module._completed_redirects.clear()
    pdf_module.export_pdf = _safe_export_pdf

    uvicorn.run(web_module.app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
