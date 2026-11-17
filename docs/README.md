# TriageLens | Part 1 site

[Repository](../README.md) | [Project description](../triagelens.md) | [Data contract](data_contract.md)

Three static pages built from one source. They work offline, with no CDN or external requests, from `file://` or GitHub Pages.

| Page | File | What it is |
|---|---|---|
| Brief | `index.html` | The whole Part 1 doc, with a side nav, the clickable error-cost table and the auto-close explorer |
| Journey | `journey.html` | "One incident's journey": scrollytelling from evidence rows to the analyst's decision |
| Poster | `poster.html`, `poster.pdf` | Updated HTML and the archived A2 PDF from before the explanation and split corrections |

[Open the brief source](01_business_understanding.md) | [Browse the brief HTML](index.html) | [Browse the journey HTML](journey.html) | [View the current poster](poster.html) | [Archived poster PDF](poster.pdf)

[Rebuild](#rebuild) | [Source and section mapping](#single-source-of-truth) | [Example data](#example-data) | [Design](#design-palette-icons-illustrations) | [Pages setup](#github-pages) | [QA](#qa)

## Rebuild

```sh
node build.js        # regenerates index.html, journey.html, poster.html, assets/content.js
./build-poster.sh    # runs build.js, then prints poster.pdf and checks it is 1 page
```

<details>
<summary>Poster-only command, page size and print settings</summary>

Poster only, one line (run in this folder):

```sh
google-chrome --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf=poster.pdf poster.html
```

Check: `pdfinfo poster.pdf` shows `Pages: 1` and `Page size: 1191.12 x 1684.08 pts (A2)`. CSS has no `A2` keyword, so `poster.css` sets `@page { size: 420mm 594mm }`.

</details>

## Single source of truth

All text comes from the Part 1 doc. Nothing is typed into the HTML by hand.

- **Text:** `docs/01_business_understanding.md`
- **Labels and examples:** `build/ui.json` holds the diagram labels, journey step titles, example cards and explorer settings. Any field it quotes from the doc must match the doc word for word. `build.js` checks this and prints a warning if a quote is missing.

`build.js` looks for the doc in this order:
1. `TL_DOC`
2. `../repo/docs/01_business_understanding.md`
3. `./01_business_understanding.md` (when this folder's contents are copied into the repo's `docs/`)
4. `../01_business_understanding.md`

The doc's `figures/` folder is copied to `assets/figures/`.

It writes the text into the HTML itself, so the pages read without JavaScript and can be crawled. It also writes the same content to `assets/content.js` (a script rather than JSON, because `fetch` of JSON fails on `file://`).

<details>
<summary>Explore the heading map and rendering rules</summary>

### How the doc's headings map to sections

`build/ui.json` -> `sectionMap`. Each pattern is a case-insensitive regex, and French headings match too.

| `##` heading in the doc (pattern) | Section id | Brief | Journey | Poster |
|---|---|---|---|---|
| Context (`^context\|contexte`) | `#context` | full text | step 2 link | - |
| The business problem (`business problem\|probl\u00e9matique`) | `#problem` | full text; its first sentence is "the problem in one sentence" | hero | header |
| Objectives | `#objectives` | full text | steps 3-5 quote items 1-3 | numbered list |
| Problem types | `#problem-types` | three cards, then the doc table | step 3 link | three cards |
| Questions the model answers | `#questions` | full text | step 4 link | grouped lists |
| Success criteria | `#success` | chart and table | step 5 quote | chart, then the table's first three columns |
| Error-cost table (`error\|co\u00fbt`) | `#error-costs` | the table becomes the clickable matrix, followed by the explorer | step 5 link | static matrix |
| TriageLens flow (`flow\|flux\|pipeline`) | `#flow` | diagram and list of journey steps | the whole page | diagram |
| Data source | `#data` | full text | step 1 quotes | - |
| Ethics | `#ethics` | full text | step 6 quote | - |

How the parts of the doc are used:
- The `#` title becomes the eyebrow.
- The paragraph before the first `##` is the intro.
- Image lines are swapped for live components, chosen by file name: `*problem_types*` becomes the cards, `*known_vs_unseen*` the chart, `*error_cost*` is replaced by the matrix, and `*flow*` the diagram.
- A heading that doesn't match the map is still rendered, and the build warns about it.

Inline marks:
- `[text](url)` becomes a normal link.
- The word "unverified" is always shown with a visible label.
- `[TODO: ...]` is shown as a dashed marker. There are none at the moment.

</details>

## Example data

The explorer uses 200 made-up incidents, with a fixed seed set in `build/ui.json`. They are labelled "Example data - illustrative, not model results". Their class mix (98 BP, 61 FP, 41 TP) roughly follows the graded GUIDE incidents, and every score is invented. The journey's example cards are also labelled "Example".

## Part 1 figures

Run `python scripts/generate_part1_figures.py` from the repository root to regenerate the four Part 1 SVG diagrams, their dark versions and the copies used in the brief. The script contains their vector artwork and light-to-dark palette mapping. The known-versus-unseen chart displays the recorded detector lookup scores rounded to two decimals.

## Design: palette, icons, illustrations

<details>
<summary>Inspect the palette, assets and journey behaviour</summary>

- **Palette "Carbon Ops"** (IBM Carbon colours, `@carbon/colors` 11.62.0). Light (Carbon White) is the default and is always used for print and the poster; dark (Carbon Gray 100) is the alternate web theme (system preference or the toggle). Tool = teal-60 `#007d79` (text teal-70 `#005d5d`); analyst = yellow-30 `#f1c21b` fill, yellow-70 `#684e00` text/lines; grades TP red-60 `#da1e28`, BP orange-40 `#ff832b` (dark text; BP as text orange-70 `#8a3800`), FP gray-70 `#525252`; severity Critical red, High dashed red outline, Medium orange, Low gray, Correct green-60 `#198038` (green only for Correct and the safe auto-close proposal). Tokens: `assets/tokens.css`, generated with `assets/visuals/palette.json` and `palette.md` by `src/palette.py`; every text pair passes 4.5:1 (table in `palette.md`).
- **Icons:** IBM Carbon icons, Apache-2.0, only the ones used, in `assets/icons/` with `LICENSE`. **Illustrations:** IBM Carbon pictograms, Apache-2.0, in `assets/pictograms/` with `LICENSE`. `build.js` inlines both as one hidden SVG sprite (`<use href="#i-...">` / `#p-...`), coloured with `currentColor`; it warns if a referenced file is missing.
- **Journey graphic:** one SVG (`stageSvg` in `build/components.js`) with six full states (`st-1` ... `st-6`) written to `assets/stage.css` by `build.js`. `assets/journey.js` only picks the step on the trigger line and calls `render(n)`, which sets the whole state; layout is CSS (`position: sticky`, `svh` units, `isolation: isolate`, no overflow on ancestors). Mobile keeps the graphic stuck in a compact band at the top. JavaScript off or reduced motion: every step is a static card with its own picture. The reading progress bar uses `animation-timeline: scroll()` inside `@supports`, with a tiny JS fallback.

</details>

## GitHub Pages

Copy the contents of this folder into the repo's `docs/`. Then go to Settings -> Pages and choose "Deploy from a branch", `main`, `/docs`. `.nojekyll` is included, and all paths are relative.

## Fonts

<details>
<summary>Font files and licence</summary>

IBM Plex Sans (variable) and IBM Plex Mono (Regular, Medium, SemiBold) ship unmodified in `assets/fonts/`, under the SIL Open Font License 1.1 (`assets/fonts/OFL.txt`). They aren't subset, because "Plex" is a Reserved Font Name.

</details>

## QA

<details>
<summary>Inspect the existing QA scripts and checks</summary>

Scripts in `/workspace/part1/stage-qa/` (outside the site folder):
- `shots.js <out> [light|dark]`: brief, poster and every half-viewport of the journey at 1440x900 and 390x844, plus the PDF page; logs every non-`file://` request.
- `jsteps.js <out>`: one shot per journey step, plus fast-scroll, deep-link (`#step-5`) and resize-across-breakpoint checks of the graphic state.
- `variants.js <out>`: JavaScript-off and reduced-motion renders.
- `qa.js`: text contrast against the real background (light and dark, both sizes), horizontal overflow, headings, alt text, JS errors, keyboard focus.
- `compare.py`: before/after JPGs in `compare/`.

</details>

[Back to top](#triagelens--part-1-site)
