"""Presentation pieces for the TriageLens analyst workspace. Owner: design (app/ui).

These render real values passed in by the page. They compute nothing the
engine does not already provide, and they never invent placeholder rows.
"""

from __future__ import annotations

import html
from datetime import datetime

import pandas as pd
import streamlit as st

GRADE_NAMES = {"TP": "True positive", "BP": "Benign positive", "FP": "False positive"}


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _num(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "–"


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


def _stamp(value) -> str:
    if value is None or pd.isna(value):
        return "Not recorded"
    try:
        return pd.Timestamp(value).strftime("%d %b %Y, %H:%M")
    except (ValueError, TypeError):
        return _e(value)


def _split(value) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none"}:
        return []
    for sep in (";", ",", "|"):
        if sep in text:
            return [part.strip() for part in text.split(sep) if part.strip()]
    return [text]


def page_header(title: str, lead: str | None = None, meta: str | None = None) -> None:
    lead_html = f'<p class="tl-lead">{_e(lead)}</p>' if lead else ""
    meta_html = f'<p class="tl-meta">{meta}</p>' if meta else ""
    st.markdown(
        f'<div class="tl-page-head"><h1>{_e(title)}</h1>{lead_html}{meta_html}</div>',
        unsafe_allow_html=True,
    )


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


def closure_notice() -> None:
    st.markdown(
        """
<div class="tl-closure">
  <span class="tl-closure-dot" aria-hidden="true"></span>
  <div><b>Automatic closure stays disabled.</b> The fixed diagnostic cutoff proposed 1,256 closures,
  of which 59 were confirmed attacks (4.70% observed risk). No tested cutoff met the 1% maximum confirmed-attack risk.</div>
</div>
""",
        unsafe_allow_html=True,
    )


def queue_summary(org_id: int, total: int, shown: int, capacity: int, method: str, in_review_filtered: int) -> None:
    filtered = "" if shown == total else f' · <b>{_num(shown)}</b> shown after filters &middot; {_num(in_review_filtered)} in review'
    st.markdown(
        f"""
<div class="tl-qsum">
  <div><span class="tl-k">Organisation {_e(org_id)}</span><span class="tl-q"><b>{_num(total)}</b> eligible incidents{filtered}</span></div>
  <div class="tl-qsum-r"><span class="tl-k">Review set</span><span class="tl-q">Top <b>{int(capacity)}</b> by {_e(method)}</span></div>
</div>
""",
        unsafe_allow_html=True,
    )


def investigation_panel(row: pd.Series | None, org_id: int, method: str, capacity: int) -> None:
    if row is None:
        st.markdown(
            """
<div class="tl-panel tl-panel-empty">
  <div class="tl-panel-title">Investigation</div>
  <p>Select a row in the queue to inspect one incident: its model prediction, the observed evidence, and where each ranking method placed it.</p>
  <ul class="tl-legend">
    <li><i class="d-model"></i>Prediction from the trained model</li>
    <li><i class="d-obs"></i>Observed in the incident snapshot</li>
    <li><i class="d-hist"></i>Historical expert outcome, never a model input</li>
  </ul>
</div>
""",
            unsafe_allow_html=True,
        )
        return

    grade = str(row.predicted_grade)
    grade_name = GRADE_NAMES.get(grade, grade)
    forest_ready = "forest_grade" in row.index and pd.notna(row.get("forest_grade"))
    if forest_ready:
        probability = {
            "BP": row.get("forest_proba_bp"),
            "FP": row.get("forest_proba_fp"),
            "TP": row.get("forest_proba_tp"),
        }.get(grade)
        try:
            probability_text = f"{float(probability):.3f}"
        except (TypeError, ValueError):
            probability_text = "–"
        svm_grade = _label(row.get("svm_grade")) if "svm_grade" in row.index and pd.notna(row.get("svm_grade")) else "–"
        margin = row.get("svm_grade_margin") if "svm_grade_margin" in row.index and pd.notna(row.get("svm_grade_margin")) else row.grade_margin
        model_block = f"""
<div class="tl-grade"><span class="tl-grade-code">{_e(grade)}</span><span>{_e(grade_name)}</span></div>
<p class="tl-note">Random forest, primary classifier.</p>
<dl class="tl-kv">
<dt>Forest class probability estimate</dt><dd>{_e(probability_text)}</dd>
<dt>SVM comparison grade</dt><dd>{_e(svm_grade)}</dd>
<dt>SVM decision margin</dt><dd>{float(margin):.3f}</dd>
<dt>Attack-model margin</dt><dd>{row.attack_margin:.3f}</dd>
</dl>
<p class="tl-note">The forest estimate is not calibrated confidence. The SVM margin is not a probability.</p>
"""
    else:
        model_block = f"""
<div class="tl-grade"><span class="tl-grade-code">{_e(grade)}</span><span>{_e(grade_name)}</span></div>
<dl class="tl-kv">
<dt>SVM decision margin</dt><dd>{row.grade_margin:.3f}</dd>
<dt>Attack-model margin</dt><dd>{row.attack_margin:.3f}</dd>
</dl>
<p class="tl-note">Both are SVM decision margins, not probabilities.</p>
"""
    content_pos = int(row.content_position)
    rarity_pos = int(row.rarity_position)
    in_review = (content_pos if method == "TriageLens" else rarity_pos) <= capacity
    review_chip = (
        f'<span class="tl-chip tl-chip-on">In top {int(capacity)}</span>'
        if in_review
        else f'<span class="tl-chip">Outside top {int(capacity)}</span>'
    )
    detectors = _split(row.get("detector_ids"))
    mitre = _split(row.get("mitre_techniques"))
    det_html = "".join(f"<span class='tl-tag'>{_e(d)}</span>" for d in detectors[:12]) or "<span class='tl-muted'>None listed</span>"
    mitre_html = "".join(f"<span class='tl-tag'>{_e(m)}</span>" for m in mitre[:12]) or "<span class='tl-muted'>None listed</span>"
    extra_det = f" <span class='tl-muted'>+{len(detectors) - 12} more</span>" if len(detectors) > 12 else ""
    extra_mitre = f" <span class='tl-muted'>+{len(mitre) - 12} more</span>" if len(mitre) > 12 else ""

    st.markdown(
        f"""
<div class="tl-panel">
  <div class="tl-panel-head">
    <div><div class="tl-panel-title">Incident {_e(int(row.IncidentId))}</div>
    <div class="tl-muted">Organisation {_e(org_id)}</div></div>
    {review_chip}
  </div>

  <div class="tl-sec"><span class="tl-sec-h"><i class="d-model"></i>Model prediction</span>
    {model_block}
  </div>

  <div class="tl-sec"><span class="tl-sec-h"><i class="d-model"></i>Rank position</span>
    <div class="tl-ranks">
      <div><span class="tl-k">TriageLens</span><span class="tl-rank">{content_pos}</span></div>
      <div><span class="tl-k">Detector rarity</span><span class="tl-rank">{rarity_pos}</span></div>
    </div>
    <dl class="tl-kv">
      <dt>Content score</dt><dd>{row.content_score:.4f}</dd>
      <dt>Rarity percentile</dt><dd>{row.rarity_percentile:.3f}</dd>
      <dt>Breadth percentile</dt><dd>{row.breadth_percentile:.3f}</dd>
    </dl>
    <p class="tl-note">Content priority combines 75% detector-rarity percentile and 25% evidence breadth.</p>
  </div>

  <div class="tl-sec"><span class="tl-sec-h"><i class="d-obs"></i>Observed evidence</span>
    <dl class="tl-kv">
      <dt>Evidence rows</dt><dd>{_num(row.evidence_count)}</dd>
      <dt>Alerts</dt><dd>{_num(row.alert_count)}</dd>
      <dt>Detectors</dt><dd>{_num(row.detector_count)}</dd>
      <dt>Entity types</dt><dd>{_num(row.entity_type_count)}</dd>
      <dt>Impacted evidence</dt><dd>{_num(row.impacted_evidence_count)}</dd>
      <dt>Duration</dt><dd>{_duration(row.duration_seconds)}</dd>
      <dt>Dominant category</dt><dd>{_e(row.dominant_category)}</dd>
      <dt>Dominant detector</dt><dd>{_e(row.dominant_detector)}</dd>
      <dt>First event</dt><dd>{_stamp(row.get("first_event_at"))}</dd>
      <dt>Last event</dt><dd>{_stamp(row.get("last_event_at"))}</dd>
    </dl>
    <div class="tl-tags-h">Detectors</div><div class="tl-tags">{det_html}{extra_det}</div>
    <div class="tl-tags-h">MITRE techniques</div><div class="tl-tags">{mitre_html}{extra_mitre}</div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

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
