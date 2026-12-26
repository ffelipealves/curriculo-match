from __future__ import annotations

import csv
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.db import (
    APPLICATION_STATUS_LABELS,
    VALID_APPLICATION_STATUSES,
    ApplicationStatus,
)
from src.storage import RunSummary

_VERDICT_LABELS = {
    "forte": "Forte",
    "medio": "Médio",
    "fraco": "Fraco",
}

_STATUS_FILLS: dict[ApplicationStatus, tuple[str, str]] = {
    "salva": ("F1F5F9", "475569"),
    "aplicada": ("DBEAFE", "1D4ED8"),
    "testes": ("EDE9FE", "6D28D9"),
    "entrevista": ("FEF3C7", "B45309"),
    "devolutiva_positiva": ("DCFCE7", "15803D"),
    "devolutiva_negativa": ("FEE2E2", "B91C1C"),
}

_VERDICT_FILLS: dict[str, tuple[str, str]] = {
    "forte": ("DCFCE7", "15803D"),
    "medio": ("FEF3C7", "B45309"),
    "fraco": ("FEE2E2", "B91C1C"),
}

_HEADERS = [
    "Empresa",
    "Cargo",
    "Idioma",
    "Score (0-100)",
    "Veredito",
    "Status da Candidatura",
    "Data da Candidatura",
    "Última Atualização",
    "Currículo PDF",
    "Link da Vaga",
    "Anotações",
    "Analisada em",
]


def export_filename(fmt: str = "xlsx") -> str:
    date_tag = datetime.now().strftime("%Y-%m-%d")
    ext = "csv" if fmt == "csv" else "xlsx"
    return f"curriculo-match-candidaturas-{date_tag}.{ext}"


def _row_values(run: RunSummary) -> list[object]:
    return [
        run.empresa,
        run.cargo,
        (run.idioma_vaga or "").upper(),
        run.nota_geral if run.nota_geral is not None else "",
        _VERDICT_LABELS.get(run.veredito or "", ""),
        APPLICATION_STATUS_LABELS.get(run.application_status, "Salva"),
        run.applied_at or "",
        run.application_updated_at or "",
        "Sim" if run.has_resume else "Não",
        run.application_url or "",
        run.application_notes or "",
        run.created_at or "",
    ]


