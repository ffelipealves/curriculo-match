from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.ai import AIError
from src.config import ContactInfo, get_settings, resolve_model_for_effort
from src.jobs import JobQueue
from src.pdf import build_resume_files
from src.profile import load_profile_text
from src.prompts import MIN_JOB_CHARS, compute_ats_coverage, sanitize_job_text
from src.schemas import (
    AnaliseVaga,
    CriterioScore,
    CurriculoAdaptado,
    ExperienciaItem,
    FormacaoItem,
    IdiomaItem,
    SkillGroup,
)
from src.storage import (
    create_pending_run,
    create_run,
    delete_run,
    list_runs,
    load_run,
    save_resume_data,
    set_run_status,
)
from src.web import app

LONG_VAGA_A = (
    "Engenheiro Full Stack Pleno\n"
    "Buscamos pessoa desenvolvedora com experiência em Python (FastAPI), React, TypeScript, "
    "PostgreSQL, Docker, AWS e testes automatizados para evoluir produtos SaaS."
)
LONG_VAGA_B = (
    "Backend Engineer Ruby on Rails\n"
    "Atuação em APIs escaláveis com Ruby on Rails, PostgreSQL, Redis, Sidekiq, RSpec, "
    "segurança multi-tenant e boas práticas de arquitetura limpa."
)
LONG_VAGA_C = (
    "Desenvolvedor Mobile React Native\n"
    "Desenvolvimento e evolução de aplicativo mobile com React Native, Expo, TypeScript, "
    "TanStack Query, Firebase push notifications e publicação na Google Play."
)


