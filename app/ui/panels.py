"""Presentation pieces for the TriageLens analyst workspace. Owner: design (app/ui).

These render real values passed in by the page. They compute nothing the
engine does not already provide, and they never invent placeholder rows.
"""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

GRADE_NAMES = {"TP": "True positive", "BP": "Benign positive", "FP": "False positive"}


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _duration(seconds) -> str:
    if seconds is None or pd.isna(seconds):
        return "Not recorded"
    seconds = float(seconds)
    if seconds < 90:
        return f"{seconds:,.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:,.0f} min"
    if seconds < 172800:
        return f"{seconds / 3600:,.1f} h"
    return f"{seconds / 86400:,.1f} d"


def page_header(title: str, lead: str | None = None, meta: str | None = None) -> None:
    lead_html = f'<p class="tl-lead">{_e(lead)}</p>' if lead else ""
    meta_html = f'<p class="tl-meta">{meta}</p>' if meta else ""
    st.markdown(
        f'<div class="tl-page-head"><h1>{_e(title)}</h1>{lead_html}{meta_html}</div>',
        unsafe_allow_html=True,
    )


def evidence_details(attrs):
    fields = []
    for name, value in attrs.items():
        text = _e(value) or "Not recorded"
        if name in ("Detector IDs", "MITRE techniques") and value:
            text = "".join(f'<span class="tl-code">{_e(code)}</span>' for code in value.split(", "))
        fields.append(f"<dt>{_e(name)}</dt><dd>{text}</dd>")
    st.markdown('<dl class="tl-details">' + "".join(fields) + "</dl>", unsafe_allow_html=True)


def _bar(pct: float) -> str:
    return f'<span class="tl-bar"><span style="width:{max(0.0, min(100.0, pct)):.2f}%"></span></span>'


