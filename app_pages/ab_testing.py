"""A/B Testing Lab: manual input, experiment data from the dataset, sample size."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.state import current_funnel, filtered_events, get_dataset, tr
from components.ui import kpi_card, page_header
from core.ab_testing import (ABInputError, ABTestResult, evaluate_ab_test, experiment_from_funnel,
                             required_sample_size, sample_ratio_mismatch)
from core.formatting import fmt_int, fmt_pct, fmt_pp, fmt_p, fmt_pvalue

ss = st.session_state
ALPHAS = [0.01, 0.05, 0.10]


def render_result(res: ABTestResult, labels: tuple[str, str]) -> None:
    c = st.columns(4)
    kpi_card(c[0], tr("ab.rate_of", group=labels[0]), fmt_pct(res.rate_a, 2), None,
             f"{fmt_int(res.x_a)} / {fmt_int(res.n_a)} · CI {fmt_pct(res.ci_a[0], 1)}–{fmt_pct(res.ci_a[1], 1)}")
    kpi_card(c[1], tr("ab.rate_of", group=labels[1]), fmt_pct(res.rate_b, 2), None,
             f"{fmt_int(res.x_b)} / {fmt_int(res.n_b)} · CI {fmt_pct(res.ci_b[0], 1)}–{fmt_pct(res.ci_b[1], 1)}")
    kpi_card(c[2], tr("ab.diff"), fmt_pp(res.absolute_difference, 2), tr("ab.diff_help"),
             f"{tr('ab.ci_short')} {fmt_pp(res.diff_ci[0], 2)} … {fmt_pp(res.diff_ci[1], 2)}")
    kpi_card(c[3], tr("ab.p_value"), fmt_pvalue(res.p_value), tr("ab.p_help"),
             f"{tr('ab.method')}: {tr('ab.method.' + res.method)} · {tr('ab.relative')}: {fmt_pct(res.relative_improvement)}")

    left, right = st.columns([5, 7])
    with left:
        st.plotly_chart(charts.ab_chart(labels, (res.rate_a, res.rate_b), (res.ci_a, res.ci_b)), width="stretch")
    with right:
        if res.significant:
            st.success(tr("ab.verdict_sig", alpha=res.alpha, b=labels[1], a=labels[0],
                          direction=tr("ab.higher") if res.absolute_difference > 0 else tr("ab.lower")))
        else:
            st.info(tr("ab.verdict_nosig", alpha=res.alpha))
        st.markdown(tr("ab.significant_text" if res.significant else "ab.not_significant_text"))
        st.markdown(tr("ab.explain", conf=f"{(1 - res.alpha):.0%}", lo=fmt_pp(res.diff_ci[0], 2),
                       hi=fmt_pp(res.diff_ci[1], 2)))
        st.warning(tr("ab.business_caveat"))
        for warning in res.warnings:
            st.warning(tr(f"ab.warn.{warning}"))
        st.caption(tr("ab.repeated_testing"))


page_header("ab.title", "ab.subtitle", get_dataset())
tabs = st.tabs([tr("ab.tab_manual"), tr("ab.tab_data"), tr("ab.tab_sample")])

# --- manual input -----------------------------------------------------------------------
with tabs[0]:
    with st.form("ab_manual"):
        c = st.columns(2)
        with c[0]:
            st.markdown(f"**{tr('ab.group_a')}**")
            n_a = st.number_input(tr("ab.users"), min_value=0, value=5000, step=1, key="ab_na")
            x_a = st.number_input(tr("ab.conversions"), min_value=0, value=400, step=1, key="ab_xa")
        with c[1]:
            st.markdown(f"**{tr('ab.group_b')}**")
            n_b = st.number_input(tr("ab.users"), min_value=0, value=5000, step=1, key="ab_nb")
            x_b = st.number_input(tr("ab.conversions"), min_value=0, value=460, step=1, key="ab_xb")
        c = st.columns(2)
        alpha = c[0].selectbox(tr("common.alpha"), ALPHAS, index=1, key="ab_alpha", help=tr("ab.alpha_help"))
        method = c[1].selectbox(tr("ab.method"), ["auto", "z_test", "fisher_exact"], key="ab_method",
                                format_func=lambda m: tr(f"ab.method.{m}"))
        submitted = st.form_submit_button(tr("ab.calculate"), type="primary", icon=":material/calculate:")
    if submitted or ss.get("ab_manual_done"):
        ss["ab_manual_done"] = True
        try:
            res = evaluate_ab_test(n_a, x_a, n_b, x_b, alpha, method)
        except ABInputError as exc:
            st.error(tr(f"ab.error.{exc.code}"))
        else:
            render_result(res, (tr("ab.group_a"), tr("ab.group_b")))
            srm = sample_ratio_mismatch(int(n_a), int(n_b))
            if srm < 0.01:
                st.warning(tr("ab.srm_warning", p=fmt_p(srm)))
            if st.button(tr("ab.use_in_report"), key="ab_use_manual", icon=":material/note_add:"):
                ss["ab_report"] = {"result": res, "labels": (tr("ab.group_a"), tr("ab.group_b"))}
                st.toast(tr("ab.saved_to_report"))

# --- from dataset --------------------------------------------------------------------------
with tabs[1]:
    dataset = get_dataset()
    if dataset is None:
        st.info(tr("empty.no_upload"))
    elif "experiment_group" not in dataset.events.columns or not dataset.events["experiment_group"].notna().any():
        st.info(tr("ab.no_group_column"))
    else:
        events = filtered_events(dataset)
        result, _ = current_funnel(dataset, events)
        if result is None or result.n_entered == 0:
            st.info(tr("empty.no_funnel"))
        else:
            data = experiment_from_funnel(result, events)
            groups = data.groups
            if len(groups) < 2:
                st.info(tr("ab.need_two_groups"))
            else:
                c = st.columns(4)
                ga = c[0].selectbox(tr("ab.control"), groups, index=0, key=f"abd_a_{dataset.key}")
                gb = c[1].selectbox(tr("ab.variant"), groups, index=1, key=f"abd_b_{dataset.key}")
                stages = list(result.config.stages)
                target = c[2].selectbox(tr("ab.target_stage"), list(range(2, len(stages) + 1)),
                                        index=len(stages) - 2, key=f"abd_target_{dataset.key}_{len(stages)}",
                                        format_func=lambda s: f"{s}. {stages[s - 1]}")
                alpha_d = c[3].selectbox(tr("common.alpha"), ALPHAS, index=1, key="abd_alpha")
                st.caption(tr("ab.data_definition", first=stages[0], funnel=" → ".join(stages)))
                if ga == gb:
                    st.error(tr("ab.same_group"))
                else:
                    data = experiment_from_funnel(result, events, target_step=target)
                    table = data.table.set_index("group")
                    st.dataframe(pd.DataFrame({
                        tr("ab.group"): table.index,
                        tr("ab.users"): table["entered"].map(fmt_int).values,
                        tr("ab.conversions"): table["converted"].map(fmt_int).values,
                        tr("col.conversion"): table["conversion_rate"].map(lambda v: fmt_pct(v, 2)).values,
                    }), hide_index=True, width="stretch")
                    if data.users_in_multiple_groups:
                        st.warning(tr("ab.multi_group_warning", n=fmt_int(data.users_in_multiple_groups)))
                    na, xa = int(table.loc[ga, "entered"]), int(table.loc[ga, "converted"])
                    nb, xb = int(table.loc[gb, "entered"]), int(table.loc[gb, "converted"])
                    srm = sample_ratio_mismatch(na, nb)
                    if srm < 0.01:
                        st.warning(tr("ab.srm_warning", p=fmt_p(srm)))
                    else:
                        st.caption(tr("ab.srm_ok", p=fmt_p(srm)))
                    try:
                        res = evaluate_ab_test(na, xa, nb, xb, alpha_d)
                    except ABInputError as exc:
                        st.error(tr(f"ab.error.{exc.code}"))
                    else:
                        render_result(res, (ga, gb))
                        if dataset.is_synthetic:
                            st.caption("⚠️ " + tr("notice.synthetic"))
                        if st.button(tr("ab.use_in_report"), key="ab_use_data", icon=":material/note_add:"):
                            ss["ab_report"] = {"result": res, "labels": (ga, gb)}
                            st.toast(tr("ab.saved_to_report"))

# --- sample size --------------------------------------------------------------------------
with tabs[2]:
    c = st.columns(4)
    baseline = c[0].number_input(tr("ab.baseline"), min_value=0.1, max_value=99.9, value=8.0, step=0.5,
                                 key="ss_base", help=tr("ab.baseline_help")) / 100
    effect_type = c[1].radio(tr("ab.effect_type"), ["absolute", "relative"], key="ss_type",
                             format_func=lambda e: tr(f"ab.effect.{e}"))
    effect = c[1].number_input(tr("ab.mde_pp") if effect_type == "absolute" else tr("ab.mde_rel"), min_value=0.01,
                               value=1.0 if effect_type == "absolute" else 10.0, step=0.5, key=f"ss_eff_{effect_type}")
    alpha_s = c[2].selectbox(tr("common.alpha"), ALPHAS, index=1, key="ss_alpha")
    power = c[2].selectbox(tr("ab.power"), [0.8, 0.85, 0.9, 0.95], key="ss_power")
    daily = c[3].number_input(tr("ab.daily_users"), min_value=0, value=0, step=10, key="ss_daily",
                              help=tr("ab.daily_help"))
    try:
        n = required_sample_size(baseline, effect / 100, alpha_s, power, relative=effect_type == "relative")
    except ABInputError as exc:
        st.error(tr(f"ab.error.{exc.code}"))
    else:
        target_rate = baseline * (1 + effect / 100) if effect_type == "relative" else baseline + effect / 100
        r = st.columns(3)
        kpi_card(r[0], tr("ab.n_per_group"), fmt_int(n), tr("ab.n_help"))
        kpi_card(r[1], tr("ab.n_total"), fmt_int(2 * n))
        kpi_card(r[2], tr("ab.duration"), f"{-(-2 * n // daily):,} {tr('unit.days')}" if daily else "—",
                 tr("ab.duration_help"))
        st.caption(tr("ab.sample_explain", base=fmt_pct(baseline, 2), target=fmt_pct(target_rate, 2),
                      alpha=alpha_s, power=f"{power:.0%}"))
        st.latex(r"n = \frac{\left(z_{1-\alpha/2}\sqrt{2\bar p(1-\bar p)} + z_{1-\beta}\sqrt{p_1(1-p_1)+p_2(1-p_2)}\right)^2}{(p_2-p_1)^2}")
