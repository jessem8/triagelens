"""Visual system for the TriageLens analyst workspace.

macOS-inspired analyst workspace on the existing TriageLens identity:
Source Sans 3, the Carbon Ops teal palette, Lucide-weight strokes, and
rounded tactile controls. Colours follow Streamlit's active light or dark
theme through its CSS variables, so both themes stay legible.

Call `apply_theme()` once, right after `st.set_page_config`.
Call `sidebar_brand()` once at the top of the sidebar.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

_CSS = """
<style>
@font-face { font-family: "Source Sans 3"; src: url("app/static/SourceSans3-Regular.ttf") format("truetype"); font-weight: 400 500; font-style: normal; font-display: swap; }
@font-face { font-family: "Source Sans 3"; src: url("app/static/SourceSans3-Semibold.ttf") format("truetype"); font-weight: 600 700; font-style: normal; font-display: swap; }
.stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp textarea, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp li, .stApp td, .stApp th, [data-testid="stSidebar"] * , [data-testid="stMetricValue"] {
  font-family: "Source Sans 3", system-ui, -apple-system, "Segoe UI", sans-serif;
}
[data-testid="stIconMaterial"], .material-symbols-rounded, span[class*="material-symbols"] { font-family: "Material Symbols Rounded" !important; }
.stApp, [data-testid="stSidebar"], [data-testid="stHeader"], body {
  --tl-accent: light-dark(#007d79, #08bdba);
  --tl-accent-text: light-dark(#005d5d, #3ddbd9);
  --tl-text: light-dark(#161616, #f4f4f4);
  --tl-bg: light-dark(#ffffff, #1b1c1e);
  --tl-panel: light-dark(#f4f5f6, #242527);
  --tl-side: light-dark(#f1f2f3, #151617);
  --tl-raised: light-dark(#ffffff, #343538);
  --tl-hair: color-mix(in srgb, var(--tl-text) 10%, transparent);
  --tl-hair-strong: color-mix(in srgb, var(--tl-text) 18%, transparent);
  --tl-muted: color-mix(in srgb, var(--tl-text) 68%, transparent);
  --tl-fill: color-mix(in srgb, var(--tl-text) 6%, transparent);
  --tl-sel: color-mix(in srgb, var(--tl-accent) 16%, transparent);
  --tl-r-ctl: 8px;
  --tl-r-panel: 12px;
}

[data-testid="stAppDeployButton"] { display: none; }

/* Two soft cloud layers drift behind the workspace, clear of the controls. */
.stApp {
  isolation: isolate;
  --tl-mist: light-dark(#1eb8aa, #10b8ae);
  --tl-haze: light-dark(#65a7d9, #438ec3);
}
.stApp::before, .stApp::after {
  content: "";
  position: fixed;
  inset: -23%;
  pointer-events: none;
  z-index: -1;
  background:
    radial-gradient(ellipse 44% 46% at 78% 19%, var(--tl-mist), transparent),
    radial-gradient(ellipse 39% 50% at 19% 79%, var(--tl-haze), transparent);
  mask: url("app/static/fog.svg") center / 100% 100%;
  opacity: .38;
  animation: tl-drift 13s -4s ease-in-out infinite alternate;
}
.stApp::after {
  background:
    radial-gradient(ellipse 38% 48% at 37% 20%, var(--tl-mist), transparent),
    radial-gradient(ellipse 42% 54% at 85% 72%, var(--tl-haze), transparent);
  opacity: .30;
  animation: tl-current 17s -10s ease-in-out infinite alternate;
}
@keyframes tl-drift {
  from { transform: translate3d(-13%, -4%, 0) scale(1.05); }
  55% { transform: translate3d(1%, 6%, 0) scale(1.17); }
  to { transform: translate3d(13%, -5%, 0) scale(1.02); }
}
@keyframes tl-current {
  from { transform: translate3d(12%, 6%, 0) scale(-1.06, 1.06); }
  to { transform: translate3d(-12%, -5%, 0) scale(-1.18, 1.18); }
}
@media (max-width: 700px) {
  .stApp::before { animation-duration: 18s; }
  .stApp::after { display: none; }
}
@media (prefers-reduced-motion: reduce), print {
  .stApp::before, .stApp::after { animation: none; }
  .stApp::after { display: none; }
}
.stApp:has(.st-key-pause-fog input:checked)::before,
.stApp:has(.st-key-pause-fog input:checked)::after { animation-play-state: paused; }
@media (prefers-reduced-motion: reduce), print {
  .st-key-pause-fog { display: none; }
}

/* page frame: compact toolbar spacing, full analytical width */
[data-testid="stMainBlockContainer"], .block-container { padding-top: 5.25rem; padding-bottom: 3rem; max-width: 1440px; }
[data-testid="stHeader"] { background: linear-gradient(var(--tl-bg), transparent); }

/* type: restrained headings, no wasted workspace */
h1 { font-size: 1.625rem !important; font-weight: 600 !important; letter-spacing: -0.015em; padding: 0 0 .25rem 0 !important; }
h2 { font-size: 1.25rem !important; font-weight: 600 !important; letter-spacing: -0.01em; }
h3 { font-size: 1.0625rem !important; font-weight: 600 !important; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--tl-muted); font-size: .875rem; }
html, body, .stApp { font-variant-numeric: tabular-nums; }

/* sidebar: translucent navigation material */
[data-testid="stSidebar"] { background: color-mix(in srgb, var(--tl-side) 82%, transparent) !important; backdrop-filter: saturate(160%) blur(24px); -webkit-backdrop-filter: saturate(160%) blur(24px); border-right: .5px solid var(--tl-hair); }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: .5rem; }
.tl-brand { display: flex; align-items: center; gap: 10px; padding: 6px 4px 14px; }
.tl-brand .tl-mark { display: flex; flex: none; }
.tl-brand strong { display: block; font-weight: 600; font-size: 1rem; letter-spacing: -0.01em; line-height: 1.15; }
.tl-brand span { display: block; font-size: .78rem; color: var(--tl-muted); line-height: 1.15; }

/* sidebar nav: a source-style list instead of radio dots */
[data-testid="stSidebar"] [role="radiogroup"] { gap: 2px; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] { padding: 6px 10px; border-radius: var(--tl-r-ctl); margin: 0; width: 100%; transition: background 160ms cubic-bezier(.2,0,0,1); cursor: pointer; }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover { background: var(--tl-fill); }
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child { display: none; }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] { background: var(--tl-sel); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p { color: var(--tl-accent-text); font-weight: 600; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] p { font-size: .9375rem; }

/* horizontal radios become segmented controls */
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] { display: inline-flex; flex-wrap: nowrap; gap: 2px; background: var(--tl-fill); border-radius: 9px; padding: 2px; width: auto; }
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] [data-testid="stRadioOption"] { margin: 0; white-space: nowrap; padding: 3px 12px; border-radius: 7px; cursor: pointer; transition: background 160ms cubic-bezier(.2,0,0,1); }
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] [data-testid="stRadioOption"] > div > div:first-child { display: none; }
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] [data-testid="stRadioOption"] p { font-size: .875rem; color: var(--tl-muted); }
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] [data-testid="stRadioOption"][data-selected="true"] { background: var(--tl-raised); box-shadow: 0 1px 2px rgba(0,0,0,.12), 0 0 0 .5px var(--tl-hair); }
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] [data-testid="stRadioOption"][data-selected="true"] p { color: var(--tl-text); font-weight: 600; }

/* inputs and buttons: rounded, quiet borders */
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div,
[data-testid="stTextInput"] [data-baseweb="input"],
[data-testid="stTextInput"] [data-baseweb="base-input"] { border-radius: var(--tl-r-ctl) !important; }
.stButton > button { border-radius: var(--tl-r-ctl); font-weight: 600; }
[data-testid="stWidgetLabel"] p { font-size: .8125rem; color: var(--tl-muted); font-weight: 600; }

/* metrics: one quiet band rather than KPI cards */
[data-testid="stMetric"] { padding: 12px 16px; border-radius: var(--tl-r-panel); background: var(--tl-panel); border: .5px solid var(--tl-hair); }
[data-testid="stMetricLabel"] p { font-size: .8125rem; color: var(--tl-muted); }
[data-testid="stMetricValue"] { font-size: 1.75rem; font-weight: 600; letter-spacing: -0.02em; }

/* tables */
[data-testid="stDataFrame"] { background: var(--tl-bg); border-radius: var(--tl-r-panel); overflow: hidden; border: .5px solid var(--tl-hair); }
[data-testid="stDataFrame"] > div { border-radius: var(--tl-r-panel); }

/* notices */
[data-testid="stAlert"] { border-radius: var(--tl-r-panel); }
[data-testid="stAlertContainer"] { border-radius: var(--tl-r-panel); }

:focus-visible { outline: 2px solid var(--tl-accent) !important; outline-offset: 2px; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
@media (max-width: 640px) { [data-testid="stMainBlockContainer"], .block-container { padding-left: 1rem; padding-right: 1rem; padding-top: 5.25rem; } h1 { font-size: 1.375rem !important; } }

/* page header */
.tl-page-head { margin: 0 0 1rem; }
.tl-page-head h1 { padding-bottom: .15rem !important; }
.tl-lead { margin: .1rem 0 0; color: var(--tl-muted); font-size: .95rem; max-width: 72ch; }
.tl-meta { margin: .2rem 0 0; color: var(--tl-muted); font-size: .85rem; }
.tl-k { display: block; font-size: .78rem; font-weight: 600; color: var(--tl-muted); letter-spacing: .01em; }
.tl-muted { color: var(--tl-muted); font-size: .85rem; }

/* overview evidence band: one strip, not four KPI cards */
.tl-evidence { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); border: .5px solid var(--tl-hair-strong); border-radius: var(--tl-r-panel); background: var(--tl-panel); overflow: hidden; margin: .25rem 0 .5rem; }
.tl-ev { padding: 16px 18px 14px; border-left: .5px solid var(--tl-hair); display: flex; flex-direction: column; gap: 4px; }
.tl-ev:first-child { border-left: 0; }
.tl-v { font-size: 2.1rem; font-weight: 600; letter-spacing: -0.025em; line-height: 1.1; color: var(--tl-text); font-variant-numeric: tabular-nums; }
.tl-v small { font-size: .95rem; font-weight: 500; color: var(--tl-muted); letter-spacing: 0; }
.tl-ev-accent .tl-v, .tl-plus { color: var(--tl-accent-text); }
.tl-s { font-size: .8rem; color: var(--tl-muted); line-height: 1.3; }
.tl-bar { display: block; height: 5px; border-radius: 3px; background: color-mix(in srgb, var(--tl-text) 10%, transparent); margin: 4px 0 2px; overflow: hidden; }
.tl-bar > span { display: block; height: 100%; border-radius: 3px; background: color-mix(in srgb, var(--tl-text) 38%, transparent); }
.tl-ev-accent .tl-bar > span { background: var(--tl-accent); }


/* queue summary line */
.tl-qsum { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; padding: 6px 2px 2px; }
.tl-q { display: block; font-size: .95rem; color: var(--tl-text); }
.tl-q b { font-weight: 600; }
.tl-qsum-r { text-align: right; }

/* investigation panel */
.tl-panel { border: .5px solid var(--tl-hair-strong); border-radius: var(--tl-r-panel); background: color-mix(in srgb, var(--tl-panel) 70%, var(--tl-bg)); padding: 14px 16px 6px; }
.tl-panel-title { font-size: 1.05rem; font-weight: 600; letter-spacing: -0.01em; color: var(--tl-text); }
.tl-panel-empty p { color: var(--tl-muted); font-size: .9rem; margin: .4rem 0 .8rem; line-height: 1.4; }
.tl-panel-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; padding-bottom: 10px; border-bottom: .5px solid var(--tl-hair); }
.tl-chip { font-size: .75rem; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: var(--tl-fill); color: var(--tl-muted); white-space: nowrap; }
.tl-chip-on { background: var(--tl-sel); color: var(--tl-accent-text); }
.tl-sec { padding: 10px 0; border-bottom: .5px solid var(--tl-hair); }
.tl-sec:last-child { border-bottom: 0; }
.tl-sec-h { display: flex; align-items: center; gap: 6px; font-size: .74rem; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; color: var(--tl-muted); margin-bottom: 6px; }
.tl-sec-h i, .tl-legend i { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex: none; }
.d-model { background: var(--tl-accent); }
.d-obs { background: #8d8d8d; }
.d-hist { background: #f1c21b; }
.tl-legend { list-style: none; padding: 0; margin: 0 0 10px; }
.tl-legend li { display: flex; align-items: center; gap: 8px; font-size: .8rem; color: var(--tl-muted); padding: 2px 0; }
.tl-grade { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; color: var(--tl-text); }
.tl-grade-code { font-size: 1.5rem; font-weight: 600; letter-spacing: -0.02em; }
.tl-ranks { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 6px; }
.tl-rank { display: block; font-size: 1.5rem; font-weight: 600; letter-spacing: -0.02em; color: var(--tl-text); }
.tl-kv { display: grid; grid-template-columns: 1fr auto; gap: 3px 12px; margin: 0; }
.tl-kv dt { color: var(--tl-muted); font-size: .85rem; font-weight: 400; }
.tl-kv dd { margin: 0; text-align: right; color: var(--tl-text); font-size: .85rem; font-variant-numeric: tabular-nums; }
.tl-note { margin: 6px 0 0; font-size: .78rem; color: var(--tl-muted); line-height: 1.35; }
.tl-tags-h { font-size: .78rem; font-weight: 600; color: var(--tl-muted); margin: 8px 0 4px; }
.tl-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.tl-tag { font-size: .76rem; padding: 1px 7px; border-radius: 6px; background: var(--tl-fill); color: var(--tl-text); font-variant-numeric: tabular-nums; }

/* toggle sits on the toolbar baseline */
[data-testid="stToggle"] { padding-bottom: 4px; }

@media (max-width: 900px) { .tl-evidence { grid-template-columns: repeat(2, minmax(0, 1fr)); } .tl-ev:nth-child(3) { border-left: 0; } .tl-ev:nth-child(n+3) { border-top: .5px solid var(--tl-hair); } }
@media (max-width: 640px) { .tl-evidence { grid-template-columns: 1fr; } .tl-ev { border-left: 0; border-top: .5px solid var(--tl-hair); } .tl-ev:first-child { border-top: 0; } .tl-v { font-size: 1.75rem; } }

/* narrower windows: let the toolbar controls keep their labels */
@media (max-width: 1180px) { [data-testid="stToggle"] p { font-size: .8rem; } }

/* laptop and tablet: stack the investigation panel under the queue so every column stays readable */
@media (max-width: 1366px) {
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .tl-panel) { flex-wrap: wrap; }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .tl-panel) > [data-testid="stColumn"] { flex: 1 1 100% !important; width: 100% !important; min-width: 100% !important; }
}

/* segmented controls never spill out of their column */
[data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] { max-width: 100%; }
/* laptop and tablet toolbar: organisation + capacity on one line, ranking + expert reveal on the next */
@media (min-width: 641px) and (max-width: 1200px) {
  [data-testid="stMain"] [class*="st-key-tl-toolbar"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; row-gap: 10px; }
  [data-testid="stMain"] [class*="st-key-tl-toolbar"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [data-testid="stMain"] [class*="st-key-tl-toolbar"] [data-testid="stHorizontalBlock"] > div { flex: 1 1 46% !important; width: 46% !important; min-width: 46% !important; }
}

/* Keep the first review choices visible without a full screen of controls. */
@media (max-width: 640px) {
  .st-key-tl-toolbar [data-testid="stHorizontalBlock"],
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 8.8rem;
    gap: .65rem;
  }
  .st-key-tl-toolbar [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) > [data-testid="stColumn"] {
    width: 100% !important;
    min-width: 0 !important;
  }
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) > div:first-child { grid-column: 1 / -1; }
  .st-key-queue-heading h1 { font-size: 1.55rem !important; }
}
@media (max-width: 377px) {
  .st-key-tl-toolbar [data-testid="stHorizontalBlock"],
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) { grid-template-columns: 1fr; }
}

/* small laptop and tablet: a narrower sidebar gives the queue table room for every column */
@media (min-width: 641px) and (max-width: 1200px) {
  [data-testid="stSidebar"][data-collapsed="false"] { width: 202px !important; min-width: 202px !important; }
  /* A collapsed sidebar is translated off-canvas but still a flex item. Keep its layout width at zero so the queue can use that space. */
  [data-testid="stSidebar"][data-collapsed="true"] { width: 0 !important; min-width: 0 !important; }
  [data-testid="stSidebarContent"] { padding-left: 0.6rem; padding-right: 0.6rem; }
  [data-testid="stMainBlockContainer"], .block-container { padding-left: 1.1rem !important; padding-right: 1.1rem !important; }
}

/* classifier comparison: forest is primary, SVM stays the comparison */
.tl-compare { border: .5px solid var(--tl-hair); border-radius: var(--tl-r-panel); background: var(--tl-bg); padding: 14px 16px 12px; margin: 8px 0 16px; }
.tl-compare-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 10px; }
.tl-compare-title { font-size: 1.0625rem; font-weight: 600; color: var(--tl-text); }
.tl-agree { font-size: .82rem; font-weight: 600; color: var(--tl-accent-text); background: var(--tl-sel); border-radius: 999px; padding: 2px 9px; }
.tl-disagree { font-size: .82rem; font-weight: 600; color: light-dark(#8a4b08, #f1c21b); background: light-dark(#fff4e5, #3a2e12); border-radius: 999px; padding: 2px 9px; }
.tl-compare-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.tl-model { border-radius: 10px; background: var(--tl-panel); padding: 12px 12px 10px; }
.tl-model-primary { box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--tl-accent) 45%, transparent); }
.tl-model-k { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.tl-model-name { font-weight: 600; color: var(--tl-text); }
.tl-badge { font-size: .72rem; font-weight: 600; letter-spacing: .02em; color: var(--tl-accent-text); }
.tl-badge-muted { font-size: .72rem; font-weight: 600; color: var(--tl-muted); }
.tl-prob { display: grid; grid-template-columns: 28px 1fr 42px; gap: 8px; align-items: center; margin: 4px 0; font-size: .82rem; color: var(--tl-text); font-variant-numeric: tabular-nums; }
.tl-prob .tl-bar { display: block; height: 6px; border-radius: 99px; background: var(--tl-fill); overflow: hidden; }
.tl-prob .tl-bar span { display: block; height: 100%; background: var(--tl-accent); }
.tl-margin { font-size: 1.35rem; font-weight: 600; letter-spacing: -0.02em; color: var(--tl-text); font-variant-numeric: tabular-nums; margin: 8px 0 2px; }
@media (max-width: 720px) { .tl-compare-grid { grid-template-columns: 1fr; } .tl-compare-head { flex-direction: column; align-items: flex-start; } }
.st-key-compact_queue { display: none; }
@media (max-width: 700px) {
  .st-key-wide_queue { display: none !important; }
  .st-key-compact_queue { display: block; }
  .st-key-compact_queue button { justify-content: flex-start !important; min-height: 44px; font-variant-numeric: tabular-nums; }
  .tl-qsum, .tl-grade { flex-wrap: wrap; gap: 6px; }
}
[data-testid="stMain"] { scroll-padding-top: 5.25rem; }
[data-testid="stMainBlockContainer"] { padding-top: max(80px, 5.25rem) !important; margin-inline: auto; }
.tl-page-head { margin: 0; }
.tl-page-head h1 { font-size: 2rem !important; line-height: 1.25 !important; letter-spacing: -.035em; }
.st-key-workspace-nav button { justify-content: flex-start !important; padding: .65rem .9rem; gap: .65rem; }
.st-key-workspace-nav button[kind="primary"] { background: var(--tl-sel); color: var(--tl-accent-text); border-color: transparent; }
.tl-brand strong { font-size: 1.25rem; }
.tl-brand .tl-mark svg { width: 40px; height: 40px; }
.tl-summary, .tl-preview-head, .tl-counts { display:flex; align-items:center; gap: 1rem; flex-wrap:wrap; }
.tl-summary { color:var(--tl-muted); font-size:.94rem; border-top:1px solid var(--tl-hair); padding-top:14px; }
.tl-summary strong { color:var(--tl-text); font-size:1.05rem; }
.tl-summary span:last-child { margin-left:auto; }
.tl-preview { background:linear-gradient(155deg,var(--tl-sel),transparent 46%),var(--tl-panel); padding:16px 18px; border-radius:14px; border:1px solid var(--tl-hair); }
.tl-preview-head { justify-content:space-between; font-size:1.28rem; font-weight:600; }
.tl-preview-head b { color:var(--tl-accent-text); }
.tl-prediction { margin:14px 0 4px; font-size:1.6rem; font-weight:600; letter-spacing:-.02em; }
.tl-preview .tl-kv { margin:13px 0; font-size:1rem; row-gap:6px; }
.tl-counts { justify-content:space-between; border-top:1px solid var(--tl-hair-strong); padding-top:12px; font-size:.85rem; color:var(--tl-muted); }
.tl-counts b { display:block; font-size:1.24rem; color:var(--tl-text); }
@media (max-width: 1060px) {
  [data-testid="stHorizontalBlock"]:has(> div .st-key-ranked-queue) { flex-wrap:wrap; }
  [data-testid="stHorizontalBlock"]:has(> div .st-key-ranked-queue) > div { min-width:100% !important; }
}
@media (max-width: 700px) {
  .tl-summary { gap:4px 12px; }
  .tl-summary span:last-child { display:none; }
  [data-testid="stMain"] [data-testid="stRadioGroup"][aria-orientation="horizontal"] { flex-wrap:wrap; }
}
.st-key-workspace-nav button > div, .st-key-compact_queue button > div { justify-content: flex-start !important; width:100%; }
.st-key-workspace-nav button p, .st-key-compact_queue button p { text-align:left; }
.st-key-compact_queue button { margin-bottom: 5px; }
.tl-preview { margin-bottom: 10px; }
.tl-summary { margin-bottom: 9px; }
@media (min-width: 641px) and (max-width: 1150px) {
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) { flex-wrap: wrap !important; }
  [data-testid="stHorizontalBlock"]:has(> div [class*="st-key-focus-"]) > div:first-child { flex: 1 0 100% !important; }
  .st-key-workspace-nav button { padding-inline: 8px; }
}
.tl-snapshot { border-top: 1px solid var(--tl-hair-strong); margin: 1.15rem 0 0; padding: 1.2rem .45rem 0; }
.tl-snapshot h3 { font-size: 1.1rem !important; padding: 0 !important; line-height: 1.4; }
.tl-snapshot small { display:block; font-size: .88rem; color: var(--tl-muted); margin-bottom: 1rem; }
.tl-snapshot dl { display:grid; grid-template-columns: minmax(0,1fr) auto; gap:.55rem .6rem; font-size:.92rem; margin: 1rem 0; }
.tl-snapshot dt { font-weight: 400; color: var(--tl-muted); }
.tl-snapshot dd { text-align: right; margin:0; font-weight:600; }
.tl-snapshot progress { display:block; width:100%; height:6px; accent-color:var(--tl-accent); }
.tl-human { color:var(--tl-accent-text); font-weight:600; font-size:.88rem; margin:.4rem .45rem; }
.st-key-pause-fog { padding-inline:.45rem; }
@media (min-width: 701px) and (max-height: 820px) {
  [data-testid="stMainBlockContainer"] { padding-top: 4.25rem !important; }
  .st-key-workspace-nav button { padding-block:.4rem; }
  .tl-snapshot { margin-top:.5rem; padding-top:.75rem; }
  .tl-snapshot dl { margin:.7rem 0; gap:.34rem .5rem; }
}
.st-key-reader { max-width: 76ch; }
.st-key-reader [role="tablist"] { flex-wrap: wrap; height:auto; gap:.35rem 1.3rem; }
.st-key-reader [role="tabpanel"] { padding-top: 1rem; line-height:1.6; }
.st-key-reader h2 { font-size:1.35rem !important; }
</style>
"""

_UI = Path(__file__).parent
_MIST = st.components.v2.component(
    "triagelens.mist", js=(_UI / "mist.js").read_text(encoding="utf-8"),
)
_MARK = (Path(__file__).parents[1] / "static/triagelens.svg").read_text(encoding="utf-8").strip()


def apply_theme() -> None:
    """Inject the TriageLens workspace styles. Safe to call on every rerun."""
    workspace = (_UI / "workspace.css").read_text(encoding="utf-8")
    st.markdown(_CSS + "<style>" + workspace + "</style>", unsafe_allow_html=True)
    _MIST(key="mist-anchor", height=1)


def sidebar_brand() -> None:
    """Brand lockup and the standing closure-safety note for the sidebar."""
    st.sidebar.markdown(
        f'<div class="tl-brand"><div class="tl-mark" aria-hidden="true">{_MARK}</div>'
        '<div><strong>TriageLens</strong><span>Incident review</span></div></div>',
        unsafe_allow_html=True,
    )


def sidebar_snapshot(snapshot):
    """Show the active queue independently of the display filters."""
    if snapshot:
        st.sidebar.markdown(f"""
<section class="tl-snapshot" aria-label="Queue snapshot">
  <h3>Queue snapshot</h3>
  <small>Organisation {snapshot['org']} &middot; {snapshot['method']}</small>
  <dl>
    <dt>Eligible incidents</dt><dd>{snapshot['total']:,}</dd>
    <dt>Review capacity</dt><dd>{snapshot['capacity']}</dd>
    <dt>Model disagreements</dt><dd>{snapshot['disagreements']:,}</dd>
  </dl>
  <small>Predicted TP in review &nbsp; <b>{snapshot['predicted_tp']} of {snapshot['reviewed']}</b></small>
  <progress aria-label="Predicted true positives in review" value="{snapshot['predicted_tp']}" max="{snapshot['reviewed']}"></progress>
</section>
""", unsafe_allow_html=True)
    st.sidebar.markdown('<div class="tl-human">Human review enabled</div>', unsafe_allow_html=True)
    st.sidebar.toggle("Pause background motion", key="pause-fog", wrap=True)
