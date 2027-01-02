from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

ApplicationStatus = Literal[
    "salva",
    "aplicada",
    "testes",
    "entrevista",
    "devolutiva_positiva",
    "devolutiva_negativa",
]

VALID_APPLICATION_STATUSES: tuple[ApplicationStatus, ...] = (
    "salva",
    "aplicada",
    "testes",
    "entrevista",
    "devolutiva_positiva",
    "devolutiva_negativa",
)

APPLICATION_STATUS_LABELS: dict[ApplicationStatus, str] = {
    "salva": "Salva",
    "aplicada": "Aplicada",
    "testes": "Testes",
    "entrevista": "Entrevista",
    "devolutiva_positiva": "Devolutiva Positiva",
    "devolutiva_negativa": "Devolutiva Negativa",
}

DB_FILENAME = "curriculo-match.db"

_db_lock = threading.Lock()
_initialized_paths: set[tuple[Path, tuple[int, int]]] = set()
_thread_local = threading.local()
_MAX_THREAD_CONNS = 4

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ready',
    progress_percent INTEGER NOT NULL DEFAULT 0,
    progress_message TEXT NOT NULL DEFAULT '',
    started_at REAL,
    error_message TEXT,
    empresa TEXT NOT NULL DEFAULT '',
    cargo TEXT NOT NULL DEFAULT '',
    idioma_vaga TEXT NOT NULL DEFAULT '',
    nota_geral INTEGER,
    veredito TEXT,
    has_analysis INTEGER NOT NULL DEFAULT 0,
    has_resume INTEGER NOT NULL DEFAULT 0,
    pdf_pages INTEGER,
    application_status TEXT NOT NULL DEFAULT 'salva',
    applied_at TEXT,
    application_updated_at TEXT,
    application_url TEXT NOT NULL DEFAULT '',
    application_notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_runs_app_status ON runs(application_status);
