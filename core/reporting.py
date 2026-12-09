"""Report generation: safe CSV exports and a self-contained HTML report.

The HTML report has no external dependencies (no JavaScript, no CDN), so it
opens offline and prints cleanly. To get a PDF, open the report in a browser
and use *Print → Save as PDF* (documented decision: a native PDF generator
would add a heavy dependency for little benefit).
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from core import __version__
from core.ab_testing import ABTestResult
from core.bottlenecks import BottleneckReport
from core.formatting import fmt_duration, fmt_int, fmt_pct, fmt_pp, fmt_pvalue, is_missing
from core.funnel_engine import FunnelResult
from core.i18n import t
from core.insights import Insight
from core.segmentation import SegmentComparison
from core.validation import ValidationReport

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


# --------------------------------------------------------------------------- CSV

def sanitize_cell(value: object) -> object:
    """Neutralise spreadsheet formula injection in a single text cell.

    Text starting with ``= + - @`` or a control character is prefixed with an
    apostrophe so spreadsheet programs show it as text instead of evaluating
    it. Numbers are left untouched (negative numbers stay numeric).
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def sanitize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [sanitize_cell(str(c)) for c in out.columns]
    for col in out.columns:
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(sanitize_cell)
    return out


def to_safe_csv(df: pd.DataFrame) -> bytes:
    """CSV bytes (UTF-8 with BOM for Excel) protected against formula injection."""
    return sanitize_dataframe(df).to_csv(index=False).encode("utf-8-sig")


# --------------------------------------------------------------------------- HTML

@dataclass
class ReportContent:
    lang: str
    dataset_name: str
    is_synthetic: bool
    source_description: str
    date_range: str
    filters_description: str
    validation: ValidationReport | None
    result: FunnelResult
    bottlenecks: BottleneckReport
    insights: list[Insight]
    segment_comparisons: list[SegmentComparison] = field(default_factory=list)
    retention_summary: pd.DataFrame | None = None
    retention_mode: str = "exact"
    retention_activity: str = ""
    ab_result: ABTestResult | None = None
    ab_labels: tuple[str, str] = ("A", "B")
    total_users: int = 0
    total_events: int = 0


def _esc(value: object) -> str:
    return html.escape("" if is_missing(value) else str(value))


def _table(headers: list[str], rows: list[list[str]], numeric_from: int = 1) -> str:
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body = []
    for row in rows:
        cells = "".join(
            f"<td class='{'num' if i >= numeric_from else ''}'>{_esc(v)}</td>" for i, v in enumerate(row)
        )
        body.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


CSS = """
body{font-family:'Segoe UI',Inter,Arial,sans-serif;color:#1f2937;margin:0;background:#f5f7fb}
.page{max-width:980px;margin:0 auto;padding:32px 40px;background:#fff}
h1{font-size:26px;margin:0;color:#111827}h2{font-size:18px;margin:32px 0 10px;color:#1e3a8a;border-bottom:2px solid #e5e7eb;padding-bottom:6px}
h3{font-size:15px;margin:18px 0 6px}
.sub{color:#6b7280;margin:4px 0 0}.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600}
.synthetic{background:#fef3c7;color:#92400e}.real{background:#dbeafe;color:#1e40af}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}th{background:#f3f4f6;text-align:left;padding:6px 8px;border-bottom:1px solid #d1d5db}
td{padding:6px 8px;border-bottom:1px solid #e5e7eb}td.num{text-align:right;font-variant-numeric:tabular-nums}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0}.kpi{border:1px solid #e5e7eb;border-radius:8px;padding:10px}
.kpi .v{font-size:20px;font-weight:700;color:#111827}.kpi .l{font-size:12px;color:#6b7280}
.bar-row{display:flex;align-items:center;gap:8px;margin:4px 0;font-size:13px}.bar-label{width:160px}
.bar{height:18px;background:#4f46e5;border-radius:3px}.bar.bottleneck{background:#dc2626}
.insight{border:1px solid #e5e7eb;border-left:5px solid #9ca3af;border-radius:6px;padding:10px 14px;margin:10px 0;page-break-inside:avoid}
.insight.high{border-left-color:#dc2626}.insight.medium{border-left-color:#f59e0b}.insight.low{border-left-color:#10b981}
.insight h3{margin:0 0 4px}.meta{font-size:12px;color:#6b7280}ul{margin:4px 0 4px 18px;padding:0}
.note{background:#f9fafb;border:1px solid #e5e7eb;border-radius:6px;padding:10px;font-size:13px}
footer{margin-top:32px;font-size:12px;color:#6b7280}
@media print{body{background:#fff}.page{padding:0;max-width:none}h2{page-break-after:avoid}}
"""


