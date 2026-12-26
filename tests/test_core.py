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

    # 3. Na Home, os itens em análise inicial aparecem bloqueados (is-locked) na sidebar
    home_html = client.get("/").text
    assert 'class="history-item  is-locked"' in home_html
    assert 'aria-disabled="true"' in home_html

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

    cover_tab = client.get(f"/runs/{run_id}?tab=cover")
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

    gaps_tab = client.get(f"/runs/{run_id}?tab=gaps")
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

    # Salva Score=high e Currículo=low
    save = client.post("/api/preferences", data={"score_effort": "high", "tailor_effort": "low"})
    assert save.status_code == 200
    assert save.json()["score_effort"] == "high"
    assert save.json()["tailor_effort"] == "low"
    assert save.json()["score_model"].endswith("-high")
    assert save.json()["tailor_model"].endswith("-low")

    # Confirma que a Home reflete as preferências e que os workers usam os esforços salvos
    assert "High / Low" in client.get("/").text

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

    # 1. Inicialmente sem pdf_output_dir -> folders_ready=False e página sinaliza modal
    pref0 = client.get("/api/preferences").json()
    assert pref0["pdf_output_dir"] == ""
    assert pref0["folders_ready"] is False
    home_html = client.get("/").text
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
    assert 'data-folders-ready="1"' in client.get("/").text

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
    detail_html = client.get(f"/runs/{run_id}?tab=curriculo").text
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