def _sample_analise(nota: int = 84, empresa: str = "Acme Tech") -> AnaliseVaga:
    return AnaliseVaga(
        empresa=empresa,
        cargo="Desenvolvedor Full Stack Python & React",
        idioma_vaga="pt-br",
        nota_geral=nota,
        veredito="forte" if nota >= 75 else "medio",
        resumo_veredito="Boa aderência técnica em Python/FastAPI, React, PostgreSQL e AWS.",
        criterios=[
            CriterioScore(nome="Stack Técnica", nota=90, justificativa="FastAPI, React e AWS batem direto."),
            CriterioScore(nome="Experiência & Senioridade", nota=80, justificativa="Experiência sólida em produção."),
            CriterioScore(nome="Domínio & Contexto", nota=82, justificativa="Vivência em SaaS e sistemas em nuvem."),
            CriterioScore(nome="Requisitos & Idioma", nota=85, justificativa="Português nativo e inglês avançado."),
        ],
        pontos_fortes=["Experiência prática com FastAPI + PostgreSQL", "React e TypeScript em produção"],
        gaps=["Vaga cita Kubernetes como desejável"],
        palavras_chave_vaga=["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "AWS", "Docker"],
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


def _sample_curriculo(headline: str = "Engenheiro de Software Full Stack") -> CurriculoAdaptado:
    return CurriculoAdaptado(
        idioma="pt-br",
        headline_principal=headline,
        headline_sub="Python · FastAPI · React · AWS",
        resumo=(
            "Engenheiro de Computação com experiência ponta a ponta em **Python (FastAPI)**, "
            "**TypeScript/React**, **PostgreSQL**, **Docker** e **AWS**, atuando em SaaS multi-tenant "
            "com agentes de IA (RAG) e plataformas IoT em nuvem."
        ),
        habilidades=[
            SkillGroup(titulo="Backend & APIs", itens=["Python", "FastAPI", "SQLAlchemy", "Ruby on Rails", "Celery", "APIs RESTful"]),
            SkillGroup(titulo="Frontend & Mobile", itens=["TypeScript", "React", "Next.js", "React Native", "Vue 3", "Tailwind CSS"]),
            SkillGroup(titulo="Dados, Cloud & IA", itens=["PostgreSQL (pgvector, RLS)", "Redis", "AWS (Lambda, SQS, IoT Core)", "Docker", "LLMs & RAG"]),
            SkillGroup(titulo="Qualidade & Engenharia", itens=["Pytest", "RSpec", "Vitest", "Clean Architecture", "SOLID", "CI/CD", "Git"]),
        ],
        experiencias=[
            ExperienciaItem(
                cargo="Desenvolvedor Full Stack & Mobile",
                empresa="NovaCloud SaaS",
                periodo_local="Set 2026 – Atual",
                bullets=[
                    "Evolução do **OmniCRM**, SaaS omnichannel em produção para ~20 empresas com recursos de **IA (RAG/pgvector)** e integrações **WhatsApp Cloud API**.",
                    "Otimização de queries **N+1**, segurança multi-tenant com **PostgreSQL RLS** e filas assíncronas com **Sidekiq/Redis**.",
                    "Desenvolvimento do app **OmniMobile** (**React Native, TypeScript, Expo**) com publicação na Google Play.",
                ],
            ),
            ExperienciaItem(
                cargo="Desenvolvedor Full Stack",
                empresa="LabIoT",
                periodo_local="Dez 2025 – Dez 2026 | São Paulo, SP",
                bullets=[
                    "Desenvolvimento de plataforma IoT de telemetria para **160+ localidades** usando **Python/FastAPI, SQLAlchemy, PostgreSQL, Docker** e **Next.js**.",
                    "Integração de telemetria em nuvem na **AWS (IoT Core, SQS, Lambda, CloudWatch)** com processamento assíncrono em **Celery** e testes em **Pytest**.",
                ],
            ),
            ExperienciaItem(
                cargo="Desenvolvedor Frontend & Mobile",
                empresa="AgroData",
                periodo_local="Jan 2025 – Dez 2025 | São Paulo, SP",
                bullets=[
                    "Desenvolvimento web (**React**) e mobile (**React Native**) com arquitetura **offline-first** e sincronização automática em campo.",
                    "Construção de módulos de monitoramento e inventário integrados com a equipe de hardware IoT.",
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
        certificacoes=[
            FormacaoItem(
                titulo="Fundamentals of Deep Learning",
                instituicao="NVIDIA Deep Learning Institute",
                periodo_local="Emitido em Nov 2026",
            ),
        ],
        idiomas=[
            IdiomaItem(idioma="Inglês", nivel="Avançado"),
            IdiomaItem(idioma="Espanhol", nivel="Intermediário"),
        ],
        notas_adaptacao=[
            "Destacada a experiência com Python/FastAPI, AWS e React no resumo e na headline.",
            "Mantidos apenas fatos reais do perfil base, priorizando entregas relevantes para a vaga.",
        ],
        cover_letter_assunto="Candidatura: Desenvolvedor Full Stack Python & React — Alex Silva",
        cover_letter=(
            "Olá equipe da Acme Tech,\n\n"
            "Fiquei muito interessado na vaga de Desenvolvedor Full Stack Python & React. "
            "Na LabIoT, desenvolvi uma plataforma IoT de telemetria em nuvem "
            "usando Python/FastAPI, PostgreSQL, Docker e AWS, e na NovaCloud SaaS atuo no OmniCRM "
            "com recursos de IA (RAG) e integrações de APIs.\n\n"
            "Será um prazer conversar sobre como posso contribuir com o time.\n\n"
            "Abraços,\nAlex Silva"
        ),
    )


def _setup_web(tmp_path: Path, monkeypatch):
    import src.web as web_module

    default_profile = _create_fake_profile(tmp_path / "default-profile", marker="PERFIL_BASE_TESTE")
    test_settings = replace(
        get_settings(),
        profile_dir=default_profile,
        outputs_dir=tmp_path / "outputs",
        preferences_path=tmp_path / "preferences.json",
        contact=TEST_CONTACT,
    )
    queue = JobQueue(max_workers=2)
    monkeypatch.setattr(web_module, "settings", test_settings)
    monkeypatch.setattr(web_module, "job_queue", queue)
    web_module._completed_redirects.clear()
    return web_module, test_settings, queue


def test_load_profile_from_configured_dir(tmp_path: Path) -> None:
    profile_dir = _create_fake_profile(tmp_path / "perfil", marker="EXPERIENCIA_DEMO")
    settings = replace(
        get_settings(),
        profile_dir=profile_dir,
        preferences_path=tmp_path / "preferences.json",
        contact=TEST_CONTACT,
    )
    texto = load_profile_text(settings)
    assert "EXPERIENCIA_DEMO" in texto
    assert "CURRÍCULO BASE (PT-BR)" in texto
    assert "CURRÍCULO BASE (EN)" in texto
    assert "BANCO DETALHADO" in texto


def test_sanitize_job_text() -> None:
    raw = "\ufeffCargo:\u00a0Dev C# / C++\x00   \r\n\r\n\r\n\r\n• React\u200b & Node.js  \r\n"
    cleaned = sanitize_job_text(raw)
    assert cleaned == "Cargo: Dev C# / C++\n\n• React & Node.js"

    huge = "a" * 20_000
    truncated = sanitize_job_text(huge, max_chars=500)
    assert len(truncated) < 600
    assert "[texto truncado" in truncated


def test_storage_and_real_pdf_generation(tmp_path: Path) -> None:
    settings = replace(get_settings(), outputs_dir=tmp_path / "outputs")
    analise = _sample_analise()
    run_id = create_run(LONG_VAGA_A, analise, settings)

    runs = list_runs(settings)
    assert len(runs) == 1
    assert runs[0].run_id == run_id
    assert runs[0].has_resume is False
    assert runs[0].has_analysis is True
    assert runs[0].is_initial_loading is False

    record = load_run(run_id, settings)
    html_path, pdf_path, pages = build_resume_files(_sample_curriculo(), record.folder, settings)
    save_resume_data(run_id, _sample_curriculo(), pages, settings)

    assert html_path.exists()
    assert pdf_path.exists()
    assert (record.folder / "cover-letter.txt").exists()
    assert pages == 1
    assert "<strong>Python (FastAPI)</strong>" in html_path.read_text(encoding="utf-8")

    with pytest.raises(ValueError):
        load_run("../etc", settings)

    delete_run(run_id, settings)
    assert list_runs(settings) == []


def test_ajax_multi_job_min_chars_company_override_and_sidebar_lock(tmp_path: Path, monkeypatch) -> None:
    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)

    started = threading.Event()
    release = threading.Event()

    def paused_ai(prompt: str, response_model, cfg, *, effort: str = "low", on_progress=None):
        if on_progress:
            on_progress("IA avaliando vaga...", 55)
        started.set()
        release.wait(timeout=5)
        # Mesmo se a IA devolver outro nome, a empresa informada pelo usuário deve prevalecer
        return _sample_analise(nota=86, empresa="Empresa Extraida pela IA")

    monkeypatch.setattr(web_module, "run_structured", paused_ai)
    client = TestClient(app)

    # 1. Trava de caracteres mínimos (100 chars)
    short_res = client.post(
        "/api/analyze",
        data={"empresa": "Nubank", "vaga_texto": "texto curto demais", "submission_id": "short-1"},
    )
    assert short_res.status_code == 400
    assert str(MIN_JOB_CHARS) in short_res.json()["error"]

    # 2. Envia 3 vagas seguidas via AJAX (com e sem nome de empresa)
    r1 = client.post(
        "/api/analyze",
        data={"empresa": "Nubank", "vaga_texto": LONG_VAGA_A, "submission_id": "ajax-1"},
    )
    assert r1.status_code == 201
    d1 = r1.json()
    assert d1["run"]["empresa"] == "Nubank"
    assert d1["run"]["is_initial_loading"] is True
    assert d1["next_submission_id"]

    r2 = client.post(
        "/api/analyze",
        data={"empresa": "", "vaga_texto": LONG_VAGA_B, "submission_id": d1["next_submission_id"]},
    )
    assert r2.status_code == 201
    assert r2.json()["run"]["is_initial_loading"] is True

    r3 = client.post(
        "/api/analyze",
        data={"empresa": "QuintoAndar", "vaga_texto": LONG_VAGA_C, "submission_id": r2.json()["next_submission_id"]},
    )
    assert r3.status_code == 201

    assert started.wait(timeout=3)

    # 3. Na API /api/runs, os itens em análise inicial aparecem bloqueados (is_initial_loading=True)
    runs_snapshot = client.get("/api/runs").json()
    assert runs_snapshot["has_busy"] is True
    assert all(r["is_initial_loading"] is True for r in runs_snapshot["runs"])
    # E na rota legada (?legacy=1), o HTML renderizado também marca is-locked
    legacy_html = client.get("/?legacy=1").text
    assert 'class="history-item  is-locked"' in legacy_html
    assert 'aria-disabled="true"' in legacy_html

    # 4. Ações inseguras continuam bloqueadas no backend (409)
    id1 = d1["run"]["run_id"]
    assert client.post(f"/runs/{id1}/delete").status_code == 409
    assert client.post(f"/runs/{id1}/generate").status_code == 409
    assert (
        client.post(
            f"/runs/{id1}/update-job",
            data={"vaga_texto": LONG_VAGA_A, "acao": "reanalyze"},
        ).status_code
        == 409
    )

    # 5. Libera worker e confirma: todas concluem, empresa informada prevalece e sidebar desbloqueia
    release.set()
    queue.wait_idle(timeout=10)

    status_data = client.get("/api/status").json()
    assert status_data["has_busy"] is False
    by_id = {r["run_id"]: r for r in status_data["runs"]}

    assert by_id[id1]["empresa"] == "Nubank"
    assert by_id[id1]["is_initial_loading"] is False
    assert by_id[id1]["status"] == "ready"
    assert by_id[r2.json()["run"]["run_id"]]["empresa"] == "Empresa Extraida pela IA"
    assert by_id[r3.json()["run"]["run_id"]]["empresa"] == "QuintoAndar"


def test_generate_resume_keeps_sidebar_clickable_and_exports_pdf_and_cover(tmp_path: Path, monkeypatch) -> None:
    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)

    gen_started = threading.Event()
    gen_release = threading.Event()

    def paused_tailor(prompt: str, response_model, cfg, *, effort: str = "medium", on_progress=None):
        if on_progress:
            on_progress("IA escrevendo currículo...", 65)
        gen_started.set()
        gen_release.wait(timeout=5)
        return _sample_curriculo()

    monkeypatch.setattr(web_module, "run_structured", paused_tailor)
    client = TestClient(app)

    run_id = create_run(LONG_VAGA_A, _sample_analise(), test_settings)

    res = client.post(
        f"/runs/{run_id}/generate",
        data={"submission_id": "gen-1"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert res.headers["location"] == f"/runs/{run_id}?tab=curriculo"

    assert gen_started.wait(timeout=3)

    # Na etapa 2 (gerando PDF), has_analysis=True -> is_initial_loading=False (sidebar clicável!)
    st = client.get("/api/status").json()["runs"][0]
    assert st["status"] == "generating"
    assert st["is_busy"] is True
    assert st["is_initial_loading"] is False

    # Mas preview/pdf/cover-letter/delete ficam bloqueados (409) até terminar
    assert client.get(f"/runs/{run_id}/preview").status_code == 409
    assert client.get(f"/runs/{run_id}/pdf").status_code == 409
    assert client.get(f"/runs/{run_id}/cover-letter").status_code == 409
    assert client.get(f"/runs/{run_id}/cover-letter/pdf").status_code == 409
    assert client.post(f"/runs/{run_id}/delete").status_code == 409

    gen_release.set()
    queue.wait_idle(timeout=15)

    preview = client.get(f"/runs/{run_id}/preview")
    assert preview.status_code == 200
    assert preview.headers["cache-control"] == "no-store"
    assert "Alex Silva" in preview.text

    pdf_res = client.get(f"/runs/{run_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["cache-control"] == "no-store"
    assert pdf_res.content.startswith(b"%PDF")

    cover_tab = client.get(f"/runs/{run_id}?tab=cover&legacy=1")
    assert cover_tab.status_code == 200
    assert 'class="card tab-panel active" data-tab-panel="cover"' in cover_tab.text

    cover_res = client.get(f"/runs/{run_id}/cover-letter")
    assert cover_res.status_code == 200
    assert cover_res.headers["cache-control"] == "no-store"
    assert "Olá equipe da Acme Tech" in cover_res.text

    cover_pdf = client.get(f"/runs/{run_id}/cover-letter/pdf")
    assert cover_pdf.status_code == 200
    assert cover_pdf.headers["cache-control"] == "no-store"
    assert cover_pdf.headers["content-type"] == "application/pdf"
    assert cover_pdf.content.startswith(b"%PDF")

    # Editar o texto da Cover Letter e regerar o PDF via POST
    edited_letter = "Olá time!\n\nTexto revisado manualmente antes de exportar o PDF.\n\nAlex Silva"
    cover_pdf_post = client.post(
        f"/runs/{run_id}/cover-letter/pdf",
        data={"cover_letter": edited_letter},
    )
    assert cover_pdf_post.status_code == 200
    assert cover_pdf_post.content.startswith(b"%PDF")
    assert "Texto revisado manualmente" in load_run(run_id, test_settings).curriculo.cover_letter

    detail_data = client.get(f"/api/runs/{run_id}").json()["run"]
    assert detail_data["ats_coverage"]["matched"] == 7
    assert detail_data["ats_coverage"]["total"] == 7
    assert detail_data["ats_coverage"]["percent"] == 100
    gaps_tab = client.get(f"/runs/{run_id}?tab=gaps&legacy=1")
    assert gaps_tab.status_code == 200
    assert "7/7 no currículo (100%)" in gaps_tab.text
    assert "chip-matched" in gaps_tab.text


def test_ats_coverage_word_boundaries() -> None:
    cv = _sample_curriculo()
    # "Go" não deve dar falso positivo dentro de palavras como "cargo" ou "Google"
    cov = compute_ats_coverage(["Python", "FastAPI", "Go", "Kubernetes"], cv)
    assert cov is not None
    by_term = {item["term"]: item["matched"] for item in cov["keywords"]}
    assert by_term == {"Python": True, "FastAPI": True, "Go": False, "Kubernetes": False}
    assert cov["matched"] == 2
    assert cov["total"] == 4
    assert cov["percent"] == 50


def test_duplicate_submit_retry_and_orphan_recovery(tmp_path: Path, monkeypatch) -> None:
    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)
    should_fail = True

    def flaky_ai(prompt: str, response_model, cfg, *, effort: str = "low", on_progress=None):
        if should_fail:
            raise AIError("Erro simulado do agy")
        return _sample_analise(nota=88, empresa="Recovered Inc")

    monkeypatch.setattr(web_module, "run_structured", flaky_ai)
    client = TestClient(app)

    # 1. Envio duplicado via /api/analyze com mesmo submission_id cria apenas 1 vaga
    payload = {"empresa": "Recovered Inc", "vaga_texto": LONG_VAGA_A, "submission_id": "dup-token"}
    r1 = client.post("/api/analyze", data=payload)
    r2 = client.post("/api/analyze", data=payload)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r2.json().get("duplicate") is True
    assert r1.json()["run"]["run_id"] == r2.json()["run"]["run_id"]
    assert len(list_runs(test_settings)) == 1

    queue.wait_idle(timeout=5)
    run_id = r1.json()["run"]["run_id"]
    failed_run = load_run(run_id, test_settings)
    assert failed_run.status == "error"
    assert "Erro simulado do agy" in (failed_run.error_message or "")

    # Quando dá erro, is_initial_loading=False -> libera clique na sidebar para ver erro e tentar de novo
    st = client.get("/api/status").json()["runs"][0]
    assert st["is_initial_loading"] is False

    # 2. Retry recupera com sucesso
    should_fail = False
    retry_res = client.post(
        f"/runs/{run_id}/retry",
        data={"submission_id": "retry-1"},
        follow_redirects=False,
    )
    assert retry_res.status_code == 303
    queue.wait_idle(timeout=5)
    ok_run = load_run(run_id, test_settings)
    assert ok_run.status == "ready"
    assert ok_run.analise is not None
    assert ok_run.analise.empresa == "Recovered Inc"

    # 3. Recuperação de órfãos ao reiniciar servidor
    orphan_id = create_pending_run(LONG_VAGA_B, test_settings, empresa="Orphan Co")
    set_run_status(orphan_id, "analyzing", test_settings, progress_percent=40)
    queue.recover_orphaned_runs(test_settings)
    recovered = load_run(orphan_id, test_settings)
    assert recovered.status == "error"
    assert "reiniciado" in (recovered.error_message or "")


def test_effort_preferences_and_model_resolution(tmp_path: Path, monkeypatch) -> None:
    assert resolve_model_for_effort("gemini-4-neon-medium", "low") == "gemini-4-neon-low"
    assert resolve_model_for_effort("gemini-4-neon-medium", "high") == "gemini-4-neon-high"
    assert resolve_model_for_effort("gemini-4-neon", "high") == "gemini-4-neon-high"
    assert resolve_model_for_effort("", "low") == ""

    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)
    seen_efforts: list[tuple[str, str]] = []

    def capture_ai(prompt: str, response_model, cfg, *, effort: str = "low", on_progress=None):
        seen_efforts.append((response_model.__name__, effort))
        if response_model is AnaliseVaga:
            return _sample_analise()
        return _sample_curriculo()

    monkeypatch.setattr(web_module, "run_structured", capture_ai)
    client = TestClient(app)

    # Rejeita esforço inválido
    bad = client.post("/api/preferences", data={"score_effort": "turbo", "tailor_effort": "medium"})
    assert bad.status_code == 400

    # Salva Score=high e Currículo=low (e garante que o campo agy_model exposto vem sem sufixo -medium)
    save = client.post(
        "/api/preferences",
        data={"score_effort": "high", "tailor_effort": "low", "agy_model": "gemini-4-neon-medium"},
    )
    assert save.status_code == 200
    assert save.json()["score_effort"] == "high"
    assert save.json()["tailor_effort"] == "low"
    assert save.json()["models"]["agy_model"] == "gemini-4-neon"
    assert save.json()["score_model"] == "gemini-4-neon-high"
    assert save.json()["tailor_model"] == "gemini-4-neon-low"

    # Confirma que a API e a rota legada refletem as preferências e que os workers usam os esforços salvos
    assert client.get("/api/preferences").json()["score_effort"] == "high"
    assert "High / Low" in client.get("/?legacy=1").text

    res = client.post("/api/analyze", data={"empresa": "Demo", "vaga_texto": LONG_VAGA_A, "submission_id": "pref-1"})
    run_id = res.json()["run"]["run_id"]
    queue.wait_idle(timeout=5)

    client.post(f"/runs/{run_id}/generate", data={"submission_id": "pref-2"}, follow_redirects=False)
    queue.wait_idle(timeout=15)

    assert seen_efforts == [("AnaliseVaga", "high"), ("CurriculoAdaptado", "low")]


def test_api_usage_cache_and_refresh(tmp_path: Path, monkeypatch) -> None:
    web_module, _, _ = _setup_web(tmp_path, monkeypatch)
    web_module._usage_cache = None
    calls = 0

    def fake_usage(cfg):
        nonlocal calls
        calls += 1
        return {
            "fetched_at": 9999999999.0,
            "groups": [
                {
                    "name": "Gemini Models",
                    "description": "Gemini Neon",
                    "buckets": [
                        {"id": "gemini-5h", "window": "5h", "label": "Janela 5h", "remaining_percent": 60, "reset_time": ""},
                        {"id": "gemini-weekly", "window": "weekly", "label": "Semanal", "remaining_percent": 80, "reset_time": ""},
                    ],
                }
            ],
        }

    monkeypatch.setattr(web_module, "fetch_usage", fake_usage)
    client = TestClient(app)

    r1 = client.get("/api/usage")
    r2 = client.get("/api/usage")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert calls == 1  # serviu do cache de 60s
    assert r1.json()["groups"][0]["buckets"][0]["remaining_percent"] == 60

    r3 = client.get("/api/usage?refresh=1")
    assert r3.status_code == 200
    assert calls == 2  # forçou atualização live


def _create_fake_profile(base_dir: Path, marker: str = "PERFIL_CUSTOM") -> Path:
    (base_dir / "curriculo").mkdir(parents=True, exist_ok=True)
    (base_dir / "experiencias").mkdir(parents=True, exist_ok=True)
    (base_dir / "curriculo" / "pt-br.md").write_text(f"# Currículo PT {marker}\n", encoding="utf-8")
    (base_dir / "curriculo" / "en.md").write_text(f"# Resume EN {marker}\n", encoding="utf-8")
    (base_dir / "experiencias" / "detalhes-e-metricas.md").write_text(
        f"# Detalhes {marker}\n", encoding="utf-8"
    )
    return base_dir


def test_folder_preferences_validation_modal_flag_and_pdf_export(tmp_path: Path, monkeypatch) -> None:
    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)
    client = TestClient(app)

    # 1. Inicialmente sem pdf_output_dir -> folders_ready=False e página legada sinaliza modal
    pref0 = client.get("/api/preferences").json()
    assert pref0["pdf_output_dir"] == ""
    assert pref0["folders_ready"] is False
    home_html = client.get("/?legacy=1").text
    assert 'data-folders-ready="0"' in home_html
    assert 'id="folder-setup-modal"' in home_html
    assert 'id="settings-profile-dir"' in home_html
    assert 'id="settings-pdf-dir"' in home_html

    # 2. Rejeita pasta de perfil sem os arquivos .md obrigatórios
    empty_dir = tmp_path / "pasta-vazia"
    empty_dir.mkdir()
    bad_profile = client.post(
        "/api/preferences",
        data={"profile_dir": str(empty_dir), "pdf_output_dir": str(tmp_path / "pdfs")},
    )
    assert bad_profile.status_code == 400
    assert "curriculo/pt-br.md" in bad_profile.json()["error"]

    # 3. Rejeita pasta destino que aponta para um arquivo existente
    fake_file = tmp_path / "arquivo.txt"
    fake_file.write_text("nao sou pasta", encoding="utf-8")
    custom_profile = _create_fake_profile(tmp_path / "meu-curriculo", marker="NOVO_ATUALIZADO")
    bad_pdf_dir = client.post(
        "/api/preferences",
        data={"profile_dir": str(custom_profile), "pdf_output_dir": str(fake_file)},
    )
    assert bad_pdf_dir.status_code == 400

    # 4. Salva pastas válidas (sem enviar esforços -> preserva esforços atuais)
    pdf_out_dir = tmp_path / "meus-pdfs-padrao"
    ok_save = client.post(
        "/api/preferences",
        data={"profile_dir": str(custom_profile), "pdf_output_dir": str(pdf_out_dir)},
    )
    assert ok_save.status_code == 200
    saved = ok_save.json()
    assert saved["profile_dir"] == str(custom_profile)
    assert saved["profile_valid"] is True
    assert saved["pdf_output_dir"] == str(pdf_out_dir)
    assert saved["folders_ready"] is True
    assert pdf_out_dir.is_dir()

    # load_profile_text passa a ler imediatamente da nova pasta configurada
    assert "NOVO_ATUALIZADO" in load_profile_text(test_settings)
    assert client.get("/api/preferences").json()["folders_ready"] is True
    assert 'data-folders-ready="1"' in client.get("/?legacy=1").text

    # Atualizar apenas esforço preserva as pastas salvas
    only_effort = client.post("/api/preferences", data={"score_effort": "high", "tailor_effort": "medium"})
    assert only_effort.status_code == 200
    assert only_effort.json()["profile_dir"] == str(custom_profile)
    assert only_effort.json()["pdf_output_dir"] == str(pdf_out_dir)

    # 5. Gerar currículo e cover letter salva cópias automaticamente na pasta padrão de PDFs
    def instant_tailor(prompt: str, response_model, cfg, *, effort: str = "medium", on_progress=None):
        assert "NOVO_ATUALIZADO" in prompt
        return _sample_curriculo()

    monkeypatch.setattr(web_module, "run_structured", instant_tailor)
    run_id = create_run(LONG_VAGA_A, _sample_analise(empresa="Empresa Alfa"), test_settings)

    gen = client.post(f"/runs/{run_id}/generate", data={"submission_id": "exp-1"}, follow_redirects=False)
    assert gen.status_code == 303
    queue.wait_idle(timeout=15)

    expected_cv = pdf_out_dir / "Alex-Silva-Curriculo-Empresa-Alfa-PT-BR.pdf"
    expected_cl = pdf_out_dir / "Alex-Silva-Cover-Letter-Empresa-Alfa-PT-BR.pdf"
    assert expected_cv.is_file()
    assert expected_cl.is_file()
    assert expected_cv.read_bytes().startswith(b"%PDF")
    assert expected_cl.read_bytes().startswith(b"%PDF")

    loaded = load_run(run_id, test_settings)
    assert loaded.exported_pdf_path == str(expected_cv)
    assert loaded.exported_cover_pdf_path == str(expected_cl)
    detail_json = client.get(f"/api/runs/{run_id}").json()["run"]
    assert detail_json["exported_pdf_path"] == str(expected_cv)
    detail_html = client.get(f"/runs/{run_id}?tab=curriculo&legacy=1").text
    assert str(expected_cv) in detail_html

    # POST /cover-letter/pdf também exporta para a pasta padrão e retorna X-Exported-Path
    cl_post = client.post(
        f"/runs/{run_id}/cover-letter/pdf",
        data={"cover_letter": "Olá!\n\nCover letter atualizada para pasta padrão.\n\nAlex"},
    )
    assert cl_post.status_code == 200
    assert cl_post.headers.get("x-exported-path") == str(expected_cl)


def test_api_pick_folder(tmp_path: Path, monkeypatch) -> None:
    web_module, _, _ = _setup_web(tmp_path, monkeypatch)
    client = TestClient(app)

    monkeypatch.setattr(web_module, "_pick_folder_native", lambda initial_dir="", title="": ("/tmp/escolhida", False))
    r1 = client.post("/api/pick-folder", data={"initial_dir": "/tmp", "title": "Teste"})
    assert r1.status_code == 200
    assert r1.json() == {"path": "/tmp/escolhida", "cancelled": False}

    monkeypatch.setattr(web_module, "_pick_folder_native", lambda initial_dir="", title="": ("", True))
    r2 = client.post("/api/pick-folder", data={})
    assert r2.status_code == 200
    assert r2.json() == {"path": "", "cancelled": True}

    def fail_picker(initial_dir="", title=""):
        raise RuntimeError("Sem display gráfico")

    monkeypatch.setattr(web_module, "_pick_folder_native", fail_picker)
    r3 = client.post("/api/pick-folder", data={})
    assert r3.status_code == 501
    assert "Sem display" in r3.json()["error"]


def test_multi_provider_preferences_api_keys_masking_and_validation(tmp_path: Path, monkeypatch) -> None:
    web_module, test_settings, _ = _setup_web(tmp_path, monkeypatch)
    # Garante ambiente limpo de chaves do .env do desenvolvedor
    clean_settings = replace(
        test_settings,
        ai_provider="agy",
        gemini_api_key="",
        openai_api_key="",
        anthropic_api_key="",
    )
    monkeypatch.setattr(web_module, "settings", clean_settings)
    client = TestClient(app)

    # 1. Trocar para CLI local (`codex` ou `claude`) funciona sem chave de API
    codex_res = client.post(
        "/api/preferences",
        data={
            "ai_provider": "codex",
            "codex_model": "o4-mini",
            "score_effort": "low",
            "tailor_effort": "high",
        },
    )
    assert codex_res.status_code == 200
    codex_data = codex_res.json()
    assert codex_data["ai_provider"] == "codex"
    assert codex_data["ai_provider_short"] == "codex"
    assert codex_data["supports_usage"] is False
    assert codex_data["score_model"] == "o4-mini (low)"
    assert codex_data["tailor_model"] == "o4-mini (high)"

    # 2. Trocar para Gemini API sem chave é bloqueado (400)
    no_key = client.post("/api/preferences", data={"ai_provider": "gemini_api"})
    assert no_key.status_code == 400
    assert "chave de API" in no_key.json()["error"]

    # 3. Salvar Gemini API com chave: nunca vaza a chave pura no JSON nem no HTML
    secret_key = "AIzaSyTestSecretKey1234567890"
    gemini_res = client.post(
        "/api/preferences",
        data={
            "ai_provider": "gemini_api",
            "gemini_api_model": "gemini-2.5-pro",
            "gemini_api_key": secret_key,
        },
    )
    assert gemini_res.status_code == 200
    gdata = gemini_res.json()
    assert secret_key not in gemini_res.text
    assert gdata["ai_provider"] == "gemini_api"
    assert gdata["score_model"] == "gemini-2.5-pro"
    assert gdata["api_keys"]["gemini_api"] == {
        "configured": True,
        "source": "ui",
        "hint": "AIza…7890",
    }
    assert secret_key not in client.get("/").text

    # Atualizar esforço sem reenviar a chave mantém a chave salva
    keep_key = client.post("/api/preferences", data={"score_effort": "medium", "tailor_effort": "medium"})
    assert keep_key.status_code == 200
    assert keep_key.json()["api_keys"]["gemini_api"]["configured"] is True

    # 4. OpenAI API compatível com Base URL local (ex: Ollama) funciona sem chave
    ollama_res = client.post(
        "/api/preferences",
        data={
            "ai_provider": "openai_api",
            "openai_base_url": "http://localhost:11434/v1",
            "openai_api_model": "qwen2.5:14b",
        },
    )
    assert ollama_res.status_code == 200
    assert ollama_res.json()["openai_base_url"] == "http://localhost:11434/v1"
    assert ollama_res.json()["score_model"] == "qwen2.5:14b"

    # Base URL inválida é rejeitada
    bad_url = client.post(
        "/api/preferences",
        data={"ai_provider": "openai_api", "openai_base_url": "ftp://invalido"},
    )
    assert bad_url.status_code == 400

    # 5. Limpar chave salva da UI volta source para 'none'
    clear_res = client.post(
        "/api/preferences",
        data={"ai_provider": "claude", "clear_gemini_api_key": "1"},
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["ai_provider"] == "claude"
    assert clear_res.json()["api_keys"]["gemini_api"]["configured"] is False


def test_codex_and_claude_cli_runners_strip_api_keys_and_parse_json(tmp_path: Path, monkeypatch) -> None:
    import io
    import json
    import src.ai as ai_module

    sample = _sample_analise(nota=91, empresa="CLI Corp")
    sample_json = sample.model_dump_json()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak-to-codex")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-leak-to-claude")

    # --- 1. Testa Codex CLI ---
    codex_calls: list[dict] = []

    class FakeCodexProc:
        def __init__(self, cmd, cwd=None, env=None, stdin=None, stdout=None, stderr=None, text=None, bufsize=None):
            codex_calls.append({"cmd": cmd, "env": env})
            schema_idx = cmd.index("--output-schema") + 1
            out_idx = cmd.index("--output-last-message") + 1
            schema_data = json.loads(Path(cmd[schema_idx]).read_text(encoding="utf-8"))
            # Modo estrito OpenAI: additionalProperties=False e todos os campos em required
            assert schema_data["additionalProperties"] is False
            assert set(schema_data["required"]) == set(schema_data["properties"].keys())
            Path(cmd[out_idx]).write_text(sample_json, encoding="utf-8")

            self.stdin = io.StringIO()
            self.stdout = io.StringIO(
                json.dumps({"type": "thread.started"}) + "\n"
                + json.dumps({"type": "turn.started"}) + "\n"
                + json.dumps({"type": "turn.completed"}) + "\n"
            )
            self.stderr = io.StringIO("")

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(ai_module.subprocess, "Popen", FakeCodexProc)
    cfg_codex = replace(
        get_settings(),
        preferences_path=tmp_path / "prefs-codex.json",
        ai_provider="codex",
        codex_model="gpt-5-codex",
    )
    progress_events: list[tuple[str, int]] = []
    res_codex = ai_module.run_structured(
        "Avalie a vaga",
        AnaliseVaga,
        cfg_codex,
        effort="high",
        on_progress=lambda m, p: progress_events.append((m, p)),
    )
    assert res_codex.empresa == "CLI Corp"
    assert res_codex.nota_geral == 91
    assert "OPENAI_API_KEY" not in codex_calls[0]["env"]
    assert "exec" in codex_calls[0]["cmd"]
    assert 'model_reasoning_effort="high"' in codex_calls[0]["cmd"]
    assert any("Codex" in m for m, _ in progress_events)

    # --- 2. Testa Claude Code CLI ---
    claude_calls: list[dict] = []

    class FakeClaudeProc:
        def __init__(self, cmd, cwd=None, env=None, stdin=None, stdout=None, stderr=None, text=None):
            claude_calls.append({"cmd": cmd, "env": env})
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            claude_calls[-1]["stdin_input"] = input
            envelope = {
                "session_id": "sess-123",
                "is_error": False,
                "structured_output": sample.model_dump(),
            }
            return json.dumps(envelope), ""

        def kill(self):
            pass

    monkeypatch.setattr(ai_module.subprocess, "Popen", FakeClaudeProc)
    cfg_claude = replace(
        get_settings(),
        preferences_path=tmp_path / "prefs-claude.json",
        ai_provider="claude",
        claude_model="sonnet",
    )
    res_claude = ai_module.run_structured("Avalie a vaga", AnaliseVaga, cfg_claude, effort="low")
    assert res_claude.empresa == "CLI Corp"
    assert "ANTHROPIC_API_KEY" not in claude_calls[0]["env"]
    assert "--bare" not in claude_calls[0]["cmd"]
    assert "--json-schema" in claude_calls[0]["cmd"]
    assert "--effort" in claude_calls[0]["cmd"]
    assert claude_calls[0]["stdin_input"] == "Avalie a vaga"


def test_direct_api_runners_gemini_openai_anthropic(tmp_path: Path, monkeypatch) -> None:
    import httpx
    import src.ai as ai_module

    sample = _sample_analise(nota=89, empresa="API Corp")
    sample_json = sample.model_dump_json()
    captured_requests: list[dict] = []

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.reason_phrase = "OK"
            self.text = str(payload)

        def json(self):
            return self._payload

    def fake_post(url: str, *, headers=None, json=None, timeout=None):
        captured_requests.append({"url": url, "headers": headers or {}, "json": json or {}})
        if "generativelanguage.googleapis.com" in url:
            return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": sample_json}]}}]})
        if "/chat/completions" in url:
            return FakeResponse(200, {"choices": [{"message": {"content": sample_json}}]})
        if "api.anthropic.com" in url:
            return FakeResponse(
                200,
                {"content": [{"type": "tool_use", "name": "emit_structured_output", "input": sample.model_dump()}]},
            )
        raise AssertionError(f"URL inesperada: {url}")

    monkeypatch.setattr(httpx, "post", fake_post)

    # 1. Google Gemini API
    cfg_gemini = replace(
        get_settings(),
        preferences_path=tmp_path / "prefs-g.json",
        ai_provider="gemini_api",
        gemini_api_key="AIza-fake-key",
        gemini_api_model="gemini-2.5-flash",
    )
    out_g = ai_module.run_structured("Prompt teste", AnaliseVaga, cfg_gemini)
    assert out_g.empresa == "API Corp"
    assert captured_requests[-1]["headers"]["x-goog-api-key"] == "AIza-fake-key"
    assert captured_requests[-1]["json"]["generationConfig"]["responseMimeType"] == "application/json"

    # 2. OpenAI API (modelo padrão não envia reasoning_effort; modelo o4 envia)
    cfg_openai = replace(
        get_settings(),
        preferences_path=tmp_path / "prefs-o.json",
        ai_provider="openai_api",
        openai_api_key="sk-fake-key",
        openai_api_model="gpt-4.1-mini",
    )
    out_o = ai_module.run_structured("Prompt teste", AnaliseVaga, cfg_openai, effort="high")
    assert out_o.empresa == "API Corp"
    assert captured_requests[-1]["headers"]["Authorization"] == "Bearer sk-fake-key"
    assert captured_requests[-1]["json"]["response_format"]["json_schema"]["strict"] is True
    assert "reasoning_effort" not in captured_requests[-1]["json"]

    cfg_openai_reasoning = replace(cfg_openai, openai_api_model="o4-mini")
    ai_module.run_structured("Prompt teste", AnaliseVaga, cfg_openai_reasoning, effort="high")
    assert captured_requests[-1]["json"]["reasoning_effort"] == "high"

    # 3. Anthropic API (usa tool_choice forçado)
    cfg_anthropic = replace(
        get_settings(),
        preferences_path=tmp_path / "prefs-a.json",
        ai_provider="anthropic_api",
        anthropic_api_key="sk-ant-fake-key",
        anthropic_api_model="claude-sonnet-4-5",
    )
    out_a = ai_module.run_structured("Prompt teste", AnaliseVaga, cfg_anthropic)
    assert out_a.empresa == "API Corp"
    assert captured_requests[-1]["headers"]["x-api-key"] == "sk-ant-fake-key"
    assert captured_requests[-1]["json"]["tool_choice"] == {"type": "tool", "name": "emit_structured_output"}

    # 4. Erro claro quando falta chave de API
    cfg_missing = replace(cfg_gemini, gemini_api_key="")
    with pytest.raises(AIError, match="GEMINI_API_KEY"):
        ai_module.run_structured("Prompt teste", AnaliseVaga, cfg_missing)


def test_spa_serving_rest_api_and_sse_events(tmp_path: Path, monkeypatch) -> None:
    import json
    import re

    web_module, test_settings, queue = _setup_web(tmp_path, monkeypatch)

    def instant_ai(prompt: str, response_model, cfg, *, effort: str = "low", on_progress=None):
        if response_model is AnaliseVaga:
            return _sample_analise(nota=87, empresa="SPA Corp")
        return _sample_curriculo()

    monkeypatch.setattr(web_module, "run_structured", instant_ai)
    client = TestClient(app)

    # 1. SPA build servido em / e /runs/<id> com assets funcionais
    dist_index = test_settings.project_dir / "frontend" / "dist" / "index.html"
    if dist_index.is_file():
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert '<div id="root"></div>' in root_res.text
        asset_match = re.search(r'src="(/assets/[^"]+)"', root_res.text)
        assert asset_match is not None
        asset_res = client.get(asset_match.group(1))
        assert asset_res.status_code == 200

    # 2. Cria uma vaga e testa GET /api/runs, GET /api/runs/{id} e SSE (/api/events?once=1)
    run_id = create_run(LONG_VAGA_A, _sample_analise(nota=85, empresa="SSE Tech"), test_settings)

    runs_res = client.get("/api/runs")
    assert runs_res.status_code == 200
    assert runs_res.json()["runs"][0]["run_id"] == run_id

    detail_res = client.get(f"/api/runs/{run_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()["run"]
    assert detail["analise"]["empresa"] == "SSE Tech"
    assert detail["vaga_texto"].strip() == LONG_VAGA_A.strip()

    sse_res = client.get("/api/events?once=1")
    assert sse_res.status_code == 200
    assert sse_res.headers["content-type"].startswith("text/event-stream")
    assert "event: status" in sse_res.text
    data_line = next(ln for ln in sse_res.text.splitlines() if ln.startswith("data: "))
    sse_payload = json.loads(data_line.removeprefix("data: "))
    assert sse_payload["runs"][0]["run_id"] == run_id

    # 3. Editar vaga + reanalisar via API REST
    upd = client.post(
        f"/api/runs/{run_id}/update-job",
        data={"vaga_texto": LONG_VAGA_B, "acao": "reanalyze"},
    )
    assert upd.status_code == 202
    assert upd.json()["next_tab"] == "score"
    queue.wait_idle(timeout=5)
    assert load_run(run_id, test_settings).analise.empresa == "SPA Corp"

    # 4. Excluir via DELETE /api/runs/{id}
    del_res = client.delete(f"/api/runs/{run_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_sqlite_indexing_application_tracking_and_excel_csv_export(tmp_path: Path, monkeypatch) -> None:
    import io
    from openpyxl import load_workbook

    web_module, test_settings, _ = _setup_web(tmp_path, monkeypatch)
    client = TestClient(app)

    # Cria 2 vagas e verifica criação automática do banco SQLite em outputs/curriculo-match.db
    id_high = create_run(LONG_VAGA_A, _sample_analise(nota=88, empresa="Nubank"), test_settings)
    id_mid = create_run(LONG_VAGA_B, _sample_analise(nota=62, empresa="Banco Beta"), test_settings)

    db_file = test_settings.outputs_dir / "curriculo-match.db"
    assert db_file.is_file()

    # Rejeita status e URL inválidos
    assert (
        client.patch(f"/api/runs/{id_high}/application", json={"application_status": "invalido"}).status_code
        == 400
    )
    assert (
        client.patch(f"/api/runs/{id_high}/application", json={"application_url": "ftp://errado"}).status_code
        == 400
    )

    # Atualiza funil: salva -> aplicada (preenche applied_at) -> entrevista (preserva applied_at)
    r_applied = client.patch(
        f"/api/runs/{id_high}/application",
        json={
            "application_status": "aplicada",
            "application_url": "https://example.com/jobs/nubank-123",
            "application_notes": "Indicação da equipe de plataforma",
        },
    )
    assert r_applied.status_code == 200
    applied_run = r_applied.json()["run"]
    assert applied_run["application_status"] == "aplicada"
    assert applied_run["applied_at"] is not None
    first_applied_at = applied_run["applied_at"]

    r_interview = client.patch(
        f"/api/runs/{id_high}/application",
        json={"application_status": "entrevista"},
    )
    assert r_interview.status_code == 200
    assert r_interview.json()["run"]["application_status"] == "entrevista"
    assert r_interview.json()["run"]["applied_at"] == first_applied_at

    # Marca a segunda vaga como Devolutiva Negativa
    r_neg = client.patch(
        f"/api/runs/{id_mid}/application",
        json={"application_status": "devolutiva_negativa"},
    )
    assert r_neg.status_code == 200

    # Exporta Excel (.xlsx) completo e valida as 2 abas com openpyxl
    xlsx_res = client.get("/api/applications/export?format=xlsx")
    assert xlsx_res.status_code == 200
    assert "spreadsheetml.sheet" in xlsx_res.headers["content-type"]
    assert "curriculo-match-candidaturas-" in xlsx_res.headers["content-disposition"]

    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == ["Candidaturas", "Resumo do Funil"]
    ws = wb["Candidaturas"]
    assert ws.max_row == 3  # cabeçalho + 2 vagas
    empresas = {ws.cell(row=2, column=1).value, ws.cell(row=3, column=1).value}
    assert empresas == {"Nubank", "Banco Beta"}
    statuses = {ws.cell(row=2, column=6).value, ws.cell(row=3, column=6).value}
    assert statuses == {"Entrevista", "Devolutiva Negativa"}

    # Exporta filtrado apenas por status=entrevista e min_score=75
    filtered_xlsx = client.get("/api/applications/export?status=entrevista&min_score=75&format=xlsx")
    wb_filtered = load_workbook(io.BytesIO(filtered_xlsx.content))
    ws_f = wb_filtered["Candidaturas"]
    assert ws_f.max_row == 2
    assert ws_f.cell(row=2, column=1).value == "Nubank"
    assert ws_f.cell(row=2, column=10).value == "https://example.com/jobs/nubank-123"
    assert ws_f.cell(row=2, column=11).value == "Indicação da equipe de plataforma"

    # Exporta CSV UTF-8 com BOM
    csv_res = client.get("/api/applications/export?format=csv")
    assert csv_res.status_code == 200
    assert csv_res.content.startswith(b"\xef\xbb\xbf")
    csv_text = csv_res.content.decode("utf-8-sig")
    assert "Nubank" in csv_text
    assert "Entrevista" in csv_text
    assert "Devolutiva Negativa" in csv_text

    # Voltar status para 'salva' limpa applied_at
    r_reset = client.patch(
        f"/api/runs/{id_high}/application",
        json={"application_status": "salva"},
    )
    assert r_reset.status_code == 200
    assert r_reset.json()["run"]["applied_at"] is None


def test_performance_caches_sqlite_sync_and_worker_config(tmp_path: Path, monkeypatch) -> None:
    import json
    from src.config import load_effort_preferences, save_effort_preferences
    from src.storage import get_run_summary

    # 1. JOB_MAX_WORKERS respeita clamp (1..4) e fallback
    monkeypatch.setenv("JOB_MAX_WORKERS", "1")
    assert get_settings().job_max_workers == 1
    monkeypatch.setenv("JOB_MAX_WORKERS", "99")
    assert get_settings().job_max_workers == 4
    monkeypatch.setenv("JOB_MAX_WORKERS", "invalido")
    assert get_settings().job_max_workers == 2

    # 2. Cache de preferences.json invalida automaticamente ao alterar ou salvar
    cfg = replace(
        get_settings(),
        outputs_dir=tmp_path / "outputs",
        preferences_path=tmp_path / "preferences.json",
    )
    save_effort_preferences("low", "medium", cfg, ai_provider="agy")
    p1 = load_effort_preferences(cfg)
    p2 = load_effort_preferences(cfg)
    assert p1 is p2  # veio do cache em memória

    save_effort_preferences("high", "low", cfg, ai_provider="codex")
    p3 = load_effort_preferences(cfg)
    assert p3.score_effort == "high"
    assert p3.ai_provider == "codex"

    # 3. set_run_status atualiza SQLite diretamente (preservando fallback Analisando... -> Pendente)
    run_id = create_pending_run(LONG_VAGA_A, cfg, empresa="")
    s_queued = get_run_summary(run_id, cfg)
    assert s_queued is not None
    assert s_queued.empresa == "Analisando..."

    set_run_status(run_id, "analyzing", cfg, progress_percent=60, progress_message="Meio caminho")
    s_mid = get_run_summary(run_id, cfg)
    assert s_mid is not None
    assert s_mid.progress_percent == 60
    assert s_mid.progress_message == "Meio caminho"
    assert s_mid.empresa == "Analisando..."

    set_run_status(run_id, "error", cfg, progress_percent=0, error_message="Falhou")
    s_err = get_run_summary(run_id, cfg)
    assert s_err is not None
    assert s_err.status == "error"
    assert s_err.empresa == "Pendente"

    # 4. Backfill detecta pasta criada externamente em outputs/ mesmo após cache de sync aquecido
    assert len(list_runs(cfg)) == 1
    manual_folder = cfg.outputs_dir / "2027-01-01_120000-manual-vaga"
    manual_folder.mkdir(parents=True)
    (manual_folder / "vaga.txt").write_text(LONG_VAGA_B, encoding="utf-8")
    (manual_folder / "meta.json").write_text(
        json.dumps({"run_id": manual_folder.name, "status": "ready", "label": "Manual Dev"}),
        encoding="utf-8",
    )
    after_manual = list_runs(cfg)
    assert {r.run_id for r in after_manual} == {run_id, manual_folder.name}
