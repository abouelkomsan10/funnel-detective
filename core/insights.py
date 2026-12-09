"""Explainable rule-based insight engine.

This is **not** a machine-learning model. Every insight is produced by an
explicit rule applied to calculated metrics, and each one states the evidence
(measured observation), possible explanations (hypotheses, not causes),
suggested investigation steps, a priority and its limitations.

Rules (see docs/ANALYTICAL_METHODOLOGY.md for thresholds):

1. Highest drop-off transition.
2. Largest absolute loss (only when it is a different transition).
3. Unusually slow transitions.
4. Segments with significantly lower conversion (device, source, country).
5. Significant change of conversion over time.
6. Significant decline in week-1 cohort retention.
7. Experiment group differences (with sample-ratio check).
8. Error events associated with non-conversion (when ``error_code`` exists).
9. Data-quality problems found during validation.
10. Insufficient sample sizes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from core.ab_testing import ABInputError, evaluate_ab_test, experiment_from_funnel, sample_ratio_mismatch
from core.bottlenecks import BottleneckReport, detect_bottlenecks
from core.formatting import fmt_duration, fmt_int, fmt_pct, fmt_pp, fmt_pvalue
from core.funnel_engine import FunnelResult
from core.i18n import load_locale, t
from core.retention import week1_retention_trend, weekly_cohort_matrix
from core.segmentation import MISSING_LABEL, SMALL_SAMPLE, compare_segments, underperforming_segments
from core.stats_utils import two_proportion_ztest
from core.validation import ValidationReport

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

TOPIC_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("checkout", ("checkout", "payment", "purchase", "order", "pay")),
    ("cart", ("cart", "basket")),
    ("product", ("product", "item", "view", "catalog")),
    ("registration", ("registration", "register", "signup", "sign_up")),
    ("activation", ("activation", "activate", "onboarding")),
    ("learning", ("lesson", "course", "module")),
    ("return", ("return", "retention", "comeback")),
    ("subscription", ("subscription", "subscribe", "upgrade", "plan", "trial")),
]


@dataclass
class Insight:
    rule: str
    category: str
    title: str
    priority: str  # high / medium / low
    affected: str
    evidence: str
    metrics: dict[str, str] = field(default_factory=dict)
    possible_explanations: list[str] = field(default_factory=list)
    investigation: list[str] = field(default_factory=list)
    limitations: str = ""

    def to_dict(self) -> dict:
        return {
            "rule": self.rule, "category": self.category, "title": self.title, "priority": self.priority,
            "affected": self.affected, "evidence": self.evidence, "metrics": dict(self.metrics),
            "possible_explanations": list(self.possible_explanations),
            "investigation": list(self.investigation), "limitations": self.limitations,
        }


def _tl(key: str, lang: str) -> list[str]:
    """Translated list (locale value stored as a JSON array)."""
    value = load_locale(lang).get(key)
    if not isinstance(value, list):
        value = load_locale("en").get(key, [])
    return list(value) if isinstance(value, list) else []


def stage_topic(*stage_names: str) -> str:
    for name in stage_names:
        lowered = name.lower()
        for topic, words in TOPIC_KEYWORDS:
            if any(w in lowered for w in words):
                return topic
    return "generic"


def _entity_word(result: FunnelResult, lang: str) -> str:
    return t("word.sessions" if result.config.entity == "session" else "word.users", lang)


def _window_text(result: FunnelResult, lang: str) -> str:
    window = result.config.window
    if window is None:
        return t("insight.window_none", lang)
    return t("insight.window_value", lang, window=fmt_duration(window.total_seconds()))


def generate_insights(result: FunnelResult, events: pd.DataFrame, lang: str = "en",
                      validation: ValidationReport | None = None, all_events: pd.DataFrame | None = None,
                      bottlenecks: BottleneckReport | None = None, activity_events: list[str] | None = None,
                      alpha: float = 0.05, min_sample: int = SMALL_SAMPLE) -> list[Insight]:
    """Run every rule and return insights sorted by priority."""
    insights: list[Insight] = []
    bottlenecks = bottlenecks or detect_bottlenecks(result)
    entity = _entity_word(result, lang)
    window_text = _window_text(result, lang)

    insights += _rule_sample_size(result, lang, entity, min_sample)
    if result.n_entered > 0:
        insights += _rule_drop_off(bottlenecks, lang, entity, window_text)
        insights += _rule_slow(bottlenecks, lang)
        insights += _rule_segments(result, events, lang, entity, alpha, min_sample, all_events)
        insights += _rule_trend(bottlenecks, lang, alpha)
        insights += _rule_experiment(result, events, lang, alpha)
        insights += _rule_errors(result, events, lang, entity)
    insights += _rule_retention(events, lang, alpha, activity_events)
    if validation is not None:
        insights += _rule_data_quality(validation, lang)

    insights.sort(key=lambda i: PRIORITY_ORDER.get(i.priority, 9))
    return insights


# --------------------------------------------------------------------------- rules

def _rule_sample_size(result: FunnelResult, lang: str, entity: str, min_sample: int) -> list[Insight]:
    n = result.n_entered
    if n >= min_sample:
        return []
    return [Insight(
        rule="insufficient_sample", category=t("cat.sample", lang),
        title=t("insight.sample.title", lang), priority="high" if n < 30 else "medium",
        affected=t("insight.affected.whole_funnel", lang),
        evidence=t("insight.sample.evidence", lang, n=fmt_int(n), entity=entity, min=min_sample),
        metrics={t("metric.entered", lang): fmt_int(n)},
        investigation=_tl("invest.sample", lang),
        limitations=t("limit.sample", lang),
    )]


def _transition_metrics(row: dict, lang: str) -> dict[str, str]:
    return {
        t("metric.entered", lang): fmt_int(row["entered"]),
        t("metric.converted", lang): fmt_int(row["converted"]),
        t("metric.conversion_rate", lang): fmt_pct(row["conversion_rate"]),
        t("metric.drop_off_rate", lang): fmt_pct(row["drop_off_rate"]),
        t("metric.lost", lang): fmt_int(row["lost"]),
        t("metric.median_time", lang): fmt_duration(row["median_seconds"]),
    }


def _rule_drop_off(report: BottleneckReport, lang: str, entity: str, window_text: str) -> list[Insight]:
    out: list[Insight] = []
    top = report.highest_drop_off
    if top is not None:
        drop = top["drop_off_rate"]
        priority = "high" if drop >= 0.6 else "medium" if drop >= 0.3 else "low"
        topic = stage_topic(top["to_stage"], top["from_stage"])
        out.append(Insight(
            rule="highest_drop_off", category=t("cat.drop_off", lang),
            title=t("insight.drop.title", lang, frm=top["from_stage"], to=top["to_stage"]),
            priority=priority, affected=top["transition"],
            evidence=t("insight.drop.evidence", lang, drop=fmt_pct(drop), entered=fmt_int(top["entered"]),
                       entity=entity, frm=top["from_stage"], to=top["to_stage"], window=window_text,
                       lost=fmt_int(top["lost"])),
            metrics=_transition_metrics(top, lang),
            possible_explanations=_tl(f"expl.{topic}", lang),
            investigation=_tl(f"invest.{topic}", lang),
            limitations=t("limit.drop_off", lang),
        ))
    big = report.largest_absolute_loss
    if big is not None and (top is None or big["transition"] != top["transition"]):
        topic = stage_topic(big["to_stage"], big["from_stage"])
        out.append(Insight(
            rule="largest_absolute_loss", category=t("cat.drop_off", lang),
            title=t("insight.loss.title", lang, frm=big["from_stage"], to=big["to_stage"]),
            priority="medium", affected=big["transition"],
            evidence=t("insight.loss.evidence", lang, lost=fmt_int(big["lost"]), entity=entity,
                       frm=big["from_stage"], to=big["to_stage"], drop=fmt_pct(big["drop_off_rate"])),
            metrics=_transition_metrics(big, lang),
            possible_explanations=_tl(f"expl.{topic}", lang),
            investigation=_tl(f"invest.{topic}", lang),
            limitations=t("limit.absolute_loss", lang),
        ))
    return out


def _rule_slow(report: BottleneckReport, lang: str) -> list[Insight]:
    out = []
    for row in report.slow_transitions:
        topic = stage_topic(row["to_stage"], row["from_stage"])
        out.append(Insight(
            rule="slow_transition", category=t("cat.timing", lang),
            title=t("insight.slow.title", lang, frm=row["from_stage"], to=row["to_stage"]),
            priority="medium", affected=row["transition"],
            evidence=t("insight.slow.evidence", lang, frm=row["from_stage"], to=row["to_stage"],
                       median=fmt_duration(row["median_seconds"]), ratio=f"{row['ratio_to_typical']:.1f}",
                       typical=fmt_duration(report.median_of_medians)),
            metrics={t("metric.median_time", lang): fmt_duration(row["median_seconds"]),
                     t("metric.p75_time", lang): fmt_duration(row["p75_seconds"]),
                     t("metric.typical_median", lang): fmt_duration(report.median_of_medians),
                     t("metric.converted", lang): fmt_int(row["converted"])},
            possible_explanations=_tl(f"expl.slow.{topic}", lang) or _tl("expl.slow.generic", lang),
            investigation=_tl("invest.slow", lang),
            limitations=t("limit.slow", lang),
        ))
    return out


def _rule_segments(result: FunnelResult, events: pd.DataFrame, lang: str, entity: str, alpha: float,
                   min_sample: int, all_events: pd.DataFrame | None) -> list[Insight]:
    out = []
    overall_trans = result.transitions.set_index("from_step")
    for dimension in ("device_type", "traffic_source", "country"):
        if dimension not in events.columns or not events[dimension].notna().any():
            continue
        comparison = compare_segments(result, events, dimension, min_sample=min_sample, alpha=alpha,
                                      all_events=all_events)
        weak = underperforming_segments(comparison)
        if weak.empty:
            continue
        row = weak.sort_values("relative_gap", ascending=False).iloc[0]
        segment = row["segment"]
        # Locate the transition where this segment lags the overall funnel most.
        seg_trans = comparison.transitions[comparison.transitions["segment"] == segment].set_index("from_step")
        gaps = (seg_trans["drop_off_rate"] - overall_trans["drop_off_rate"]).dropna()
        worst_step = int(gaps.idxmax()) if len(gaps) else None
        dim_label = t(f"dim.{dimension}", lang)
        if dimension == "device_type" and "mobile" in segment.lower():
            category, title_key, topic = t("cat.mobile", lang), "insight.mobile.title", "mobile"
        elif dimension == "traffic_source":
            category, title_key, topic = t("cat.source", lang), "insight.source.title", "source"
        else:
            category, title_key, topic = t("cat.segment", lang), "insight.segment.title", "segment"
        evidence = t("insight.segment.evidence", lang, segment=segment, dim=dim_label,
                     rate=fmt_pct(row["conversion_rate"]), rest=fmt_pct(row["rest_conversion_rate"]),
                     n=fmt_int(row["entities"]), entity=entity, p=fmt_pvalue(row["p_adjusted"]))
        metrics = {
            t("metric.segment_size", lang): fmt_int(row["entities"]),
            t("metric.conversion_rate", lang): fmt_pct(row["conversion_rate"]),
            t("metric.rest_conversion", lang): fmt_pct(row["rest_conversion_rate"]),
            t("metric.difference", lang): fmt_pp(row["difference_vs_rest"]),
            t("metric.p_adjusted", lang): fmt_pvalue(row["p_adjusted"]),
        }
        affected = f"{dim_label}: {segment}"
        if worst_step is not None and gaps.loc[worst_step] > 0:
            tr = seg_trans.loc[worst_step]
            evidence += " " + t("insight.segment.worst_step", lang, transition=tr["transition"],
                                seg_drop=fmt_pct(tr["drop_off_rate"]),
                                all_drop=fmt_pct(overall_trans.loc[worst_step, "drop_off_rate"]))
            affected += f" · {tr['transition']}"
        out.append(Insight(
            rule=f"segment_{dimension}", category=category,
            title=t(title_key, lang, segment=segment, dim=dim_label),
            priority="high" if row["relative_gap"] >= 0.3 else "medium", affected=affected,
            evidence=evidence, metrics=metrics,
            possible_explanations=_tl(f"expl.{topic}", lang),
            investigation=_tl(f"invest.{topic}", lang),
            limitations=t("limit.segment", lang),
        ))
    return out


def _rule_trend(report: BottleneckReport, lang: str, alpha: float) -> list[Insight]:
    out = []
    for change in (report.trend_change, report.transition_trend_change):
        if change is None or change.p_value != change.p_value or change.p_value >= alpha:
            continue
        declining = change.change < 0
        scope = change.scope or t("insight.affected.whole_funnel", lang)
        out.append(Insight(
            rule=("trend_decline" if declining else "trend_improvement") + ("_transition" if change.scope else ""),
            category=t("cat.trend", lang),
            title=t("insight.trend.decline.title" if declining else "insight.trend.improve.title", lang, scope=scope),
            priority="high" if declining and abs(change.change) / max(change.first_rate, 1e-9) >= 0.2 else
            "medium" if declining else "low",
            affected=scope,
            evidence=t("insight.trend.evidence", lang, scope=scope, first=fmt_pct(change.first_rate),
                       p1=change.first_period, second=fmt_pct(change.second_rate), p2=change.second_period,
                       diff=fmt_pp(change.change), p=fmt_pvalue(change.p_value)),
            metrics={t("metric.first_half", lang): fmt_pct(change.first_rate),
                     t("metric.second_half", lang): fmt_pct(change.second_rate),
                     t("metric.difference", lang): fmt_pp(change.change),
                     t("metric.p_value", lang): fmt_pvalue(change.p_value)},
            possible_explanations=_tl("expl.trend" if declining else "expl.trend_up", lang),
            investigation=_tl("invest.trend", lang),
            limitations=t("limit.trend", lang),
        ))
    return out


def _rule_retention(events: pd.DataFrame, lang: str, alpha: float,
                    activity_events: list[str] | None) -> list[Insight]:
    rates, retained, eligible = weekly_cohort_matrix(events, activity_events, max_weeks=1)
    trend = week1_retention_trend(rates, retained, eligible, week=1)
    if len(trend) < 4:
        return []
    half = len(trend) // 2
    first, second = trend.iloc[:half], trend.iloc[half:]
    x1, n1 = int(first["retained"].sum()), int(first["eligible"].sum())
    x2, n2 = int(second["retained"].sum()), int(second["eligible"].sum())
    if not n1 or not n2:
        return []
    _, p_value = two_proportion_ztest(x1, n1, x2, n2)
    r1, r2 = x1 / n1, x2 / n2
    if p_value != p_value or p_value >= alpha or r2 >= r1:
        return []
    return [Insight(
        rule="retention_decline", category=t("cat.retention", lang),
        title=t("insight.retention.title", lang), priority="high" if (r1 - r2) / r1 >= 0.2 else "medium",
        affected=t("insight.affected.cohorts", lang),
        evidence=t("insight.retention.evidence", lang, first=fmt_pct(r1), second=fmt_pct(r2),
                   n1=fmt_int(n1), n2=fmt_int(n2), p=fmt_pvalue(p_value)),
        metrics={t("metric.first_half", lang): fmt_pct(r1), t("metric.second_half", lang): fmt_pct(r2),
                 t("metric.difference", lang): fmt_pp(r2 - r1), t("metric.p_value", lang): fmt_pvalue(p_value)},
        possible_explanations=_tl("expl.retention", lang),
        investigation=_tl("invest.retention", lang),
        limitations=t("limit.retention", lang),
    )]


def _rule_experiment(result: FunnelResult, events: pd.DataFrame, lang: str, alpha: float) -> list[Insight]:
    if "experiment_group" not in events.columns or not events["experiment_group"].notna().any():
        return []
    try:
        data = experiment_from_funnel(result, events)
    except ABInputError:
        return []
    if len(data.table) != 2:
        return []
    a, b = data.table.iloc[0], data.table.iloc[1]
    try:
        res = evaluate_ab_test(int(a["entered"]), int(a["converted"]), int(b["entered"]), int(b["converted"]), alpha)
    except ABInputError:
        return []
    srm_p = sample_ratio_mismatch(res.n_a, res.n_b)
    metrics = {
        f"{t('metric.conversion_rate', lang)} ({a['group']})": fmt_pct(res.rate_a),
        f"{t('metric.conversion_rate', lang)} ({b['group']})": fmt_pct(res.rate_b),
        t("metric.difference", lang): fmt_pp(res.absolute_difference),
        t("metric.relative_change", lang): fmt_pct(res.relative_improvement),
        t("metric.p_value", lang): fmt_pvalue(res.p_value),
        t("metric.srm_p", lang): fmt_pvalue(srm_p),
    }
    evidence = t("insight.ab.evidence", lang, a=a["group"], b=b["group"], ra=fmt_pct(res.rate_a),
                 rb=fmt_pct(res.rate_b), na=fmt_int(res.n_a), nb=fmt_int(res.n_b),
                 diff=fmt_pp(res.absolute_difference), p=fmt_pvalue(res.p_value))
    if srm_p < 0.01:
        evidence += " " + t("insight.ab.srm", lang, p=fmt_pvalue(srm_p))
    return [Insight(
        rule="experiment_difference" if res.significant else "experiment_no_difference",
        category=t("cat.experiment", lang),
        title=t("insight.ab.sig.title" if res.significant else "insight.ab.nosig.title", lang,
                a=a["group"], b=b["group"]),
        priority="medium" if res.significant else "low",
        affected=t("insight.affected.experiment", lang),
        evidence=evidence, metrics=metrics,
        investigation=_tl("invest.ab", lang),
        limitations=t("limit.ab", lang),
    )]


def _rule_errors(result: FunnelResult, events: pd.DataFrame, lang: str, entity: str) -> list[Insight]:
    if "error_code" not in events.columns or not events["error_code"].notna().any():
        return []
    if result.config.entity != "user":
        return []
    k = len(result.config.stages)
    err = events.dropna(subset=["error_code"])
    users_with_errors = set(err["user_id"].unique())
    ents = result.entities
    has_err = ents["user_id"].isin(users_with_errors)
    n_err, n_ok = int(has_err.sum()), int((~has_err).sum())
    if n_err < 30 or n_ok < 30:
        return []
    conv_err = int((ents.loc[has_err, "reached"] == k).sum())
    conv_ok = int((ents.loc[~has_err, "reached"] == k).sum())
    r_err, r_ok = conv_err / n_err, conv_ok / n_ok
    _, p_value = two_proportion_ztest(conv_err, n_err, conv_ok, n_ok)
    if p_value != p_value or r_err >= r_ok:
        return []
    top = err[err["user_id"].isin(set(ents["user_id"]))]["error_code"].value_counts().head(3)
    top_text = ", ".join(f"{code} ({fmt_int(cnt)})" for code, cnt in top.items())
    return [Insight(
        rule="error_events", category=t("cat.errors", lang), title=t("insight.errors.title", lang),
        priority="high" if p_value < 0.05 and (r_ok - r_err) / max(r_ok, 1e-9) >= 0.3 else "medium",
        affected=t("insight.affected.error_users", lang, n=fmt_int(n_err)),
        evidence=t("insight.errors.evidence", lang, n=fmt_int(n_err), entity=entity, r_err=fmt_pct(r_err),
                   r_ok=fmt_pct(r_ok), codes=top_text, p=fmt_pvalue(p_value)),
        metrics={t("metric.users_with_errors", lang): fmt_int(n_err),
                 t("metric.conv_with_errors", lang): fmt_pct(r_err),
                 t("metric.conv_without_errors", lang): fmt_pct(r_ok),
                 t("metric.p_value", lang): fmt_pvalue(p_value)},
        possible_explanations=_tl("expl.errors", lang),
        investigation=_tl("invest.errors", lang),
        limitations=t("limit.errors", lang),
    )]


def _rule_data_quality(report: ValidationReport, lang: str) -> list[Insight]:
    problems = {
        t("dq.invalid_timestamps", lang): report.invalid_timestamps,
        t("dq.duplicates", lang): report.exact_duplicate_rows + report.duplicate_event_ids,
        t("dq.missing_required", lang): report.rows_missing_required_values,
        t("dq.multi_group", lang): report.users_in_multiple_experiment_groups,
        t("dq.suspicious_ts", lang): report.suspicious_timestamps,
    }
    problems = {k: v for k, v in problems.items() if v}
    if not problems:
        return []
    share = report.removed_rows / report.input_rows if report.input_rows else 0.0
    return [Insight(
        rule="data_quality", category=t("cat.data_quality", lang), title=t("insight.dq.title", lang),
        priority="high" if share >= 0.05 else "low",
        affected=t("insight.affected.dataset", lang),
        evidence=t("insight.dq.evidence", lang, removed=fmt_int(report.removed_rows),
                   total=fmt_int(report.input_rows), share=fmt_pct(share, 2)),
        metrics={k: fmt_int(v) for k, v in problems.items()},
        investigation=_tl("invest.data_quality", lang),
        limitations=t("limit.data_quality", lang),
    )]