def build_applications_csv(runs: list[RunSummary]) -> bytes:
    """Gera CSV UTF-8 com BOM (abre diretamente com acentos no Excel e Google Sheets)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_HEADERS)
    for run in runs:
        writer.writerow(_row_values(run))
    return buf.getvalue().encode("utf-8-sig")


def build_applications_xlsx(runs: list[RunSummary]) -> bytes:
    """Gera planilha Excel (.xlsx) estilizada com aba de Candidaturas e Resumo do Funil."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Candidaturas"

    thin_side = Side(style="thin", color="DBE3EE")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="0F172A")
    link_font = Font(name="Calibri", size=10, color="0284C7", underline="single")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    # Cabeçalho
    ws.append(_HEADERS)
    ws.row_dimensions[1].height = 26
    for col_idx in range(1, len(_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")
        cell.border = cell_border

    # Linhas de dados
    for row_num, run in enumerate(runs, start=2):
        values = _row_values(run)
        ws.append(values)
        ws.row_dimensions[row_num].height = 22
        is_zebra = row_num % 2 == 1

        for col_idx in range(1, len(_HEADERS) + 1):
            cell = ws.cell(row=row_num, column=col_idx)
            cell.font = body_font
            cell.border = cell_border
            cell.alignment = Alignment(
                horizontal="center" if col_idx in (3, 4, 5, 9) else "left",
                vertical="center",
                wrap_text=(col_idx == 11),
            )
            if is_zebra:
                cell.fill = zebra_fill

        # Cor condicional para Veredito (col 5)
        if run.veredito in _VERDICT_FILLS:
            bg, fg = _VERDICT_FILLS[run.veredito]
            v_cell = ws.cell(row=row_num, column=5)
            v_cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
            v_cell.font = Font(name="Calibri", size=10, bold=True, color=fg)

        # Cor condicional para Status da Candidatura (col 6)
        st_bg, st_fg = _STATUS_FILLS.get(run.application_status, ("F1F5F9", "475569"))
        st_cell = ws.cell(row=row_num, column=6)
        st_cell.fill = PatternFill(start_color=st_bg, end_color=st_bg, fill_type="solid")
        st_cell.font = Font(name="Calibri", size=10, bold=True, color=st_fg)
        st_cell.alignment = Alignment(horizontal="center", vertical="center")

        # Hyperlink clicável (col 10)
        if run.application_url.startswith(("http://", "https://")):
            url_cell = ws.cell(row=row_num, column=10)
            url_cell.hyperlink = run.application_url
            url_cell.font = link_font

    ws.freeze_panes = "A2"
    last_col_letter = get_column_letter(len(_HEADERS))
    ws.auto_filter.ref = f"A1:{last_col_letter}{max(1, len(runs) + 1)}"

    # Largura automática com limites confortáveis
    min_widths = [18, 28, 9, 13, 12, 22, 18, 18, 14, 28, 34, 18]
    max_widths = [32, 42, 10, 14, 14, 24, 20, 20, 15, 42, 50, 20]
    for col_idx in range(1, len(_HEADERS) + 1):
        col_letter = get_column_letter(col_idx)
        longest = max(
            (len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, len(runs) + 2)),
            default=10,
        )
        width = max(min_widths[col_idx - 1], min(max_widths[col_idx - 1], longest + 3))
        ws.column_dimensions[col_letter].width = width

    # Aba 2: Resumo do Funil
    summary_ws = wb.create_sheet(title="Resumo do Funil")
    summary_headers = ["Etapa", "Quantidade", "% do Total", "Score Médio"]
    summary_ws.append(summary_headers)
    summary_ws.row_dimensions[1].height = 26
    for col_idx in range(1, 5):
        cell = summary_ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left" if col_idx == 1 else "center", vertical="center")
        cell.border = cell_border

    total_runs = len(runs)
    for row_idx, status_key in enumerate(VALID_APPLICATION_STATUSES, start=2):
        group = [r for r in runs if r.application_status == status_key]
        count = len(group)
        pct = f"{round((count / total_runs) * 100)}%" if total_runs else "0%"
        scores = [r.nota_geral for r in group if r.nota_geral is not None]
        avg_score = round(sum(scores) / len(scores), 1) if scores else "-"
        summary_ws.append([APPLICATION_STATUS_LABELS[status_key], count, pct, avg_score])
        summary_ws.row_dimensions[row_idx].height = 22
        bg, fg = _STATUS_FILLS[status_key]
        for col_idx in range(1, 5):
            cell = summary_ws.cell(row=row_idx, column=col_idx)
            cell.border = cell_border
            cell.alignment = Alignment(horizontal="left" if col_idx == 1 else "center", vertical="center")
            if col_idx == 1:
                cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
                cell.font = Font(name="Calibri", size=10, bold=True, color=fg)
            else:
                cell.font = body_font

    # Linha de Total Geral + Candidaturas Enviadas
    total_row = len(VALID_APPLICATION_STATUSES) + 2
    all_scores = [r.nota_geral for r in runs if r.nota_geral is not None]
    avg_all = round(sum(all_scores) / len(all_scores), 1) if all_scores else "-"
    summary_ws.append(["Total Geral", total_runs, "100%" if total_runs else "0%", avg_all])
    summary_ws.row_dimensions[total_row].height = 24
    total_fill = PatternFill(start_color="EDF3FA", end_color="EDF3FA", fill_type="solid")
    total_font = Font(name="Calibri", size=10, bold=True, color="1E3A5F")
    for col_idx in range(1, 5):
        cell = summary_ws.cell(row=total_row, column=col_idx)
        cell.fill = total_fill
        cell.font = total_font
        cell.border = cell_border
        cell.alignment = Alignment(horizontal="left" if col_idx == 1 else "center", vertical="center")

    applied_count = sum(1 for r in runs if r.application_status != "salva")
    applied_row = total_row + 1
    summary_ws.append(
        [
            "Total Aplicadas (em funil)",
            applied_count,
            f"{round((applied_count / total_runs) * 100)}%" if total_runs else "0%",
            "-",
        ]
    )
    summary_ws.row_dimensions[applied_row].height = 22
    for col_idx in range(1, 5):
        cell = summary_ws.cell(row=applied_row, column=col_idx)
        cell.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
        cell.border = cell_border
        cell.alignment = Alignment(horizontal="left" if col_idx == 1 else "center", vertical="center")

    summary_ws.column_dimensions["A"].width = 28
    summary_ws.column_dimensions["B"].width = 14
    summary_ws.column_dimensions["C"].width = 14
    summary_ws.column_dimensions["D"].width = 14

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