CREATE INDEX IF NOT EXISTS idx_runs_nota ON runs(nota_geral);
"""


def normalize_application_status(value: str | None) -> ApplicationStatus:
    cleaned = (value or "").strip().lower()
    if cleaned in VALID_APPLICATION_STATUSES:
        return cleaned  # type: ignore[return-value]
    return "salva"


def format_now_br() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


def db_path_for(outputs_dir: Path) -> Path:
    return outputs_dir / DB_FILENAME


def _file_identity(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return (st.st_dev, st.st_ino)
    except OSError:
        return None


def _get_connection(outputs_dir: Path) -> sqlite3.Connection:
    """Retorna conexão SQLite reutilizável por thread, reabrindo automaticamente se o arquivo mudar."""
    outputs_dir.mkdir(parents=True, exist_ok=True)
    path = db_path_for(outputs_dir).resolve()
    ident = _file_identity(path)

    conns: dict[Path, tuple[tuple[int, int] | None, sqlite3.Connection]] = getattr(
        _thread_local, "conns", None
    )
    if conns is None:
        conns = {}
        _thread_local.conns = conns

    cached = conns.get(path)
    if cached is not None:
        cached_ident, cached_conn = cached
        if ident is not None and cached_ident == ident:
            return cached_conn
        conns.pop(path, None)
        try:
            cached_conn.close()
        except sqlite3.Error:
            pass

    if len(conns) >= _MAX_THREAD_CONNS:
        oldest_key = next(iter(conns))
        _, oldest_conn = conns.pop(oldest_key)
        try:
            oldest_conn.close()
        except sqlite3.Error:
            pass

    conn = sqlite3.connect(str(path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=15000;")
    conns[path] = (_file_identity(path), conn)
    return conn


def ensure_db(outputs_dir: Path) -> Path:
    """Garante que o banco SQLite e o schema existam para `outputs_dir`."""
    path = db_path_for(outputs_dir).resolve()
    ident = _file_identity(path)
    if ident is not None and (path, ident) in _initialized_paths:
        return path
    with _db_lock:
        ident = _file_identity(path)
        if ident is not None and (path, ident) in _initialized_paths:
            return path
        conn = _get_connection(outputs_dir)
        conn.executescript(_SCHEMA_SQL)
        conn.commit()
        new_ident = _file_identity(path)
        if new_ident is not None:
            _initialized_paths.add((path, new_ident))
    return path


def upsert_run_row(outputs_dir: Path, row: dict[str, Any]) -> None:
    """Insere ou atualiza um registro indexado na tabela `runs`."""
    ensure_db(outputs_dir)
    app_status = normalize_application_status(row.get("application_status"))
    params = (
        str(row["run_id"]),
        str(row.get("created_at") or ""),
        str(row.get("updated_at") or ""),
        str(row.get("status") or "ready"),
        int(row.get("progress_percent") or 0),
        str(row.get("progress_message") or ""),
        row.get("started_at"),
        row.get("error_message"),
        str(row.get("empresa") or ""),
        str(row.get("cargo") or ""),
        str(row.get("idioma_vaga") or ""),
        row.get("nota_geral"),
        row.get("veredito"),
        1 if row.get("has_analysis") else 0,
        1 if row.get("has_resume") else 0,
        row.get("pdf_pages"),
        app_status,
        row.get("applied_at"),
        row.get("application_updated_at"),
        str(row.get("application_url") or ""),
        str(row.get("application_notes") or ""),
    )
    with _db_lock:
        conn = _get_connection(outputs_dir)
        conn.execute(
            """
            INSERT INTO runs (
                run_id, created_at, updated_at, status, progress_percent,
                progress_message, started_at, error_message, empresa, cargo,
                idioma_vaga, nota_geral, veredito, has_analysis, has_resume,
                pdf_pages, application_status, applied_at, application_updated_at,
                application_url, application_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                created_at = excluded.created_at,
                updated_at = excluded.updated_at,
                status = excluded.status,
                progress_percent = excluded.progress_percent,
                progress_message = excluded.progress_message,
                started_at = excluded.started_at,
                error_message = excluded.error_message,
                empresa = excluded.empresa,
                cargo = excluded.cargo,
                idioma_vaga = excluded.idioma_vaga,
                nota_geral = excluded.nota_geral,
                veredito = excluded.veredito,
                has_analysis = excluded.has_analysis,
                has_resume = excluded.has_resume,
                pdf_pages = excluded.pdf_pages,
                application_status = excluded.application_status,
                applied_at = excluded.applied_at,
                application_updated_at = excluded.application_updated_at,
                application_url = excluded.application_url,
                application_notes = excluded.application_notes
            """,
            params,
        )
        conn.commit()


def update_run_status_row(
    outputs_dir: Path,
    run_id: str,
    *,
    status: str,
    updated_at: str,
    progress_percent: int,
    progress_message: str,
    started_at: float | None,
    error_message: str | None,
    fallback_empresa: str,
) -> bool:
    """Atualiza apenas campos de status/progresso no SQLite sem reler analise.json do disco."""
    ensure_db(outputs_dir)
    with _db_lock:
        conn = _get_connection(outputs_dir)
        cur = conn.execute(
            """
            UPDATE runs
            SET status = ?,
                updated_at = ?,
                progress_percent = ?,
                progress_message = ?,
                started_at = ?,
                error_message = ?,
                empresa = CASE
                    WHEN has_analysis = 0 AND empresa IN ('Analisando...', 'Pendente')
                    THEN ?
                    ELSE empresa
                END
            WHERE run_id = ?
            """,
            (
                status,
                updated_at,
                progress_percent,
                progress_message,
                started_at,
                error_message,
                fallback_empresa,
                run_id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_run_row(outputs_dir: Path, run_id: str) -> None:
    path = db_path_for(outputs_dir)
    if not path.exists():
        return
    with _db_lock:
        conn = _get_connection(outputs_dir)
        conn.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
        conn.commit()


def get_indexed_run_ids(outputs_dir: Path) -> set[str]:
    ensure_db(outputs_dir)
    conn = _get_connection(outputs_dir)
    rows = conn.execute("SELECT run_id FROM runs").fetchall()
    return {str(r["run_id"]) for r in rows}


def get_run_row(outputs_dir: Path, run_id: str) -> dict[str, Any] | None:
    """Busca uma única linha pelo run_id sem varrer a tabela inteira."""
    ensure_db(outputs_dir)
    conn = _get_connection(outputs_dir)
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row) if row is not None else None


def query_run_rows(
    outputs_dir: Path,
    *,
    application_status: str | None = None,
    query: str | None = None,
    min_score: int | None = None,
) -> list[dict[str, Any]]:
    """Consulta otimizada no SQLite ordenada do run_id mais recente ao mais antigo."""
    ensure_db(outputs_dir)
    clauses: list[str] = []
    args: list[Any] = []

    if application_status:
        st = application_status.strip().lower()
        if st == "active":
            clauses.append("application_status != 'salva'")
        elif st in VALID_APPLICATION_STATUSES:
            clauses.append("application_status = ?")
            args.append(st)

    if query and query.strip():
        like = f"%{query.strip().lower()}%"
        clauses.append(
            "(LOWER(empresa) LIKE ? OR LOWER(cargo) LIKE ? OR LOWER(application_notes) LIKE ?)"
        )
        args.extend([like, like, like])

    if min_score is not None:
        clauses.append("nota_geral IS NOT NULL AND nota_geral >= ?")
        args.append(int(min_score))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM runs {where_sql} ORDER BY run_id DESC"

    conn = _get_connection(outputs_dir)
    rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]