def build_html_report(c: ReportContent) -> str:
    L = c.lang
    r = c.result
    k = len(r.config.stages)
    entity = t("word.sessions" if r.config.entity == "session" else "word.users", L)
    parts: list[str] = []

    badge = (f"<span class='badge synthetic'>{_esc(t('report.synthetic_badge', L))}</span>" if c.is_synthetic
             else f"<span class='badge real'>{_esc(t('report.uploaded_badge', L))}</span>")
    parts.append(f"<h1>{_esc(t('report.title', L))}</h1>"
                 f"<p class='sub'>{_esc(c.dataset_name)} &nbsp;{badge}</p>"
                 f"<p class='sub'>{_esc(t('report.generated', L))}: {datetime.now():%Y-%m-%d %H:%M} · "
                 f"Funnel Detective v{__version__}</p>")
    if c.is_synthetic:
        parts.append(f"<p class='note'>{_esc(t('report.synthetic_note', L))}</p>")

    # 1. Dataset
    parts.append(f"<h2>1. {_esc(t('report.sec.dataset', L))}</h2>")
    rows = [
        [t("report.source", L), c.source_description],
        [t("report.date_range", L), c.date_range],
        [t("report.filters", L), c.filters_description],
        [t("report.users_in_selection", L), fmt_int(c.total_users)],
        [t("report.events_in_selection", L), fmt_int(c.total_events)],
    ]
    if c.validation is not None:
        v = c.validation
        rows += [
            [t("report.rows_loaded", L), fmt_int(v.input_rows)],
            [t("report.rows_removed", L), fmt_int(v.removed_rows)],
            [t("dq.invalid_timestamps", L), fmt_int(v.invalid_timestamps)],
            [t("dq.duplicates", L), fmt_int(v.exact_duplicate_rows + v.duplicate_event_ids)],
            [t("dq.missing_required", L), fmt_int(v.rows_missing_required_values)],
        ]
    parts.append(_table([t("report.field", L), t("report.value", L)], rows, numeric_from=9))

    # 2. Funnel configuration and metrics
    parts.append(f"<h2>2. {_esc(t('report.sec.funnel', L))}</h2>")
    window = (t("insight.window_none", L) if r.config.window is None
              else fmt_duration(r.config.window.total_seconds()))
    parts.append(f"<p>{_esc(t('report.stages', L))}: <b>{_esc(' → '.join(r.config.stages))}</b><br>"
                 f"{_esc(t('report.window', L))}: <b>{_esc(window)}</b> · "
                 f"{_esc(t('report.entity', L))}: <b>{_esc(entity)}</b></p>")
    parts.append("<div class='kpis'>" + "".join(
        f"<div class='kpi'><div class='v'>{_esc(v)}</div><div class='l'>{_esc(lbl)}</div></div>" for lbl, v in [
            (t("metric.entered", L), fmt_int(r.n_entered)),
            (t("metric.converted", L), fmt_int(r.n_converted)),
            (t("metric.overall_conversion", L), fmt_pct(r.overall_conversion)),
            (t("metric.median_time_to_convert", L), fmt_duration(r.median_time_to_convert)),
        ]) + "</div>")
    bottleneck_step = c.bottlenecks.highest_drop_off["from_step"] + 1 if c.bottlenecks.highest_drop_off else None
    max_n = max(int(r.stages["entities"].max()), 1) if len(r.stages) else 1
    for _, s in r.stages.iterrows():
        width = 100 * s["entities"] / max_n
        cls = "bar bottleneck" if s["step"] == bottleneck_step else "bar"
        parts.append(f"<div class='bar-row'><div class='bar-label'>{int(s['step'])}. {_esc(s['stage'])}</div>"
                     f"<div class='{cls}' style='width:{width * 0.6:.1f}%'></div>"
                     f"<div>{fmt_int(s['entities'])} ({fmt_pct(s['conversion_from_start'])})</div></div>")
    parts.append(_table(
        [t("col.transition", L), t("col.entered", L), t("col.converted", L), t("col.conversion", L),
         t("col.drop_off", L), t("col.lost", L), t("col.median_time", L)],
        [[tr["transition"], fmt_int(tr["entered"]), fmt_int(tr["converted"]), fmt_pct(tr["conversion_rate"]),
          fmt_pct(tr["drop_off_rate"]), fmt_int(tr["lost"]), fmt_duration(tr["median_seconds"])]
         for _, tr in r.transitions.iterrows()]))

    # 3. Bottlenecks
    parts.append(f"<h2>3. {_esc(t('report.sec.bottlenecks', L))}</h2><ul>")
    b = c.bottlenecks
    if b.highest_drop_off:
        parts.append(f"<li>{_esc(t('bn.highest_drop', L))}: <b>{_esc(b.highest_drop_off['transition'])}</b> — "
                     f"{fmt_pct(b.highest_drop_off['drop_off_rate'])}</li>")
    if b.largest_absolute_loss:
        parts.append(f"<li>{_esc(t('bn.largest_loss', L))}: <b>{_esc(b.largest_absolute_loss['transition'])}</b> — "
                     f"{fmt_int(b.largest_absolute_loss['lost'])} {_esc(entity)}</li>")
    if b.slow_transitions:
        slow = ", ".join(f"{s['transition']} ({fmt_duration(s['median_seconds'])})" for s in b.slow_transitions)
        parts.append(f"<li>{_esc(t('bn.slow', L))}: {_esc(slow)}</li>")
    else:
        parts.append(f"<li>{_esc(t('bn.slow', L))}: {_esc(t('bn.none', L))}</li>")
    for tc in (b.trend_change, b.transition_trend_change):
        if tc is None:
            continue
        scope = tc.scope or t("insight.affected.whole_funnel", L)
        parts.append(f"<li>{_esc(t('bn.trend', L))} ({_esc(scope)}): {fmt_pct(tc.first_rate)} ({_esc(tc.first_period)}) → "
                     f"{fmt_pct(tc.second_rate)} ({_esc(tc.second_period)}), {fmt_pp(tc.change)}, "
                     f"p = {fmt_pvalue(tc.p_value)}</li>")
    parts.append("</ul>")

    # 4. Segments
    parts.append(f"<h2>4. {_esc(t('report.sec.segments', L))}</h2>")
    if not c.segment_comparisons:
        parts.append(f"<p>{_esc(t('report.not_available', L))}</p>")
    for comp in c.segment_comparisons:
        parts.append(f"<h3>{_esc(t(f'dim.{comp.dimension}', L))}</h3>")
        parts.append(_table(
            [t("col.segment", L), t("col.entities", L), t("col.converted", L), t("col.conversion", L),
             t("col.ci", L), t("col.diff_vs_rest", L), t("col.p_adjusted", L), t("col.sample", L)],
            [[row["segment"], fmt_int(row["entities"]), fmt_int(row["converted"]), fmt_pct(row["conversion_rate"]),
              f"{fmt_pct(row['ci_low'])} – {fmt_pct(row['ci_high'])}", fmt_pp(row["difference_vs_rest"]),
              fmt_pvalue(row["p_adjusted"]), t(f"sample.{row['sample_flag']}", L)]
             for _, row in comp.table.iterrows()]))

    # 5. Retention
    parts.append(f"<h2>5. {_esc(t('report.sec.retention', L))}</h2>")
    if c.retention_summary is not None and len(c.retention_summary):
        parts.append(f"<p class='meta'>{_esc(t('report.retention_def', L, mode=t(f'ret.mode.{c.retention_mode}', L), activity=c.retention_activity))}</p>")
        parts.append(_table([t("col.day", L), t("col.eligible", L), t("col.retained", L), t("col.rate", L)],
                            [[f"Day {int(x['day'])}", fmt_int(x["eligible"]), fmt_int(x["retained"]), fmt_pct(x["rate"])]
                             for _, x in c.retention_summary.iterrows()]))
    else:
        parts.append(f"<p>{_esc(t('report.not_available', L))}</p>")

    # 6. A/B test
    parts.append(f"<h2>6. {_esc(t('report.sec.ab', L))}</h2>")
    if c.ab_result is not None:
        ab = c.ab_result
        la, lb = c.ab_labels
        parts.append(_table(
            [t("col.metric", L), la, lb],
            [[t("col.users", L), fmt_int(ab.n_a), fmt_int(ab.n_b)],
             [t("col.converted", L), fmt_int(ab.x_a), fmt_int(ab.x_b)],
             [t("col.conversion", L), fmt_pct(ab.rate_a, 2), fmt_pct(ab.rate_b, 2)],
             [t("col.ci", L), f"{fmt_pct(ab.ci_a[0], 2)} – {fmt_pct(ab.ci_a[1], 2)}",
              f"{fmt_pct(ab.ci_b[0], 2)} – {fmt_pct(ab.ci_b[1], 2)}"]]))
        parts.append(f"<p>{_esc(t('ab.diff', L))}: <b>{fmt_pp(ab.absolute_difference, 2)}</b> "
                     f"({_esc(t('ab.ci_short', L))} {fmt_pp(ab.diff_ci[0], 2)} … {fmt_pp(ab.diff_ci[1], 2)}); "
                     f"{_esc(t('ab.relative', L))}: {fmt_pct(ab.relative_improvement)}; "
                     f"{_esc(t('ab.method', L))}: {_esc(t('ab.method.' + ab.method, L))}; "
                     f"p = {fmt_pvalue(ab.p_value)}; α = {ab.alpha}.</p>")
        parts.append(f"<p class='note'>{_esc(t('ab.significant_text' if ab.significant else 'ab.not_significant_text', L))} "
                     f"{_esc(t('ab.business_caveat', L))}</p>")
    else:
        parts.append(f"<p>{_esc(t('report.not_available', L))}</p>")

    # 7. Insights
    parts.append(f"<h2>7. {_esc(t('report.sec.insights', L))}</h2>")
    parts.append(f"<p class='meta'>{_esc(t('insights.rule_based_note', L))}</p>")
    for ins in c.insights:
        metrics = "; ".join(f"{k_}: {v_}" for k_, v_ in ins.metrics.items())
        block = [f"<div class='insight {ins.priority}'><h3>{_esc(ins.title)}</h3>",
                 f"<div class='meta'>{_esc(t('insights.priority', L))}: {_esc(t('priority.' + ins.priority, L))} · "
                 f"{_esc(ins.category)} · {_esc(ins.affected)}</div>",
                 f"<p><b>{_esc(t('insights.evidence', L))}:</b> {_esc(ins.evidence)}</p>",
                 f"<p class='meta'>{_esc(metrics)}</p>"]
        if ins.possible_explanations:
            block.append(f"<b>{_esc(t('insights.explanations', L))}</b><ul>" +
                         "".join(f"<li>{_esc(x)}</li>" for x in ins.possible_explanations) + "</ul>")
        if ins.investigation:
            block.append(f"<b>{_esc(t('insights.investigation', L))}</b><ul>" +
                         "".join(f"<li>{_esc(x)}</li>" for x in ins.investigation) + "</ul>")
        block.append(f"<p class='meta'><b>{_esc(t('insights.limitations', L))}:</b> {_esc(ins.limitations)}</p></div>")
        parts.append("".join(block))

    # 8. Limitations
    parts.append(f"<h2>8. {_esc(t('report.sec.limitations', L))}</h2><ul>")
    for key in ("report.lim.1", "report.lim.2", "report.lim.3", "report.lim.4", "report.lim.5"):
        parts.append(f"<li>{_esc(t(key, L))}</li>")
    if c.is_synthetic:
        parts.append(f"<li>{_esc(t('report.lim.synthetic', L))}</li>")
    parts.append("</ul>")
    parts.append(f"<footer>{_esc(t('report.footer', L))}</footer>")

    return (f"<!DOCTYPE html><html lang='{_esc(L)}'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{_esc(t('report.title', L))} — {_esc(c.dataset_name)}</title><style>{CSS}</style></head>"
            f"<body><div class='page'>{''.join(parts)}</div></body></html>")