def evidence_band() -> None:
    """Published 111-organisation aggregate. Saved figures only."""
    st.markdown(
        f"""
<div class="tl-evidence">
  <div class="tl-ev">
    <span class="tl-k">Held-out evaluation</span>
    <span class="tl-v">111 <small>organisations</small></span>
    <span class="tl-s">Previously unseen, 1,110 review positions</span>
  </div>
  <div class="tl-ev tl-ev-accent">
    <span class="tl-k">Expert matches, TriageLens</span>
    <span class="tl-v">522</span>
    {_bar(47.03)}
    <span class="tl-s">47.03% expert agreement</span>
  </div>
  <div class="tl-ev">
    <span class="tl-k">Expert matches, detector rarity</span>
    <span class="tl-v">354</span>
    {_bar(31.89)}
    <span class="tl-s">31.89% expert agreement</span>
  </div>
  <div class="tl-ev">
    <span class="tl-k">Additional expert matches</span>
    <span class="tl-v tl-plus">+168</span>
    <span class="tl-s">Same review workload. Agreement with experts, not confirmed attacks.</span>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )


def queue_summary(total: int, shown: int, capacity: int, method: str, in_review_filtered: int) -> None:
    st.markdown(
        f'<div class="tl-summary"><strong>{shown:,} of {total:,} incidents</strong>'
        f'<span>{in_review_filtered} of {capacity} review slots visible</span>'
        f'<span>Ranked by {_e(method)}</span></div>', unsafe_allow_html=True,
    )


def preview(row, position_col):
    """Show the same incident as the selection, or preview the highest visible rank."""
    grade = str(row.predicted_grade)
    comparison = "Models agree" if row.classifiers_agree else "Models disagree"
    marker = "tl-agree" if row.classifiers_agree else "tl-disagree"
    probability = row[f"forest_proba_{grade.lower()}"]
    st.markdown(f"""
<div class="tl-preview">
  <div class="tl-preview-head"><span>Incident {int(row.IncidentId)}</span><b>#{int(row[position_col])}</b></div>
  <div class="tl-muted">{_e(row.dominant_category)} &middot; Detector {_e(row.dominant_detector)}</div>
  <div class="tl-prediction">{_e(GRADE_NAMES[grade])}</div>
  <span class="{marker}">{comparison}</span>
  <dl class="tl-kv">
    <dt>Forest estimate ({_e(grade)})</dt><dd>{probability:.1%}</dd>
    <dt>SVM grade</dt><dd>{_e(row.svm_grade)}</dd>
    <dt>SVM margin</dt><dd>{row.svm_grade_margin:.3f}</dd>
  </dl>
  <div class="tl-counts"><span><b>{int(row.alert_count):,}</b>Alerts</span>
  <span><b>{int(row.evidence_count):,}</b>Evidence</span>
  <span><b>{int(row.entity_type_count)}</b>Entity types</span></div>
</div>""", unsafe_allow_html=True)


def _label(value) -> str:
    text = "" if value is None else str(value)
    return {"BenignPositive": "BP", "FalsePositive": "FP", "TruePositive": "TP"}.get(text, text)


def classifier_comparison(row: pd.Series) -> None:
    """Side-by-side forest and SVM grades for one incident.

    Renders nothing until the forest prediction is actually on the row, so the
    page never shows a placeholder second classifier. Forest values are class
    probability estimates. SVM values are decision margins. Neither is labelled
    as calibrated confidence.
    """
    if "forest_grade" not in row.index or pd.isna(row.get("forest_grade")):
        return

    forest = _label(row.get("forest_grade"))
    svm = _label(row.get("svm_grade") if "svm_grade" in row.index and pd.notna(row.get("svm_grade")) else row.get("predicted_grade"))
    margin = row.get("svm_grade_margin") if "svm_grade_margin" in row.index and pd.notna(row.get("svm_grade_margin")) else row.get("grade_margin")
    agree = forest == svm
    chip = (
        f'<span class="tl-agree">Both predict {_e(forest)}</span>'
        if agree
        else f'<span class="tl-disagree">Disagree · forest {_e(forest)}, SVM {_e(svm)}</span>'
    )

    probs = []
    for key, code in (("forest_proba_bp", "BP"), ("forest_proba_fp", "FP"), ("forest_proba_tp", "TP")):
        if key in row.index and pd.notna(row.get(key)):
            value = float(row.get(key))
            probs.append(
                f'<div class="tl-prob"><span>{code}</span><span class="tl-bar"><span style="width:{max(0.0, min(1.0, value)) * 100:.1f}%"></span></span><span>{value:.2f}</span></div>'
            )
    prob_html = "".join(probs) if probs else '<p class="tl-note">Class probability estimates are not available for this incident.</p>'
    try:
        margin_text = f"{float(margin):.3f}"
    except (TypeError, ValueError):
        margin_text = "–"

    st.markdown(
        f"""
<div class="tl-compare">
  <div class="tl-compare-head">
    <div class="tl-compare-title">Classifier comparison</div>
    {chip}
  </div>
  <div class="tl-compare-grid">
    <div class="tl-model tl-model-primary">
      <div class="tl-model-k"><span class="tl-model-name">Random forest</span><span class="tl-badge">Primary</span></div>
      <div class="tl-grade"><span class="tl-grade-code">{_e(forest)}</span><span>{_e(GRADE_NAMES.get(forest, forest))}</span></div>
      <div class="tl-tags-h">Class probability estimates</div>
      {prob_html}
      <p class="tl-note">These are the forest's class probability estimates, not calibrated confidence.</p>
    </div>
    <div class="tl-model">
      <div class="tl-model-k"><span class="tl-model-name">Linear SVM</span><span class="tl-badge-muted">Comparison</span></div>
      <div class="tl-grade"><span class="tl-grade-code">{_e(svm)}</span><span>{_e(GRADE_NAMES.get(svm, svm))}</span></div>
      <div class="tl-tags-h">Decision margin</div>
      <div class="tl-margin">{_e(margin_text)}</div>
      <p class="tl-note">This is an SVM decision margin, not a probability and not calibrated confidence.</p>
    </div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )
