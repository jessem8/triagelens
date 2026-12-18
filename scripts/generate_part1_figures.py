"""Recreate the Part 1 SVG diagrams using the recorded artwork and palette.

Run from the repository root: python scripts/generate_part1_figures.py
"""

from pathlib import Path
import base64
import re

ROOT = Path(__file__).resolve().parents[1]
FONTS = Path(__file__).with_name("fonts")

# Source Sans 3, the notebook figure typeface, embedded as a subset (Latin glyphs used by
# these drawings) so the standalone SVG files render in it offline. Subsets are built once
# with fontTools and stored next to this script.
SANS = "'Source Sans 3', 'Segoe UI', Arial, sans-serif"


def font_style():
    faces = []
    for weight, name in ((400, "SourceSans3-Regular.subset.woff2"), (600, "SourceSans3-Semibold.subset.woff2")):
        data = base64.b64encode((FONTS / name).read_bytes()).decode("ascii")
        faces.append(
            f"@font-face{{font-family:'Source Sans 3';font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return "<style>" + "".join(faces) + "</style>"


def kicker_width(text):
    """Advance width of the kicker in Source Sans 3 Semibold at 19 px, plus tracking."""
    from fontTools.ttLib import TTFont
    font = TTFont(FONTS / "SourceSans3-Semibold.ttf")
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    units = font["head"].unitsPerEm
    width = sum(hmtx[cmap[ord(c)]][0] for c in text) * 19 / units
    return width + 1.5 * max(len(text) - 1, 0)


def restyle(svg):
    """Swap the type to Source Sans 3 and apply the notebook figure header treatment."""
    svg = svg.replace("'Source Sans 3', 'Segoe UI', Arial, sans-serif", SANS)
    svg = svg.replace("'Source Sans 3', 'Segoe UI', Arial, sans-serif", SANS)
    # Header kicker: teal, semibold, like "TRIAGELENS" on the notebook figures.
    svg = svg.replace(
        '<text x="96" y="118" font-family="' + SANS + '" font-size="17" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="3">',
        '<text x="96" y="118" font-family="' + SANS + '" font-size="19" font-weight="600" fill="#007d79" text-anchor="start" letter-spacing="1.5">',
    )
    # Label tracking: monospace-era wide tracking tightened for the sans.
    svg = svg.replace('letter-spacing="3"', 'letter-spacing="1.5"').replace('letter-spacing="2"', 'letter-spacing="1"')
    # Corners: 12 px cards become 6 px, closer to the square bars of the notebook figures.
    svg = svg.replace('rx="12"', 'rx="6"')
    # Notebook-style header rule: a light teal line on the kicker row, running to the right margin.
    kicker = re.search(r'<text x="96" y="118"[^>]*>([^<]*)</text>', svg)
    if kicker:
        x0 = 96 + kicker_width(kicker.group(1)) + 28
        rule = f'<line class="hdr-rule" x1="{x0:.0f}" y1="112" x2="1824" y2="112" stroke="#9edbd6" stroke-width="2"/>'
        svg = svg[:kicker.end()] + chr(10) + rule + svg[kicker.end():]
    svg = svg.replace("<title>", font_style() + "<title>", 1)
    return svg
OUTPUT = ROOT / "docs" / "assets" / "visuals"
BRIEF_FIGURES = ROOT / "docs" / "figures"
BRIEF_NAMES = {
    "01-flow": "01_flow.svg",
    "02-error-cost": "01_error_cost.svg",
    "03-problem-types": "01_problem_types.svg",
    "04-known-vs-unseen": "01_known_vs_unseen.svg",
}

# Each drawing is a light-theme SVG; shape positions and labels preserve the
# recorded Part 1 diagram. The fourth chart uses the recorded 0.6769 and
# 0.4324 detector baselines, displayed rounded to two decimals.
FIGURES = {
    '01-flow': r'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-label="TriageLens pipeline flow">
<title>TriageLens pipeline flow</title>
<defs><marker id="a-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#525252" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-safe" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#198038" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-analyst" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect width="1920" height="1080" fill="#ffffff"/>
<text x="96" y="118" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="3">TRIAGELENS - PART 1</text>
<text x="96" y="178" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="50" font-weight="600" fill="#161616" text-anchor="start">From raw evidence to a proposal</text>
<text x="96" y="224" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="23" font-weight="400" fill="#525252" text-anchor="start">Each incident is graded, ranked and gated. The analyst keeps the final call.</text>
<path d="M96 315 V303 H753 V315" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/><text x="96" y="291" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">DATA</text>
<path d="M810 315 V303 H1824 V315" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/><text x="810" y="291" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">TRIAGELENS - PROPOSES</text>
<rect x="96" y="345" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="122" y="387" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="1">01</text>
<text x="122" y="429" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">GUIDE download</text>
<text x="122" y="465" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">Evidence rows</text>
<rect x="453" y="345" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="479" y="387" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="1">02</text>
<text x="479" y="429" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Aggregate</text>
<text x="479" y="465" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">One row per incident</text>
<rect x="810" y="345" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#007d79" stroke-width="1.5"/>
<text x="836" y="387" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="1">03</text>
<text x="836" y="429" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Grade model</text>
<text x="836" y="465" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">TP / BP / FP + confidence</text>
<rect x="1167" y="345" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#007d79" stroke-width="1.5"/>
<text x="1193" y="387" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="1">04</text>
<text x="1193" y="429" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Queue ranker</text>
<text x="1193" y="465" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">Worth-reading incidents first</text>
<rect x="1524" y="345" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#007d79" stroke-width="1.5"/>
<text x="1550" y="387" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="1">05</text>
<text x="1550" y="429" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Auto-close gate</text>
<text x="1550" y="465" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">TP rate &lt;= 1% of auto-closed</text>
<path d="M402 420.0 H447" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-muted)"/>
<path d="M759 420.0 H804" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-muted)"/>
<path d="M1116 420.0 H1161" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-muted)"/>
<path d="M1473 420.0 H1518" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-muted)"/>
<text x="98" y="525" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#525252" text-anchor="start">538 MB zip -> ~3.51 GB unzipped</text>
<text x="1169" y="525" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#525252" text-anchor="start">evaluated against expert rankings</text>
<path d="M1674.0 501 V684" fill="none" stroke="#198038" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-safe)"/>
<path d="M1674.0 590 H1060.0 V684" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-analyst)"/>
<circle cx="1674.0" cy="590" r="4" fill="#525252"/>
<text x="1688.0" y="656" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#0e6027" text-anchor="start">TP rate &lt;= 1%</text>
<text x="1074.0" y="656" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#684e00" text-anchor="start">everything else</text>
<rect x="1524" y="690" width="300" height="150" rx="12" fill="#f4f4f4" stroke="#198038" stroke-width="1.5"/>
<text x="1550" y="732" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#0e6027" text-anchor="start" letter-spacing="1">PROPOSAL</text>
<text x="1550" y="774" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Auto-close proposed</text>
<text x="1550" y="810" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">Goes to the analyst to decide</text>
<rect x="850" y="690" width="420" height="150" rx="12" fill="#f4f4f4" stroke="#684e00" stroke-width="1.5"/>
<text x="876" y="732" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#684e00" text-anchor="start" letter-spacing="1">TO THE ANALYST</text>
<text x="876" y="774" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Analyst's ranked queue</text>
<text x="876" y="810" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#525252" text-anchor="start">Incidents worth reading come first</text>
<path d="M844 765.0 H662" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-analyst)"/>
<rect x="96" y="690" width="560" height="150" rx="12" fill="#fcf4d6" stroke="#684e00" stroke-width="2"/>
<circle cx="156" cy="749.0" r="11" fill="none" stroke="#684e00" stroke-width="1.5"/>
<path d="M134 791.0 C134 769.0 178 769.0 178 791.0" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
<text x="206" y="732" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#684e00" text-anchor="start" letter-spacing="1">HUMAN IN THE LOOP</text>
<text x="206" y="776" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="32" font-weight="600" fill="#161616" text-anchor="start">Analyst decides</text>
<text x="206" y="812" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="20" font-weight="400" fill="#525252" text-anchor="start">The tool only proposes.</text>
<path d="M1674.0 846 V910 H376.0 V848" fill="none" stroke="#198038" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="6 7" marker-end="url(#a-safe)"/>
<text x="1025.0" y="900" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#0e6027" text-anchor="middle">proposal only - the analyst decides</text>
<line x1="96" y1="1000" x2="1824" y2="1000" stroke="#e0e0e0" stroke-width="1.5"/><text x="96" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="start">Source: Microsoft GUIDE dataset - 1,010,328 analyst-graded incidents - tested on unseen organisations</text><text x="1824" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="end" letter-spacing="2">BUSINESS UNDERSTANDING</text>
</svg>''',
    '02-error-cost': r'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-label="TriageLens error-cost table">
<title>TriageLens error-cost table</title>
<defs><marker id="a-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#525252" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-safe" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#198038" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-analyst" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect width="1920" height="1080" fill="#ffffff"/>
<text x="96" y="118" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="3">TRIAGELENS - PART 1</text>
<text x="96" y="178" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="50" font-weight="600" fill="#161616" text-anchor="start">What a wrong call costs</text>
<text x="96" y="224" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="23" font-weight="400" fill="#525252" text-anchor="start">The table uses qualitative severity only. We have no measured cost per incident, so we do not invent one.</text>
<text x="96" y="326" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">ACTUAL GRADE down / ACTION -></text>
<text x="450.0" y="326" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="600" fill="#161616" text-anchor="start">Auto-closed (not read)</text>
<text x="916.0" y="326" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="600" fill="#161616" text-anchor="start">Sent to analyst, low in queue</text>
<text x="1382.0" y="326" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="600" fill="#161616" text-anchor="start">Sent to analyst, top of queue</text>
<line x1="96" y1="352" x2="1824" y2="352" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="96" y="448.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">True positive</text>
<text x="96" y="480.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#525252" text-anchor="start">(real attack)</text>
<rect x="434.0" y="366" width="450.0" height="172" rx="12" fill="#fff1f1" stroke="#da1e28" stroke-width="1.5"/>
<text x="460.0" y="412" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#a2191f" text-anchor="start" letter-spacing="2">CRITICAL</text>
<text x="460.0" y="454" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">The attack goes unseen and keeps</text>
<text x="460.0" y="485" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">running. This is the error the 1%</text>
<text x="460.0" y="516" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">limit controls.</text>
<rect x="900.0" y="366" width="450.0" height="172" rx="12" fill="none" stroke="#da1e28" stroke-width="1.5" stroke-dasharray="7 6"/>
<text x="926.0" y="412" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#a2191f" text-anchor="start" letter-spacing="2">HIGH</text>
<text x="926.0" y="454" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">The attack is seen late, after other</text>
<text x="926.0" y="485" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">work.</text>
<rect x="1366.0" y="366" width="450.0" height="172" rx="12" fill="#defbe6" stroke="#198038" stroke-width="1.5"/>
<text x="1392.0" y="412" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#0e6027" text-anchor="start" letter-spacing="2">CORRECT</text>
<text x="96" y="632.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">Benign positive</text>
<text x="96" y="664.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#525252" text-anchor="start">(real but harmless activity)</text>
<rect x="434.0" y="550" width="450.0" height="172" rx="12" fill="#defbe6" stroke="#198038" stroke-width="1.5"/>
<text x="460.0" y="596" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#0e6027" text-anchor="start" letter-spacing="2">CORRECT</text>
<rect x="900.0" y="550" width="450.0" height="172" rx="12" fill="#f4f4f4" stroke="#8d8d8d" stroke-width="1.5"/>
<text x="926.0" y="596" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#525252" text-anchor="start" letter-spacing="2">LOW</text>
<text x="926.0" y="638" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">Some analyst time spent.</text>
<rect x="1366.0" y="550" width="450.0" height="172" rx="12" fill="#fff2e8" stroke="#ff832b" stroke-width="1.5"/>
<text x="1392.0" y="596" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#8a3800" text-anchor="start" letter-spacing="2">MEDIUM</text>
<text x="1392.0" y="638" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">Analyst time spent before real attacks</text>
<text x="1392.0" y="669" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">lower in the queue.</text>
<text x="96" y="816.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="27" font-weight="600" fill="#161616" text-anchor="start">False positive</text>
<text x="96" y="848.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#525252" text-anchor="start">(detector misfired)</text>
<rect x="434.0" y="734" width="450.0" height="172" rx="12" fill="#defbe6" stroke="#198038" stroke-width="1.5"/>
<text x="460.0" y="780" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#0e6027" text-anchor="start" letter-spacing="2">CORRECT</text>
<rect x="900.0" y="734" width="450.0" height="172" rx="12" fill="#f4f4f4" stroke="#8d8d8d" stroke-width="1.5"/>
<text x="926.0" y="780" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#525252" text-anchor="start" letter-spacing="2">LOW</text>
<text x="926.0" y="822" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">Some analyst time spent.</text>
<rect x="1366.0" y="734" width="450.0" height="172" rx="12" fill="#fff2e8" stroke="#ff832b" stroke-width="1.5"/>
<text x="1392.0" y="780" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="600" fill="#8a3800" text-anchor="start" letter-spacing="2">MEDIUM</text>
<text x="1392.0" y="822" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">Analyst time spent and trust in the</text>
<text x="1392.0" y="853" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="22" font-weight="400" fill="#161616" text-anchor="start">tool drops.</text>
<rect x="96" y="931" width="26" height="22" rx="5" fill="#fff1f1" stroke="#da1e28" stroke-width="1.5"/>
<text x="134" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#161616" text-anchor="start">Critical</text>
<rect x="262" y="931" width="26" height="22" rx="5" fill="none" stroke="#da1e28" stroke-width="1.5" stroke-dasharray="7 6"/>
<text x="300" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#161616" text-anchor="start">High</text>
<rect x="388" y="931" width="26" height="22" rx="5" fill="#fff2e8" stroke="#ff832b" stroke-width="1.5"/>
<text x="426" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#161616" text-anchor="start">Medium</text>
<rect x="534" y="931" width="26" height="22" rx="5" fill="#f4f4f4" stroke="#8d8d8d" stroke-width="1.5"/>
<text x="572" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#161616" text-anchor="start">Low</text>
<rect x="650" y="931" width="26" height="22" rx="5" fill="#defbe6" stroke="#198038" stroke-width="1.5"/>
<text x="688" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="400" fill="#161616" text-anchor="start">Correct</text>
<text x="1824" y="948" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="end">Severity is qualitative - the tool only proposes</text>
<line x1="96" y1="1000" x2="1824" y2="1000" stroke="#e0e0e0" stroke-width="1.5"/><text x="96" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="start">Source: docs/01_business_understanding.md, error-cost table - grades TP / BP / FP as assigned by analysts</text><text x="1824" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="end" letter-spacing="2">BUSINESS UNDERSTANDING</text>
</svg>''',
    '03-problem-types': r'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-label="TriageLens problem types">
<title>TriageLens problem types</title>
<defs><marker id="a-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#525252" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-safe" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#198038" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-analyst" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect width="1920" height="1080" fill="#ffffff"/>
<text x="96" y="118" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="3">TRIAGELENS - PART 1</text>
<text x="96" y="178" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="50" font-weight="600" fill="#161616" text-anchor="start">Three problems, one queue</text>
<text x="96" y="224" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="23" font-weight="400" fill="#525252" text-anchor="start">Task families from the problem-types table in docs/01_business_understanding.md.</text>
<rect x="96.0" y="228" width="549.3333333333334" height="772" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<rect x="128.0" y="260" width="485.33333333333337" height="150" rx="10" fill="#ffffff" stroke="#e0e0e0" stroke-width="1.5"/>
<path d="M370.6666666666667 335.0 L370.6666666666667 270" fill="none" stroke="#e0e0e0" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="4 5"/>
<path d="M370.6666666666667 335.0 L220.66666666666669 400" fill="none" stroke="#e0e0e0" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="4 5"/>
<path d="M370.6666666666667 335.0 L520.6666666666667 400" fill="none" stroke="#e0e0e0" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="4 5"/>
<circle cx="240.8" cy="314.4" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<circle cx="250.8" cy="316.3" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<circle cx="270.2" cy="299.1" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<circle cx="223.7" cy="323.8" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<circle cx="242.4" cy="304.5" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<circle cx="298.3" cy="312.0" r="5" fill="#007d79" stroke="#007d79" stroke-width="1.5"/>
<text x="312.6666666666667" y="319.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="600" fill="#005d5d" text-anchor="start">TP</text>
<circle cx="506.2" cy="312.2" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="491.2" cy="301.8" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="490.9" cy="324.8" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="482.4" cy="320.7" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="493.7" cy="299.0" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="500.3" cy="315.9" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<text x="532.6666666666667" y="319.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="600" fill="#525252" text-anchor="start">BP</text>
<circle cx="355.6" cy="362.0" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="398.4" cy="376.1" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="387.3" cy="389.1" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="386.9" cy="390.5" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="362.7" cy="386.6" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="366.5" cy="390.9" r="5" fill="none" stroke="#525252" stroke-width="1.5"/>
<text x="430.6666666666667" y="383.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="600" fill="#525252" text-anchor="start">FP</text>
<text x="128.0" y="450" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">01 - GRADE</text>
<text x="128.0" y="490" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="31" font-weight="600" fill="#161616" text-anchor="start">Grade</text>
<text x="128.0" y="522" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="start">Multi-class classification - Binary</text>
<text x="128.0" y="546" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="start">classification with a cost-based threshold -</text>
<text x="128.0" y="570" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="start">Fine-tuned language model</text>
<line x1="128.0" y1="594" x2="613.3333333333334" y2="594" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="128.0" y="626" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">COURSE ALGORITHMS</text>
<rect x="128.0" y="640" width="51" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="140.0" y="661" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">KNN</text>
<rect x="189.0" y="640" width="114" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="201.0" y="661" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">linear SVM</text>
<rect x="313.0" y="640" width="240" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="325.0" y="661" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">RBF SVM (on a subsample)</text>
<rect x="128.0" y="680" width="195" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="140.0" y="701" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">logistic regression</text>
<rect x="128.0" y="720" width="294" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="140.0" y="741" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">class weights vs undersampling</text>
<rect x="128.0" y="760" width="474" height="72" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="140.0" y="781" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">Not a course algorithm: LoRA fine-tune of Qwen3-8B</text>
<text x="140.0" y="801" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">on Tinker vs zero-shot and the best scikit-learn</text>
<text x="140.0" y="821" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">model</text>
<text x="128.0" y="862" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">WHAT IS PREDICTED</text>
<text x="128.0" y="888" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Incident grade:</tspan> TP, BP or FP</text>
<text x="128.0" y="914" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Real attack or not:</tspan> TP vs not TP, with a probability</text>
<text x="128.0" y="935" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" font-weight="400" fill="#525252" text-anchor="start">for auto-close</text>
<text x="128.0" y="961" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Grade from text (extra):</tspan> The grade, from incident text</text>
<rect x="685.3333333333334" y="228" width="549.3333333333334" height="772" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<rect x="717.3333333333334" y="260" width="485.33333333333337" height="150" rx="10" fill="#ffffff" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="773.3333333333334" y="285" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="14" font-weight="500" fill="#005d5d" text-anchor="end">1</text>
<rect x="787.3333333333334" y="270" width="290.10666666666674" height="18" rx="4" fill="#007d79" stroke="#007d79" stroke-width="1.5" fill-opacity="0.35"/>
<text x="773.3333333333334" y="312" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="14" font-weight="500" fill="#005d5d" text-anchor="end">2</text>
<rect x="787.3333333333334" y="297" width="233.3466666666667" height="18" rx="4" fill="#007d79" stroke="#007d79" stroke-width="1.5" fill-opacity="0.35"/>
<text x="773.3333333333334" y="339" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="14" font-weight="500" fill="#525252" text-anchor="end">3</text>
<rect x="787.3333333333334" y="324" width="182.89333333333335" height="18" rx="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<text x="773.3333333333334" y="366" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="14" font-weight="500" fill="#525252" text-anchor="end">4</text>
<rect x="787.3333333333334" y="351" width="138.7466666666667" height="18" rx="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<text x="773.3333333333334" y="393" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="14" font-weight="500" fill="#525252" text-anchor="end">5</text>
<rect x="787.3333333333334" y="378" width="100.90666666666668" height="18" rx="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<path d="M1152.6666666666667 384 V286" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#a-accent)"/>
<text x="717.3333333333334" y="450" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">02 - RANK</text>
<text x="717.3333333333334" y="490" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="31" font-weight="600" fill="#161616" text-anchor="start">Rank</text>
<text x="717.3333333333334" y="522" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="start">Recommender system</text>
<line x1="717.3333333333334" y1="546" x2="1202.6666666666667" y2="546" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="717.3333333333334" y="578" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">COURSE ALGORITHMS</text>
<rect x="717.3333333333334" y="592" width="141" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="729.3333333333334" y="613" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">Content-based</text>
<rect x="717.3333333333334" y="632" width="456" height="72" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="729.3333333333334" y="653" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">collaborative filtering (user-based, item-based,</text>
<text x="729.3333333333334" y="673" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">TruncatedSVD) on the organisation x detector</text>
<text x="729.3333333333334" y="693" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">false-alarm matrix</text>
<rect x="717.3333333333334" y="712" width="78" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="729.3333333333334" y="733" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">hybrid</text>
<text x="717.3333333333334" y="774" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">WHAT IS PREDICTED</text>
<text x="717.3333333333334" y="800" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Queue order:</tspan> Which incidents to read first</text>
<rect x="1274.6666666666667" y="228" width="549.3333333333334" height="772" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<rect x="1306.6666666666667" y="260" width="485.33333333333337" height="150" rx="10" fill="#ffffff" stroke="#e0e0e0" stroke-width="1.5"/>
<ellipse cx="1396.6666666666667" cy="302" rx="46" ry="26" fill="none" stroke="#007d79" stroke-width="1.5" stroke-dasharray="4 5"/>
<circle cx="1387.5" cy="294.3" r="4.5" fill="#007d79"/>
<circle cx="1404.5" cy="292.6" r="4.5" fill="#007d79"/>
<circle cx="1398.5" cy="299.0" r="4.5" fill="#007d79"/>
<circle cx="1373.7" cy="302.2" r="4.5" fill="#007d79"/>
<circle cx="1372.6" cy="300.5" r="4.5" fill="#007d79"/>
<ellipse cx="1506.6666666666667" cy="362" rx="46" ry="26" fill="none" stroke="#525252" stroke-width="1.5" stroke-dasharray="4 5"/>
<circle cx="1484.3" cy="353.0" r="4.5" fill="#525252"/>
<circle cx="1502.7" cy="369.2" r="4.5" fill="#525252"/>
<circle cx="1487.1" cy="355.9" r="4.5" fill="#525252"/>
<circle cx="1513.3" cy="371.8" r="4.5" fill="#525252"/>
<circle cx="1510.7" cy="359.7" r="4.5" fill="#525252"/>
<ellipse cx="1406.6666666666667" cy="370" rx="46" ry="26" fill="none" stroke="#525252" stroke-width="1.5" stroke-dasharray="4 5"/>
<circle cx="1431.4" cy="360.0" r="4.5" fill="#525252"/>
<circle cx="1425.3" cy="365.4" r="4.5" fill="#525252"/>
<circle cx="1388.2" cy="361.6" r="4.5" fill="#525252"/>
<circle cx="1396.7" cy="377.0" r="4.5" fill="#525252"/>
<circle cx="1390.1" cy="371.8" r="4.5" fill="#525252"/>
<line x1="1602.0" y1="280" x2="1602.0" y2="390" stroke="#e0e0e0" stroke-width="1.5"/>
<line x1="1602.0" y1="390" x2="1762.0" y2="390" stroke="#e0e0e0" stroke-width="1.5"/>
<circle cx="1622.0" cy="378" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1642.0" cy="360" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1664.0" cy="354" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1686.0" cy="334" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1706.0" cy="328" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1728.0" cy="310" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<circle cx="1746.0" cy="302" r="4" fill="none" stroke="#525252" stroke-width="1.5"/>
<path d="M1612.0 382 L1758.0 268" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
<text x="1306.6666666666667" y="450" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">03 - PATTERNS</text>
<text x="1306.6666666666667" y="490" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="31" font-weight="600" fill="#161616" text-anchor="start">Patterns</text>
<text x="1306.6666666666667" y="522" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="start">Regression - Clustering - Anomaly detection</text>
<line x1="1306.6666666666667" y1="546" x2="1792.0" y2="546" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1306.6666666666667" y="578" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">COURSE ALGORITHMS</text>
<rect x="1306.6666666666667" y="592" width="168" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1318.6666666666667" y="613" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">Ridge regression</text>
<rect x="1484.6666666666667" y="592" width="87" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1496.6666666666667" y="613" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">K-Means</text>
<rect x="1306.6666666666667" y="632" width="366" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1318.6666666666667" y="653" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">CAH (at most 20,000 sampled incidents)</text>
<rect x="1306.6666666666667" y="672" width="222" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1318.6666666666667" y="693" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">DBSCAN on PCA features</text>
<rect x="1538.6666666666667" y="672" width="249" height="32" rx="8" fill="#e0e0e0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1550.6666666666667" y="693" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="400" fill="#161616" text-anchor="start">DBSCAN noise vs TP labels</text>
<text x="1306.6666666666667" y="734" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="13" font-weight="500" fill="#005d5d" text-anchor="start" letter-spacing="2">WHAT IS PREDICTED</text>
<text x="1306.6666666666667" y="760" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">False-alarm rate:</tspan> FP share per organisation-detector</text>
<text x="1306.6666666666667" y="781" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" font-weight="400" fill="#525252" text-anchor="start">pair</text>
<text x="1306.6666666666667" y="807" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Incident groups:</tspan> Groups of similar incidents</text>
<text x="1306.6666666666667" y="833" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15.5" fill="#525252"><tspan font-weight="600" fill="#161616">Unusual incidents:</tspan> Are BP/FP outliers more often TP?</text>
<line x1="96" y1="1000" x2="1824" y2="1000" stroke="#e0e0e0" stroke-width="1.5"/><text x="96" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="start">Source: docs/01_business_understanding.md, problem-types table - data: Microsoft GUIDE dataset</text><text x="1824" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="end" letter-spacing="2">BUSINESS UNDERSTANDING</text>
</svg>''',
    '04-known-vs-unseen': r'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-label="Macro-F1, known vs unseen organisations">
<title>Macro-F1, known vs unseen organisations</title>
<defs><marker id="a-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#525252" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#007d79" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-safe" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#198038" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker><marker id="a-analyst" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#684e00" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect width="1920" height="1080" fill="#ffffff"/>
<text x="96" y="118" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="3">TRIAGELENS - PART 1</text>
<text x="96" y="178" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="50" font-weight="600" fill="#161616" text-anchor="start">Detector lookup across two splits</text>
<text x="96" y="224" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="23" font-weight="400" fill="#525252" text-anchor="start">Per-detector lookup baseline, macro-F1 on the official split vs organisations never seen in training.</text>
<line x1="240" y1="880" x2="1290" y2="880" stroke="#525252" stroke-width="1.5"/>
<text x="220" y="886" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">0.0</text>
<line x1="240" y1="764.0" x2="1290" y2="764.0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="220" y="770.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">0.2</text>
<line x1="240" y1="648.0" x2="1290" y2="648.0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="220" y="654.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">0.4</text>
<line x1="240" y1="532.0" x2="1290" y2="532.0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="220" y="538.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">0.6</text>
<line x1="240" y1="416.0" x2="1290" y2="416.0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="220" y="422.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">0.8</text>
<line x1="240" y1="300.0" x2="1290" y2="300.0" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="220" y="306.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="end">1.0</text>
<text x="150" y="590.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="20" font-weight="500" fill="#525252" text-anchor="middle" transform="rotate(-90 150 590.0)">Macro-F1</text>
<path d="M390 880 V497.4 Q390 487.4 400 487.4 H610 Q620 487.4 620 497.4 V880 Z" fill="#007d79" fill-opacity="0.9"/>
<text x="505.0" y="469.4" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="34" font-weight="600" fill="#161616" text-anchor="middle">0.68</text>
<text x="505.0" y="922" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="21" font-weight="600" fill="#161616" text-anchor="middle">Official split</text>
<text x="505.0" y="950" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="middle">(mostly known organisations)</text>
<path d="M820 880 V639.2 Q820 629.2 830 629.2 H1040 Q1050 629.2 1050 639.2 V880 Z" fill="#ff832b" fill-opacity="0.9"/>
<text x="935.0" y="611.2" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="34" font-weight="600" fill="#161616" text-anchor="middle">0.43</text>
<text x="935.0" y="922" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="21" font-weight="600" fill="#161616" text-anchor="middle">Unseen organisations</text>
<text x="935.0" y="950" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="17" font-weight="400" fill="#525252" text-anchor="middle">(never seen in training)</text>
<line x1="240" y1="532.0" x2="1290" y2="532.0" stroke="#161616" stroke-width="1.5" stroke-dasharray="8 7"/>
<rect x="1094" y="486.0" width="196" height="34" rx="6" fill="#ffffff"/>
<text x="1290" y="512.0" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="18" font-weight="600" fill="#161616" text-anchor="end">Target >= 0.60</text>
<path d="M628 487.4 H1086" fill="none" stroke="#525252" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="3 5"/>
<path d="M1076 487.4 H1086 V629.2 H1076" fill="none" stroke="#ff832b" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
<text x="1102" y="623.2" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="28" font-weight="600" fill="#8a3800" text-anchor="start">-0.24</text>
<rect x="1400" y="300" width="424" height="580" rx="12" fill="#f4f4f4" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1436" y="356" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="15" font-weight="500" fill="#525252" text-anchor="start" letter-spacing="2">READING THE CHART</text>
<text x="1436" y="420" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="20" font-weight="400" fill="#525252" text-anchor="start">Official split</text>
<text x="1436" y="468" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="40" font-weight="600" fill="#005d5d" text-anchor="start">0.68</text>
<text x="1436" y="502" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#161616" text-anchor="start">exceeds 0.60 on this split.</text>
<text x="1436" y="548" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="20" font-weight="400" fill="#525252" text-anchor="start">Unseen organisations</text>
<text x="1436" y="596" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="40" font-weight="600" fill="#8a3800" text-anchor="start">0.43</text>
<text x="1436" y="630" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#161616" text-anchor="start">falls below the target.</text>
<text x="1436" y="676" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="20" font-weight="400" fill="#525252" text-anchor="start">Gap</text>
<text x="1436" y="724" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="40" font-weight="600" fill="#8a3800" text-anchor="start">-0.24</text>
<text x="1436" y="758" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#161616" text-anchor="start">across different splits.</text>
<line x1="1436" y1="782" x2="1788" y2="782" stroke="#e0e0e0" stroke-width="1.5"/>
<text x="1436" y="816" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#161616" text-anchor="start">TriageLens is tested on</text>
<text x="1436" y="844" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="19" font-weight="400" fill="#161616" text-anchor="start">unseen organisations.</text>
<line x1="96" y1="1000" x2="1824" y2="1000" stroke="#e0e0e0" stroke-width="1.5"/><text x="96" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="start">Baseline: per-detector lookup - metric: macro-F1 - Source: Microsoft GUIDE dataset</text><text x="1824" y="1036" font-family="'Source Sans 3', 'Segoe UI', Arial, sans-serif" font-size="16" font-weight="400" fill="#525252" text-anchor="end" letter-spacing="2">BUSINESS UNDERSTANDING</text>
</svg>''',
}

# The error-cost figure uses a darker card surface than the other figures.
DARK = {
    "#005d5d": "#3ddbd9", "#007d79": "#08bdba",
    "#0e6027": "#42be65", "#161616": "#f4f4f4",
    "#198038": "#42be65", "#525252": "#c6c6c6",
    "#684e00": "#f1c21b", "#8a3800": "#ffb784",
    "#8d8d8d": "#6f6f6f", "#9edbd6": "#005d5d", "#a2191f": "#ff8389",
    "#da1e28": "#fa4d56", "#defbe6": "#2A3B2F",
    "#e0e0e0": "#393939", "#f4f4f4": "#262626",
    "#fcf4d6": "#423C24", "#ff832b": "#ff832b",
    "#fff1f1": "#482C2E", "#fff2e8": "#443327",
    "#ffffff": "#161616",
}


def main():
    (OUTPUT / "dark").mkdir(parents=True, exist_ok=True)
    BRIEF_FIGURES.mkdir(parents=True, exist_ok=True)
    for name, drawing in FIGURES.items():
        light = restyle(drawing) + "\n"
        palette = dict(DARK)
        if name == "02-error-cost":
            palette["#f4f4f4"] = "#333333"
        dark = re.sub(r"#[0-9a-fA-F]{6}", lambda match: palette[match.group()], light)
        (OUTPUT / f"{name}.svg").write_text(light, encoding="utf-8", newline="\n")
        (BRIEF_FIGURES / BRIEF_NAMES[name]).write_text(light, encoding="utf-8", newline="\n")
        (OUTPUT / "dark" / f"{name}-dark.svg").write_text(
            dark, encoding="utf-8", newline="\n"
        )


if __name__ == "__main__":
    main()
