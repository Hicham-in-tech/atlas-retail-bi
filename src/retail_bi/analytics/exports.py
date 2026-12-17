"""Export builders: CSV for Excel-FR, a multi-sheet workbook and a printable HTML report.

Pure functions (data in, bytes/str out) so they are unit-tested without Streamlit. The report is one
self-contained accessible HTML file (``lang="fr"``, heading hierarchy, table captions and scoped headers,
print stylesheet): "Imprimer -> Enregistrer en PDF" in any browser gives the monthly PDF.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html import escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

_SHEET_MAX = 31


def to_csv_fr(frame: pd.DataFrame) -> bytes:
    """Semicolon + UTF-8 BOM + decimal comma: opens correctly in French Excel by double click."""
    return frame.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


def build_workbook(sheets: Mapping[str, pd.DataFrame], readme: Sequence[tuple[str, str]]) -> bytes:
    """One sheet per frame (bold frozen header, fitted widths) after a 'Lisez-moi' sheet describing the scope."""
    wb = Workbook()
    info = wb.active
    assert info is not None
    info.title = "Lisez-moi"
    for row in readme:
        info.append(list(row))
    for cell in info["A"]:
        cell.font = Font(bold=True)
    info.column_dimensions["A"].width = 26
    info.column_dimensions["B"].width = 80
    header_fill = PatternFill("solid", fgColor="DCE9FA")
    for name, frame in sheets.items():
        ws = wb.create_sheet(name[:_SHEET_MAX])
        ws.append([str(c) for c in frame.columns])
        for record in frame.itertuples(index=False):
            ws.append([None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in record])
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
        ws.freeze_panes = "A2"
        for idx, column in enumerate(frame.columns, start=1):
            longest = max([len(str(column)), *(len(str(v)) for v in frame[column].head(200))], default=8)
            ws.column_dimensions[get_column_letter(idx)].width = min(48, longest + 3)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@dataclass(frozen=True, slots=True)
class ReportKpi:
    label: str
    value: str
    delta: str | None


_CSS = """
body{font-family:system-ui,'Segoe UI',Roboto,sans-serif;color:#191919;margin:2rem auto;max-width:960px;padding:0 1rem;line-height:1.5}
h1{font-size:1.9rem;margin-bottom:.2rem} h2{font-size:1.3rem;margin-top:2rem;border-bottom:2px solid #257de0;padding-bottom:.2rem}
.scope{color:#4d4d4d} table{border-collapse:collapse;width:100%;margin:.8rem 0;font-variant-numeric:tabular-nums}
caption{text-align:left;font-weight:600;padding:.3rem 0} th,td{border:1px solid #c2c2c2;padding:.4rem .6rem;text-align:right}
th{background:#eef4fc} th[scope=row],td:first-child,th:first-child{text-align:left}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem;padding:0;list-style:none}
.kpis li{border:1px solid #c2c2c2;border-radius:10px;padding:.7rem}.kpis b{display:block;font-size:1.4rem}
.delta{color:#4d4d4d;font-size:.9rem}
.sev{font-weight:700} .critical{color:#a31d1e}.warning{color:#7a5200}.info{color:#14407c}
footer{margin-top:2.5rem;color:#4d4d4d;font-size:.85rem}
@media print{body{margin:0;max-width:none}h2{break-after:avoid}table{break-inside:avoid}}
@media(max-width:700px){.kpis{grid-template-columns:repeat(2,1fr)}}
"""

_SEVERITY_LABEL = {"critical": "Critique", "warning": "Attention", "info": "Information"}


def _table(caption: str, frame: pd.DataFrame) -> str:
    head = "".join(f'<th scope="col">{escape(str(c))}</th>' for c in frame.columns)
    rows = []
    for record in frame.itertuples(index=False):
        cells = "".join(f"<td>{escape(str(v))}</td>" for v in record)
        rows.append(f"<tr>{cells}</tr>")
    return f"<table><caption>{escape(caption)}</caption><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def build_report_html(*, title: str, scope: str, generated: str, snapshot: str, kpis: Sequence[ReportKpi],
                      alerts: Sequence[tuple[str, str, str]], takeaways: Sequence[str],
                      tables: Mapping[str, pd.DataFrame]) -> str:
    """``alerts`` items are ``(severity, title, detail)``; ``takeaways`` are trusted HTML snippets built in-app."""
    kpi_html = "".join(
        f"<li><span>{escape(k.label)}</span><b>{escape(k.value)}</b>"
        f"<span class='delta'>{escape(k.delta) if k.delta else 'Pas de période comparable'}</span></li>" for k in kpis)
    alert_html = "".join(
        f"<li><span class='sev {escape(sev)}'>{_SEVERITY_LABEL.get(sev, sev)} :</span> <b>{escape(name)}</b> — {escape(detail)}</li>"
        for sev, name, detail in alerts) or "<li>Aucun signal à signaler sur cette sélection.</li>"
    note_html = "".join(f"<li>{t}</li>" for t in takeaways)
    table_html = "".join(_table(name, frame) for name, frame in tables.items())
    return (
        f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(title)}</title><style>{_CSS}</style></head><body><main>"
        f"<h1>{escape(title)}</h1><p class='scope'>{escape(scope)}</p>"
        f"<h2>Indicateurs clés</h2><ul class='kpis'>{kpi_html}</ul>"
        f"<h2>Signaux à surveiller</h2><ul>{alert_html}</ul>"
        f"<h2>À retenir</h2><ul>{note_html}</ul>{table_html}"
        f"<footer>Généré le {escape(generated)} · Snapshot {escape(snapshot)} · Atlas Retail BI. "
        f"Montants en dirhams (MAD), arrondis au centime ligne par ligne.</footer></main></body></html>"
    )
