"""TriageLens analyst workspace. Private development demonstration."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.engine import (
    GRADE_LABELS,
    MODEL_REVISION, DATA_REVISION,
    grade_incidents,
    load_forest,
    load_grading,
    load_queue,
    load_ranker,
    score_forest,
    load_replay,
    organisations,
    rank_organisation,
)

st.set_page_config(page_title="TriageLens", page_icon=":material/shield:", layout="wide")

from app.ui import apply_theme, sidebar_brand
from app.ui.theme import sidebar_closure_note
from app.ui import panels

apply_theme()


@st.cache_resource
def resources():
    return load_ranker(), load_grading("grade"), load_grading("attack"), load_queue(), load_forest()


@st.cache_resource
def replay_data():
    return load_replay()


def get_history():
    try:
        return replay_data()
    except (OSError, ValueError):
        st.warning("Historical data is unavailable. Predictions and ranking are still available.")
        return None


@st.cache_data(max_entries=8)
def ranked_org(org_id: int, revision=MODEL_REVISION, dataset=DATA_REVISION) -> pd.DataFrame:
    ranker, grade, attack, queue, forest = resources()
    ranked = rank_organisation(ranker, queue, org_id)
    predictions, margins, score_type = grade_incidents(grade, ranked)
    ranked["svm_grade"] = [GRADE_LABELS.get(value, value) for value in predictions]
    ranked["svm_grade_margin"] = margins.max(axis=1)
    ranked["grade_margin"] = ranked["svm_grade_margin"]
    ranked["grade_score_type"] = score_type
    forest_input = ranked.drop(columns=[c for c in ("IncidentGrade", "QueueRank") if c in ranked.columns])
    forest_pred, forest_proba = score_forest(forest, forest_input)
    ranked["forest_grade"] = [GRADE_LABELS.get(value, value) for value in forest_pred]
    ranked["forest_proba_bp"] = forest_proba[:, 0]
    ranked["forest_proba_fp"] = forest_proba[:, 1]
    ranked["forest_proba_tp"] = forest_proba[:, 2]
    ranked["predicted_grade"] = ranked["forest_grade"]
    ranked["classifiers_agree"] = ranked["forest_grade"].eq(ranked["svm_grade"])
    attack_pred, attack_scores, attack_type = grade_incidents(attack, ranked)
    ranked["attack_prediction"] = attack_pred
    ranked["attack_margin"] = attack_scores[:, 1]
    ranked["attack_score_type"] = attack_type
    return ranked


def overview():
    panels.page_header("Review workload", "Choose an organisation and set how many incidents you can review.")
    queue = resources()[3]
    orgs = organisations(queue)
    org_id = st.selectbox("Organisation", orgs, format_func=lambda value: f"Organisation {value}", key="overview_org")
    capacity = st.radio("Review capacity", [5, 10, 20], index=1, horizontal=True, key="overview_capacity")
    ranked = ranked_org(int(org_id))
    review = ranked.loc[ranked.content_position.le(capacity)]
    st.subheader(f"First {capacity} reviews \u00b7 Organisation {org_id}")
    a, b, c = st.columns(3)
    a.metric("Incidents in this queue", f"{len(ranked):,}")
    b.metric("Review slots", capacity)
    c.metric("Predicted TP in the review set", int(review.predicted_grade.eq("TP").sum()))
    grades = review.predicted_grade.value_counts().reindex(["TP", "BP", "FP"], fill_value=0)
    if st.button("Open incident queue", type="primary"):
        st.session_state["page"] = "Incident queue"
        st.session_state["queue_org"] = int(org_id)
        st.session_state["queue_capacity"] = int(capacity)
        st.rerun()
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Predictions in review")
        for label, code in [("True positive", "TP"), ("Benign positive", "BP"), ("False positive", "FP")]:
            count = int(grades[code])
            st.progress(count / len(review), text=f"{label} \u00b7 {count} of {len(review)}")
    with right:
        st.subheader("Most frequent detectors")
        for detector, count in ranked.dominant_detector.value_counts().head(5).items():
            st.write(f"Detector {detector} \u00b7 {count:,} incidents")
    st.caption("Development examples may overlap training data. Every incident requires analyst review.")
    st.divider()
    st.subheader("Published ranking result")
    panels.evidence_band()
    st.caption(
        "Historical final aggregates, already published. Expert-ranking agreement is not confirmed attack detection. "
        "At the same workload, TriageLens matched 47.03% of expert top-ten choices and detector rarity matched 31.89%, "
        "a difference of 168 expert matches."
    )
    panels.closure_notice()
    st.subheader("Demonstration data")
    st.write(
        "Interactive scoring uses the 388 development organisations and 167,951 eligible queue incidents. "
        "Authorised held-out replay rows are not loaded. The 111-organisation result above is shown only as a saved aggregate."
    )


def queue_page():
    loaded = resources()
    queue = loaded[3]
    orgs = organisations(queue)
    panels.page_header(
        "Incident queue",
        "Ranked by review priority, highest first. Positions are computed on the complete organisation queue before search or category filters.",
    )
    default_org = st.session_state.get("queue_org", orgs[0])
    org_index = orgs.index(default_org) if default_org in orgs else 0
    with st.container(key="tl-toolbar"):
        c_org, c_cap, c_rank, c_reveal = st.columns([2.0, 1.5, 2.3, 1.6], vertical_alignment="bottom")
        org_id = c_org.selectbox("Organisation", orgs, index=org_index, format_func=lambda value: f"Organisation {value}")
        capacity_options = [5, 10, 20]
        saved_capacity = st.session_state.get("queue_capacity", 10)
        capacity_index = capacity_options.index(saved_capacity) if saved_capacity in capacity_options else 1
        capacity = c_cap.radio("Review capacity", capacity_options, index=capacity_index, horizontal=True)
        st.session_state["queue_capacity"] = int(capacity)
        method = c_rank.radio("Ranking", ["TriageLens", "Detector rarity"], index=int(st.session_state.get("ranking_method") == "Detector rarity"), horizontal=True)
        if st.session_state.get("active_org") != int(org_id):
            st.session_state.update(active_org=int(org_id), selected_incident=None, history_on=False,
                                    last_list_pick=None, last_queue_click=None)
        reveal = c_reveal.toggle("Reveal expert priorities", value=st.session_state.get("history_on", False),
                                 key=f"reveal-{org_id}")
        st.session_state.update(history_on=reveal, ranking_method=method)
    st.session_state["queue_org"] = int(org_id)

    ranked = ranked_org(int(org_id))
    position_col = "content_position" if method == "TriageLens" else "rarity_position"
    score_col = "content_score" if method == "TriageLens" else "rarity_score"
    view = ranked.sort_values(position_col).copy()

    c_search, c_cat = st.columns([1, 1.6])
    saved = st.session_state.get("filters", {})
    if saved.get("org") != org_id:
        saved = {}
    search = c_search.text_input("Search incident id", value=saved.get("search", ""), placeholder="Incident id", key=f"search-{org_id}")
    categories = sorted(view.dominant_category.dropna().astype(str).unique())
    chosen_categories = c_cat.multiselect("Dominant category", categories, default=saved.get("categories", []), placeholder="All categories", key=f"categories-{org_id}")
    focus = st.segmented_control("Show", ["All incidents", "Review set", "Models disagree"],
                                 default=saved.get("focus", "All incidents"), selection_mode="single", key=f"focus-{org_id}")
    st.session_state.filters = dict(org=org_id, search=search, categories=chosen_categories, focus=focus)
    if search or chosen_categories or focus != "All incidents":
        if st.button("Clear filters"):
            st.session_state.pop("filters", None)
            for key in ("search", "categories", "focus"):
                st.session_state.pop(f"{key}-{org_id}", None)
            st.rerun()
    if focus == "Models disagree":
        view = view.loc[~view.classifiers_agree]
    elif focus == "Review set":
        view = view.loc[view[position_col].le(capacity)]
    if search.strip():
        needle = search.strip()
        ids = view.IncidentId.astype(str)
        view = view.loc[ids.eq(needle) if needle.isdigit() else ids.str.contains(needle, regex=False)]
    if chosen_categories:
        view = view.loc[view.dominant_category.astype(str).isin(chosen_categories)]

    display = pd.DataFrame({
        "Position": view[position_col].astype(int),
        "Incident": view.IncidentId.astype(int),
        "Priority score": view[score_col].astype(float),
        "Predicted grade": view.predicted_grade,

        "Category": view.dominant_category,
        "Detector": view.dominant_detector,
        "Alerts": view.alert_count,
        "In review set": view[position_col].le(capacity),
    })
    history = get_history() if reveal else None
    if history is not None:
        grades, ranks = history
        expert = ranks.loc[ranks.OrgId.eq(org_id), ["IncidentId", "QueueRank"]]
        actual = grades.loc[grades.OrgId.eq(org_id), ["IncidentId", "IncidentGrade"]]
        shown = view[["IncidentId"]].merge(expert, on="IncidentId", how="left").merge(actual, on="IncidentId", how="left")
        display["Expert rank"] = shown.QueueRank.to_numpy()
        display["Analyst grade"] = shown.IncidentGrade.map(GRADE_LABELS).to_numpy()
        expert_budget = set(expert.loc[expert.QueueRank.le(capacity), "IncidentId"])
        content_budget = set(ranked.loc[ranked.content_position.le(capacity), "IncidentId"])
        rarity_budget = set(ranked.loc[ranked.rarity_position.le(capacity), "IncidentId"])
        st.subheader("Ranking comparison")
        for label, budget in [("TriageLens", content_budget), ("Detector rarity", rarity_budget)]:
            matches = len(expert_budget & budget)
            st.progress(matches / capacity, text=f"{label} \u00b7 {matches} of {capacity} expert choices matched")
        st.caption("Full review set before filters. Expert agreement measures priority, not attack detection.")
        options = {
            "Entering review": content_budget - rarity_budget,
            "Leaving review": rarity_budget - content_budget,
            "Missed expert choices": expert_budget - content_budget,
        }
        group = st.radio("Compare with rarity", list(options), horizontal=True)
        changes = ranked[ranked.IncidentId.isin(options[group])].sort_values("content_position")
        if changes.empty:
            st.caption("No incidents in this group at the selected capacity.")
        else:
            labels = {int(r.IncidentId): f"Incident {r.IncidentId} \u00b7 rarity #{r.rarity_position} to content #{r.content_position}"
                      for r in changes.itertuples()}
            choice = st.selectbox("Rank movement", list(labels), format_func=labels.get)
            if st.button("Investigate comparison"):
                st.session_state.update(selected_incident=(int(org_id), choice), page="Investigation")
                st.rerun()
    else:
        st.caption(
            "Positions are computed on the complete organisation queue before search or category filters. "
            "Expert ranks stay hidden until retrospective comparison is turned on."
        )

    display = display.reset_index(drop=True)
    visible_budget = int(display["In review set"].sum())
    panels.queue_summary(int(org_id), len(ranked), len(display), int(capacity), method, visible_budget)
    if display.empty:
        st.info("No matching incidents. Clear the search or broaden your filters.")
    table_key = f"queue-{org_id}-{method}"
    display_signature = (int(org_id), method, tuple(int(value) for value in display["Incident"].tolist()))
    previous_signature = st.session_state.get("queue_display_signature")
    if previous_signature is not None and previous_signature != display_signature:
        # The visible rows changed, so a remembered row index no longer names the
        # incident that was clicked. Drop the positional highlight and keep the
        # selected incident id.
        st.session_state[table_key] = {"selection": {"rows": [], "columns": [], "cells": []}}
        st.session_state["last_queue_click"] = None
    st.session_state["queue_display_signature"] = display_signature
    if st.session_state.pop("clear_queue_row", False):
        # A list choice replaced the row click, so release the highlighted row.
        # Otherwise clicking that same row again would not count as a new click.
        st.session_state[table_key] = {"selection": {"rows": [], "columns": [], "cells": []}}
    table_col, panel_col = st.columns([2.6, 1], gap="medium")
    with table_col.container(key="wide_queue"):
        event = st.dataframe(
            display,
            hide_index=True,
            width="stretch",
            height=560,
            key=table_key,
            on_select="rerun",
            selection_mode="single-row",
            row_height=34,
            column_config={
                "Position": st.column_config.NumberColumn("#", width=40, pinned=True, help="Position in the full organisation queue."),
                "Incident": st.column_config.NumberColumn(format="%d", width=64),
                "Priority score": (
                    st.column_config.ProgressColumn(
                        format="%.3f", min_value=0.0, max_value=1.0, width=100, help="Content priority score, from 0 to 1."
                    )
                    if method == "TriageLens"
                    else st.column_config.NumberColumn(
                        format="%.3f", width=100, help="Detector-rarity score. It is not on a 0 to 1 scale, so it is shown as a number."
                    )
                ),
                "Predicted grade": st.column_config.TextColumn("Grade", width=52, help="Predicted grade: TP, BP or FP."),
                "Category": st.column_config.TextColumn(width=88),
                "Detector": st.column_config.TextColumn(width=62),
                "Alerts": st.column_config.NumberColumn(format="%d", width=56),
                "In review set": st.column_config.CheckboxColumn("Review", width=56, help="Inside the review capacity."),
            },
        )
    with table_col.container(key="compact_queue"):
        if len(display):
            pages = (len(display) + 9) // 10
            page = st.selectbox("Queue page", range(1, pages + 1), format_func=lambda i: f"{i} of {pages}")
            for _, item in display.iloc[(page-1)*10:page*10].iterrows():
                incident = int(item["Incident"])
                label = f"#{item.Position}   \u00b7   {incident}   \u00b7   {item['Predicted grade']}"
                if item["In review set"]:
                    label += "   \u00b7   Review"
                if st.button(label, key=f"compact-{org_id}-{incident}", width="stretch"):
                    st.session_state.update(selected_incident=(int(org_id), incident), page="Investigation")
                    st.rerun()
    selected_rows = list(event.selection.rows)
    clicked_id = None
    if selected_rows:
        row_index = int(selected_rows[0])
        if 0 <= row_index < len(display):
            clicked_id = int(display.iloc[row_index]["Incident"])
    click_marker = None if clicked_id is None else (int(org_id), clicked_id)
    row_changed = click_marker is not None and st.session_state.get("last_queue_click") != click_marker
    if clicked_id is None:
        st.session_state["last_queue_click"] = None
    elif row_changed:
        st.session_state["selected_incident"] = click_marker
        st.session_state["last_queue_click"] = click_marker
        st.session_state[f"incident-list-{org_id}"] = None
    visible_ids = [int(value) for value in display["Incident"].tolist()]
    list_key = f"incident-list-{org_id}"
    if st.session_state.get(list_key) not in (None, *visible_ids):
        st.session_state[list_key] = None
    picked = st.selectbox(
        "Incident to investigate",
        visible_ids,
        index=None,
        placeholder="Choose an incident from the filtered queue",
        format_func=lambda value: f"Incident {value}",
        key=list_key,
    )
    previous_pick = st.session_state.get("last_list_pick")
    if picked is not None and picked != previous_pick and not row_changed:
        st.session_state["selected_incident"] = (int(org_id), int(picked))
        if selected_rows:
            st.session_state["last_list_pick"] = picked
            st.session_state["clear_queue_row"] = True
            st.rerun()
    st.session_state["last_list_pick"] = picked
    stored = st.session_state.get("selected_incident")
    row = None
    if stored and stored[0] == int(org_id):
        match = ranked.loc[ranked.IncidentId.eq(stored[1])]
        if not match.empty:
            row = match.iloc[0]
    with panel_col:
        panels.investigation_panel(row, int(org_id), method, int(capacity))
        if row is not None:
            st.caption("Automatic closure stays disabled. This incident stays in analyst review.")
            if st.button("Open full investigation", width="stretch"):
                st.session_state["page"] = "Investigation"
                st.rerun()


def investigation():
    panels.page_header("Incident investigation", "Model prediction, rank position and observed evidence for the selected incident.")
    if st.button("Back to queue", icon=":material/arrow_back:"):
        st.session_state["page"] = "Incident queue"
        st.rerun()
    stored = st.session_state.get("selected_incident")
    if not stored:
        st.write("Select an incident in the queue first.")
        return
    org_id, incident_id = stored
    ranked = ranked_org(int(org_id))
    row = ranked.loc[ranked.IncidentId.eq(incident_id)]
    if row.empty:
        st.error("The selected incident is not in this organisation queue.")
        return
    row = row.iloc[0]
    st.header(f"Incident {incident_id} \u00b7 Organisation {org_id}")
    a, b, c, d = st.columns(4)
    a.metric("TriageLens position", int(row.content_position))
    b.metric("Rarity position", int(row.rarity_position))
    c.metric("Predicted grade", row.predicted_grade)
    predicted_probability = {
        "BP": row.forest_proba_bp,
        "FP": row.forest_proba_fp,
        "TP": row.forest_proba_tp,
    }[row.predicted_grade]
    d.metric("Forest class probability estimate", f"{predicted_probability:.3f}")
    st.caption(
        "The predicted grade is the Part 4b random forest. Its class probability estimate is not calibrated confidence. "
        "The linear SVM stays available as a comparison model."
    )
    panels.classifier_comparison(row)
    st.subheader("Ranking explanation")
    st.write(
        "Content priority combines 75% of the detector-rarity percentile and 25% of evidence breadth. "
        "Breadth averages the alert-count and entity-type-count percentiles against the frozen fit history."
    )
    st.write(
        f"Rarity percentile {row.rarity_percentile:.3f}. "
        f"Breadth percentile {row.breadth_percentile:.3f}. "
        f"Content score {row.content_score:.4f}."
    )
    st.subheader("Attributes")
    attrs = {
        "Evidence rows": int(row.evidence_count),
        "Alerts": int(row.alert_count),
        "Detectors": int(row.detector_count),
        "Entity types": int(row.entity_type_count),
        "Impacted evidence": int(row.impacted_evidence_count),
        "Duration": panels._duration(row.duration_seconds),
        "Dominant detector": row.dominant_detector,
        "Dominant category": row.dominant_category,
        "Detector ids": ", ".join(str(value) for value in list(row.detector_ids)) if row.detector_ids is not None else "",
        "MITRE techniques": ", ".join(str(value) for value in list(row.mitre_techniques)) if row.mitre_techniques is not None else "",
        "First event": "" if pd.isna(row.first_event_at) else str(row.first_event_at),
        "Last event": "" if pd.isna(row.last_event_at) else str(row.last_event_at),
    }
    st.dataframe(pd.DataFrame({"Attribute": list(attrs), "Value": ["" if v is None else str(v) for v in attrs.values()]}), hide_index=True)
    st.caption(f"Attack-model decision margin {row.attack_margin:.3f}. This is a margin, not a probability.")
    st.write("Analyst-review recommendation: keep this incident in analyst review. Automatic closure is disabled.")
    replay = get_history() if st.session_state.get("history_on") else None
    if replay is not None:
        grades, ranks = replay
        expert = ranks.loc[ranks.OrgId.eq(org_id) & ranks.IncidentId.eq(incident_id), "QueueRank"]
        actual = grades.loc[grades.OrgId.eq(org_id) & grades.IncidentId.eq(incident_id), "IncidentGrade"]
        st.subheader("Historical comparison")
        if expert.empty:
            st.write("Expert rank: not in the published top twenty, so the expert rank is unknown.")
        else:
            st.write(f"Expert rank: {int(expert.iloc[0])}.")
        if actual.empty:
            st.write("Analyst grade: not recorded for this incident.")
        else:
            st.write(f"Analyst grade: {GRADE_LABELS.get(actual.iloc[0], actual.iloc[0])}.")
        st.caption(
            "Retrospective development labels. These labels were hidden at inference. Development incidents can overlap training data."
        )


def evaluation():
    import plotly.express as px

    from app.evaluation import (
        breadth_rows,
        cluster_rows,
        configuration_rows,
        confusion_frame,
        evaluation_tables,
        ranking_rows,
    )

    panels.page_header("Model evaluation", "Saved aggregate results from the committed reports. These are historical measurements, not live scores from this session.")
    section = st.selectbox("Evidence", ["Queue ranking", "Grading and regression", "Clustering and novelty", "Closure safety"])
    tables = evaluation_tables()
    final = tables["final_ranking"]
    methods = {row["method"]: row for row in final["methods"]}
    content = methods["content"]
    rarity = methods["rarity"]
    positions = final["queues"] * 10
    content_matches = round(content["expert_agreement"] * positions)
    rarity_matches = round(rarity["expert_agreement"] * positions)
    intervals = final["intervals"]

    if section == "Queue ranking":
        st.subheader("Queue ranking")
        st.dataframe(pd.DataFrame([
            {
                "Method": "Content ranking",
                "Expert agreement": f"{content['expert_agreement']:.2%}",
                "95% interval": (
                    f"{intervals['expert_agreement']['content']['low']:.2%} to "
                    f"{intervals['expert_agreement']['content']['high']:.2%}"
                ),
                "Expert matches": content_matches,
                "Precision@10": f"{content['precision_at_10']:.2%}",
                "Recall@10": f"{content['recall_at_10']:.2%}",
                "Attacks found in the top ten": content["attacks_found"],
            },
            {
                "Method": "Detector rarity",
                "Expert agreement": f"{rarity['expert_agreement']:.2%}",
                "95% interval": "Not published for rarity alone",
                "Expert matches": rarity_matches,
                "Precision@10": f"{rarity['precision_at_10']:.2%}",
                "Recall@10": f"{rarity['recall_at_10']:.2%}",
                "Attacks found in the top ten": rarity["attacks_found"],
            },
        ]), hide_index=True, width="stretch")
        gain = intervals["expert_agreement"]["gain_over_rarity"]
        attack_gain = intervals["attacks_per_ten"]["gain_over_rarity"]
        st.caption(
            f"Final comparison on {final['queues']} organisations excluded from fitting, "
            f"{positions:,} review positions. Expert agreement is not confirmed attack detection. "
            f"Content minus detector rarity is {gain['mean'] * 100:.2f} percentage points "
            f"(95% interval {gain['low'] * 100:.2f} to {gain['high'] * 100:.2f}). "
            f"The attack-yield difference is {attack_gain['mean']:.3f} attacks per ten "
            f"(95% interval {attack_gain['low']:.3f} to {attack_gain['high']:.3f}), which includes zero."
        )

        st.subheader("Development ranking methods")
        warm = pd.DataFrame(ranking_rows(tables["ranking"], "warm"))
        st.dataframe(warm, hide_index=True, width="stretch")
        chart = px.bar(
            warm,
            x="Expert agreement",
            y="Method",
            orientation="h",
            title="Development expert agreement at ten reviews",
        )
        chart.update_traces(marker_color="#007d79")
        chart.update_layout(
            yaxis={"categoryorder": "total ascending"},
            margin={"l": 10, "r": 10, "t": 40, "b": 10},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font={"family": "Source Sans 3, sans-serif", "size": 13},
            xaxis={"gridcolor": "rgba(127,127,127,0.18)", "zeroline": False},
        )
        st.plotly_chart(chart, width="stretch")
        st.caption(
            "388 development queues with release history. Content was selected for warm queues and for queues without history. "
            "Collaborative methods cover fewer candidates natively. Attack counts are confirmed attacks, not expert matches."
        )
        with st.expander("Simulated cold start, with query history withheld"):
            st.dataframe(pd.DataFrame(ranking_rows(tables["ranking"], "withheld_history")), hide_index=True, width="stretch")
            st.caption(
                "The three collaborative methods and the hybrid then used content for every candidate, "
                "so they reproduced the content order and their native collaborative coverage is zero."
            )
        with st.expander("Evidence breadth on its own"):
            st.dataframe(pd.DataFrame(breadth_rows(tables["sensitivity"])), hide_index=True, width="stretch")
            st.caption("Post-selection development comparison. It did not update the frozen ranker.")

    if section == "Grading and regression":
        development = tables["development"]
        st.subheader("Supervised grading")
        st.caption(
            "Development folds, 821,950 incidents from 4,575 organisations. "
            "The selected grade recipe is linear SVM balanced. The selected attack recipe is linear SVM undersampled. "
            "KNN and RBF SVM used capped fitting samples, so these scores compare bounded recipes."
        )
        grade_tab, attack_tab = st.tabs(["Three-class grade", "True positive versus other"])
        with grade_tab:
            st.dataframe(pd.DataFrame(configuration_rows(development, "grade")), hide_index=True, width="stretch")
            selected = development["evaluation"]["targets"]["grade"]
            chosen = selected["configurations"][selected["selected"]]
            matrix = confusion_frame(chosen["pooled"]["confusion"], selected["classes"])
            st.write("Pooled development confusion matrix for the selected grade model")
            st.dataframe(matrix, width="stretch")
            st.caption("Rows are the actual grade. Columns are the predicted grade. BP, FP and TP are benign positive, false positive and true positive.")
        with attack_tab:
            st.dataframe(pd.DataFrame(configuration_rows(development, "attack")), hide_index=True, width="stretch")
        with st.expander("Saved development ROC and precision-recall curves"):
            st.image(
                str(Path(__file__).resolve().parents[1] / "reports/04_supervised/attack_curves.png"),
                caption="Development fold 0. Best recipe per family. Saved figure, not a live score.",
            )

        forest = tables["forest"]["grade"]
        st.subheader("Reserved organisations")
        st.caption(
            "Reserved-organisation results. The live grading model is a reconstruction of the Part 4 linear SVM, refit on development data. "
            "The follow-up forest is shown separately. The 0.60 macro-F1 target was missed."
        )
        forest_rows = []
        for key, name in (("p4_svm", "Original Part 4 linear SVM"), ("lookup", "Detector lookup"), ("forest", "Follow-up forest")):
            item = forest[key]
            low, high = item["pooled_macro_f1_95"]
            forest_rows.append({
                "Model": name,
                "Pooled macro-F1": round(item["macro_f1"], 4),
                "95% interval": f"{low:.4f} to {high:.4f}",
                "Incidents": item["rows"],
            })
        st.dataframe(pd.DataFrame(forest_rows), hide_index=True, width="stretch")
        holdout = tables["supervised"]
        holdout_matrix = confusion_frame(holdout["grade"]["grade"]["confusion"], ["BenignPositive", "FalsePositive", "TruePositive"])
        st.write("Reserved-organisation confusion matrix for the Part 4 grade model")
        st.dataframe(holdout_matrix, width="stretch")
        slices = holdout["tp_recall_slices"]["grade"]
        st.write("True-positive recall of the Part 4 grade model on reserved organisations")
        st.dataframe(pd.DataFrame([
            {
                "Slice": "Known dominant detector",
                "Incidents": slices["known_detector"]["incidents"],
                "True positives": slices["known_detector"]["tp_support"],
                "Detected": slices["known_detector"]["tp_detected"],
                "TP recall": round(slices["known_detector"]["tp_recall"], 4),
            },
            {
                "Slice": "Unseen dominant detector",
                "Incidents": slices["unseen_detector"]["incidents"],
                "True positives": slices["unseen_detector"]["tp_support"],
                "Detected": slices["unseen_detector"]["tp_detected"],
                "TP recall": round(slices["unseen_detector"]["tp_recall"], 4),
            },
            {
                "Slice": "Single alert",
                "Incidents": slices["single_alert"]["incidents"],
                "True positives": slices["single_alert"]["tp_support"],
                "Detected": slices["single_alert"]["tp_detected"],
                "TP recall": round(slices["single_alert"]["tp_recall"], 4),
            },
            {
                "Slice": "Multiple alerts",
                "Incidents": slices["multi_alert"]["incidents"],
                "True positives": slices["multi_alert"]["tp_support"],
                "Detected": slices["multi_alert"]["tp_detected"],
                "TP recall": round(slices["multi_alert"]["tp_recall"], 4),
            },
        ]), hide_index=True, width="stretch")

        st.subheader("Ridge regression")
        ridge_dev = development["ridge"]["pooled"]
        ridge_hold = tables["forest"]["regression"]["holdout"]
        st.dataframe(pd.DataFrame([
            {"Split": "Development", "Model": "Ridge", "MAE": round(ridge_dev["ridge"]["mae"], 4), "RMSE": round(ridge_dev["ridge"]["rmse"], 4), "R squared": round(ridge_dev["ridge"]["r2"], 4)},
            {"Split": "Development", "Model": "Fit-mean baseline", "MAE": round(ridge_dev["fit_mean_baseline"]["mae"], 4), "RMSE": round(ridge_dev["fit_mean_baseline"]["rmse"], 4), "R squared": round(ridge_dev["fit_mean_baseline"]["r2"], 4)},
            {"Split": "Reserved organisations", "Model": "Ridge", "MAE": round(ridge_hold["ridge"]["mae"], 4), "RMSE": round(ridge_hold["ridge"]["rmse"], 4), "R squared": round(ridge_hold["ridge"]["r2"], 4)},
            {"Split": "Reserved organisations", "Model": "Fit-mean baseline", "MAE": round(ridge_hold["fit_mean"]["mae"], 4), "RMSE": round(ridge_hold["fit_mean"]["rmse"], 4), "R squared": round(ridge_hold["fit_mean"]["r2"], 4)},
            {"Split": "Reserved organisations", "Model": "Linear regression", "MAE": round(ridge_hold["linear"]["mae"], 4), "RMSE": round(ridge_hold["linear"]["rmse"], 4), "R squared": round(ridge_hold["linear"]["r2"], 4)},
            {"Split": "Reserved organisations", "Model": "Polynomial degree 2", "MAE": round(ridge_hold["polynomial_d2"]["mae"], 4), "RMSE": round(ridge_hold["polynomial_d2"]["rmse"], 4), "R squared": round(ridge_hold["polynomial_d2"]["r2"], 4)},
            {"Split": "Reserved organisations", "Model": "Linear detector rate", "MAE": round(ridge_hold["linear_detector_rate"]["mae"], 4), "RMSE": round(ridge_hold["linear_detector_rate"]["rmse"], 4), "R squared": round(ridge_hold["linear_detector_rate"]["r2"], 4)},
        ]), hide_index=True, width="stretch")
        st.caption(
            f"Development ridge used {development['ridge']['pooled_pairs']:,} organisation pairs. "
            "Ridge predicts a rate. It is not the queue ranker."
        )

    if section == "Clustering and novelty":
        queue = tables["unsupervised"]["queue_comparison"]
        clustering = tables["unsupervised"]["clustering"]
        st.subheader("Unsupervised novelty")
        st.dataframe(pd.DataFrame([
            {
                "Order": "Detector rarity",
                "Confirmed attacks in ten reviews": queue["detector_rarity"]["attacks"],
                "Mean attacks per ten": round(queue["detector_rarity"]["attacks_per_ten"], 3),
            },
            {
                "Order": "DBSCAN novelty",
                "Confirmed attacks in ten reviews": queue["dbscan_novelty"]["attacks"],
                "Mean attacks per ten": round(queue["dbscan_novelty"]["attacks_per_ten"], 3),
            },
        ]), hide_index=True, width="stretch")
        st.caption(
            f"Development comparison on {queue['queues']} queues and {queue['candidates']:,} candidates."
        )
        variance = sum(clustering["pca_variance"])
        st.write(
            f"Clustering used {clustering['sample_incidents']:,} development incidents from "
            f"{clustering['sample_organisations']:,} organisations. "
            f"PCA kept {clustering['pca_components']} components, "
            f"{variance:.1%} of the sample variance. "
            f"The silhouette choice was {clustering['selected_k']['K-Means']} K-Means clusters and "
            f"{clustering['selected_k']['Ward CAH']} Ward clusters. "
            f"DBSCAN used min_samples {clustering['dbscan']['selected']['min_samples']} and "
            f"eps {clustering['dbscan']['selected']['eps']:.6f}, with "
            f"{clustering['dbscan']['selected']['clusters']} clusters and "
            f"{clustering['dbscan']['selected']['coverage']:.1%} of points assigned."
        )
        st.dataframe(pd.DataFrame(cluster_rows(tables["unsupervised"])), hide_index=True, width="stretch")
        st.caption("Largest groups, plus DBSCAN noise. Attack share is the share of true positives in that group. Clusters describe patterns; they are not triage grades.")
        figures = st.columns(3)
        figures[0].image(str(Path(__file__).resolve().parents[1] / "reports/05_unsupervised/cluster_selection.png"), caption="K-Means elbow and silhouette")
        figures[1].image(str(Path(__file__).resolve().parents[1] / "reports/05_unsupervised/ward_dendrogram.png"), caption="Ward dendrogram")
        figures[2].image(str(Path(__file__).resolve().parents[1] / "reports/05_unsupervised/pca_clusters.png"), caption="Clusters on the first two principal components")

    if section == "Closure safety":
        safety = tables["supervised"]["safety"]
        st.subheader("Automatic closure")
        st.write(
            f"Disabled. At the fixed diagnostic cutoff of {safety['cutoff']}, "
            f"{safety['closed']:,} closures were proposed, including {safety['true_positives_closed']} confirmed attacks "
            f"({safety['risk']:.2%} observed risk). No tested cutoff met the 1% limit."
        )

    st.link_button("Open the project reports", "https://github.com/jessem8/triagelens/tree/main/reports")
    st.subheader("Artifacts")
    st.caption(f"Private model revision {MODEL_REVISION[:10]} \u00b7 Demo revision {DATA_REVISION[:10]}")


def documentation():
    panels.page_header("Documentation", "Model card, user guide, monitoring, contracts, deployment, provenance and limitations.")
    docs = Path(__file__).resolve().parent / "docs"
    pages = {
        "Model card": "model-card.md",
        "User guide": "user-guide.md",
        "Monitoring": "monitoring.md",
        "Inputs and outputs": "io-contract.md",
        "Deployment": "deployment.md",
        "Provenance": "provenance.md",
        "Reproducibility": "reproducibility.md",
        "Limitations": "limitations.md",
        "Attribution": "attribution.md",
    }
    choice = st.selectbox("Document", list(pages))
    st.markdown((docs / pages[choice]).read_text(encoding="utf-8"))


PAGES = {
    "Overview": overview,
    "Incident queue": queue_page,
    "Investigation": investigation,
    "Model evaluation": evaluation,
    "Documentation": documentation,
}

requested = st.query_params.get("page")
if requested in PAGES and st.session_state.get("query_page") != requested:
    st.session_state["page"] = requested
    st.session_state["query_page"] = requested
current = st.session_state.get("page", "Overview")
sidebar_brand()
choice = st.sidebar.radio("Workspace", list(PAGES), index=list(PAGES).index(current), key=f"nav-{current}")
if choice != current:
    st.session_state["page"] = choice
    st.rerun()
sidebar_closure_note()
if current in ("Overview", "Incident queue", "Investigation"):
    try:
        resources()
    except (OSError, ValueError, TypeError, ImportError) as error:
        st.error("Scoring is unavailable. Check private repository access, model versions and checksums.")
        st.caption(f"Startup check: {type(error).__name__}. Evaluation and documentation remain available.")
        st.stop()
PAGES[current]()
