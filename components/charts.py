"""Plotly chart builders. Colours are fixed so meaning is consistent:
indigo/violet = normal, red = critical bottleneck, orange = warning,
green = positive, grey = incomplete or not applicable."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from core.formatting import fmt_duration, fmt_int, fmt_pct

INDIGO = "#6366F1"
VIOLET = "#8B5CF6"
BLUE = "#0EA5E9"
RED = "#EF4444"
ORANGE = "#F59E0B"
GREEN = "#10B981"
GREY = "#94A3B8"
SERIES = [INDIGO, VIOLET, BLUE, GREEN, ORANGE, RED, "#64748B", "#EC4899"]


def _layout(fig: go.Figure, height: int = 360, **kwargs) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                      hoverlabel=dict(namelength=-1), **kwargs)
    return fig


def funnel_chart(stages: pd.DataFrame, bottleneck_step: int | None, entity_label: str) -> go.Figure:
    """Horizontal funnel; the stage reached after the worst transition is red."""
    colors = [RED if int(s) == bottleneck_step else (INDIGO if i % 2 == 0 else VIOLET)
              for i, s in enumerate(stages["step"])]
    labels = [f"{int(r.step)}. {r.stage}" for r in stages.itertuples()]
    hover = [f"{lbl}<br>{entity_label}: {fmt_int(r.entities)}<br>from start: {fmt_pct(r.conversion_from_start)}"
             f"<br>from previous: {fmt_pct(r.conversion_from_previous)}"
             for lbl, r in zip(labels, stages.itertuples())]
    fig = go.Figure(go.Funnel(
        y=labels, x=stages["entities"], marker=dict(color=colors),
        texttemplate="%{value:,} (%{percentInitial:.1%})", textposition="auto",
        hovertext=hover, hoverinfo="text", connector=dict(line=dict(color=GREY, width=1)),
    ))
    return _layout(fig, height=max(260, 70 * len(stages)))


def dropoff_chart(transitions: pd.DataFrame, highlight_step: int | None) -> go.Figure:
    colors = [RED if int(r.from_step) == highlight_step else ORANGE if r.drop_off_rate >= 0.5 else INDIGO
              for r in transitions.itertuples()]
    fig = go.Figure(go.Bar(
        y=transitions["transition"], x=transitions["drop_off_rate"], orientation="h", marker_color=colors,
        text=[f"{fmt_pct(r.drop_off_rate)} · {fmt_int(r.lost)}" for r in transitions.itertuples()],
        textposition="auto",
        hovertext=[f"{r.transition}<br>drop-off: {fmt_pct(r.drop_off_rate)}<br>lost: {fmt_int(r.lost)}"
                   f"<br>median time: {fmt_duration(r.median_seconds)}" for r in transitions.itertuples()],
        hoverinfo="text",
    ))
    fig.update_xaxes(tickformat=".0%", range=[0, 1])
    fig.update_yaxes(autorange="reversed")
    return _layout(fig, height=max(220, 60 * len(transitions)))


def trend_chart(trend: pd.DataFrame, y_title: str, incomplete_label: str) -> go.Figure:
    fig = go.Figure()
    complete = trend[trend["complete"]]
    incomplete = trend[~trend["complete"]]
    fig.add_trace(go.Scatter(x=complete["period"], y=complete["conversion_rate"], mode="lines+markers",
                             name=y_title, line=dict(color=INDIGO, width=2.5),
                             customdata=np.stack([complete["entered"], complete["converted"]], axis=-1)
                             if len(complete) else None,
                             hovertemplate="%{x|%Y-%m-%d}<br>%{y:.1%}<br>n=%{customdata[0]:,}, conv=%{customdata[1]:,}<extra></extra>"))
    if len(incomplete):
        fig.add_trace(go.Scatter(x=incomplete["period"], y=incomplete["conversion_rate"], mode="markers",
                                 name=incomplete_label, marker=dict(color=GREY, size=9, symbol="circle-open"),
                                 hovertemplate="%{x|%Y-%m-%d}<br>%{y:.1%}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    return _layout(fig, height=320)


def daily_activity_chart(daily: pd.DataFrame, columns: dict[str, str]) -> go.Figure:
    fig = go.Figure()
    for i, (col, label) in enumerate(columns.items()):
        fig.add_trace(go.Scatter(x=daily["day"], y=daily[col], mode="lines", name=label,
                                 line=dict(color=SERIES[i % len(SERIES)], width=2)))
    return _layout(fig, height=320, hovermode="x unified")


def event_volume_chart(events: pd.DataFrame, event_names: list[str]) -> go.Figure:
    data = events[events["event_name"].isin(event_names)]
    daily = data.groupby([data["timestamp"].dt.normalize(), "event_name"]).size().rename("events").reset_index()
    fig = go.Figure()
    for i, name in enumerate(event_names):
        part = daily[daily["event_name"] == name]
        fig.add_trace(go.Scatter(x=part["timestamp"], y=part["events"], mode="lines", name=name,
                                 line=dict(color=SERIES[i % len(SERIES)], width=1.8)))
    return _layout(fig, height=320, hovermode="x unified")


def segment_conversion_chart(table: pd.DataFrame, overall: float, overall_label: str) -> go.Figure:
    colors = [GREY if f != "ok" else (RED if sig and d < 0 else GREEN if sig and d > 0 else INDIGO)
              for f, sig, d in zip(table["sample_flag"], table["significant"], table["difference_vs_rest"].fillna(0))]
    fig = go.Figure(go.Bar(
        x=table["segment"], y=table["conversion_rate"], marker_color=colors,
        error_y=dict(type="data", symmetric=False, array=(table["ci_high"] - table["conversion_rate"]).clip(lower=0),
                     arrayminus=(table["conversion_rate"] - table["ci_low"]).clip(lower=0), color=GREY),
        text=[fmt_pct(v) for v in table["conversion_rate"]], textposition="outside",
        hovertext=[f"{r.segment}<br>n={fmt_int(r.entities)}<br>{fmt_pct(r.conversion_rate)} "
                   f"[{fmt_pct(r.ci_low)} – {fmt_pct(r.ci_high)}]" for r in table.itertuples()],
        hoverinfo="text",
    ))
    if not np.isnan(overall):
        fig.add_hline(y=overall, line_dash="dash", line_color=GREY, annotation_text=overall_label,
                      annotation_position="top left")
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    return _layout(fig, height=340)


def segment_funnel_chart(stage_counts: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for i, (segment, part) in enumerate(stage_counts.groupby("segment", sort=False)):
        fig.add_trace(go.Bar(x=[f"{int(s)}. {n}" for s, n in zip(part["step"], part["stage"])],
                             y=part["conversion_from_start"], name=str(segment),
                             marker_color=SERIES[i % len(SERIES)],
                             hovertemplate="%{x}<br>%{y:.1%}<extra>" + str(segment) + "</extra>"))
    fig.update_yaxes(tickformat=".0%")
    return _layout(fig, height=360, barmode="group")


def dropoff_heatmap(transitions: pd.DataFrame) -> go.Figure:
    pivot = transitions.pivot_table(index="segment", columns="transition", values="drop_off_rate", sort=False)
    order = transitions.drop_duplicates("transition").sort_values("from_step")["transition"]
    pivot = pivot[order]
    fig = go.Figure(go.Heatmap(
        z=pivot.values, x=pivot.columns, y=pivot.index, colorscale="RdYlGn_r", zmin=0, zmax=1,
        text=[[fmt_pct(v) for v in row] for row in pivot.values], texttemplate="%{text}",
        hovertemplate="%{y}<br>%{x}<br>drop-off %{z:.1%}<extra></extra>", colorbar=dict(tickformat=".0%"),
    ))
    return _layout(fig, height=max(240, 45 * len(pivot) + 80))


def cohort_heatmap(rates: pd.DataFrame, sizes: pd.Series, week_label: str) -> go.Figure:
    y = [f"{d:%Y-%m-%d} (n={fmt_int(sizes.get(d, 0))})" for d in rates.index]
    text = [["" if pd.isna(v) else f"{v:.0%}" for v in row] for row in rates.values]
    fig = go.Figure(go.Heatmap(
        z=rates.values, x=[f"{week_label} {c}" for c in rates.columns], y=y, colorscale="Blues",
        zmin=0, zmax=float(np.nanmax(rates.values[:, 1:])) if rates.shape[1] > 1 and np.isfinite(np.nanmax(rates.values[:, 1:])) else 1,
        text=text, texttemplate="%{text}", hovertemplate="%{y}<br>%{x}: %{z:.1%}<extra></extra>",
        colorbar=dict(tickformat=".0%"),
    ))
    fig.update_yaxes(autorange="reversed")
    return _layout(fig, height=max(320, 28 * len(rates) + 100))


def retention_curve_chart(curve: pd.DataFrame, label: str) -> go.Figure:
    fig = go.Figure(go.Scatter(x=curve["day"], y=curve["rate"], mode="lines+markers", name=label,
                               line=dict(color=VIOLET, width=2.5),
                               customdata=np.stack([curve["eligible"], curve["retained"]], axis=-1),
                               hovertemplate="Day %{x}: %{y:.1%}<br>eligible %{customdata[0]:,}, retained %{customdata[1]:,}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    return _layout(fig, height=320)


def returning_trend_chart(trend: pd.DataFrame, active_label: str, returning_label: str, share_label: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=trend["week"], y=trend["active_users"] - trend["returning_users"],
                         name=active_label, marker_color=INDIGO))
    fig.add_trace(go.Bar(x=trend["week"], y=trend["returning_users"], name=returning_label, marker_color=GREEN))
    fig.add_trace(go.Scatter(x=trend["week"], y=trend["returning_share"], name=share_label, yaxis="y2",
                             mode="lines+markers", line=dict(color=ORANGE, width=2)))
    fig.update_layout(barmode="stack", yaxis2=dict(overlaying="y", side="right", tickformat=".0%", rangemode="tozero",
                                                   showgrid=False))
    return _layout(fig, height=340)


def ab_chart(labels: tuple[str, str], rates: tuple[float, float], cis: tuple[tuple, tuple]) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=list(labels), y=list(rates), marker_color=[GREY, INDIGO],
        error_y=dict(type="data", symmetric=False, array=[max(0, cis[i][1] - rates[i]) for i in range(2)],
                     arrayminus=[max(0, rates[i] - cis[i][0]) for i in range(2)], color="#334155"),
        text=[fmt_pct(r, 2) for r in rates], textposition="inside", insidetextanchor="middle",
    ))
    fig.update_yaxes(tickformat=".1%", rangemode="tozero")
    return _layout(fig, height=320)
