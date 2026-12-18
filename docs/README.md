# TriageLens | Part 1 site

[Repository](../README.md) | [Project description](../triagelens.md) | [Data contract](data_contract.md)

## Open the site offline

On GitHub, choose **Code > Download ZIP** and extract the whole archive. Open `docs/index.html` in your browser and keep `docs/assets/` beside the pages. Use the site navigation to open the illustrated journey or the poster. To read the brief on GitHub, open the [Part 1 brief source](01_business_understanding.md).

| Page | What it covers |
|---|---|
| [Brief](index.html) | The Part 1 text, error-cost table and auto-close explorer |
| [Journey](journey.html) | One incident from evidence rows to the analyst's decision |
| [Current poster](poster.html) | A2 summary of the brief |
| [Archived poster PDF](poster.pdf) | The print version from before the explanation and split corrections |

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

The builder reads the business brief and `build/ui.json` to generate the HTML.

- **Text:** `docs/01_business_understanding.md`
- **Labels and examples:** `build/ui.json` holds the diagram labels, journey step titles, example cards and explorer settings. Any field it quotes from the doc must match the doc word for word. `build.js` checks this and prints a warning if a quote is missing.

`build.js` looks for the doc in this order:
1. `TL_DOC`
2. `./01_business_understanding.md`
3. `../repo/docs/01_business_understanding.md`
4. `../01_business_understanding.md`

The doc's `figures/` folder is copied to `assets/figures/`.

The HTML contains all the page text and remains readable with JavaScript off. Only the brief loads `assets/content.js`, which supplies the explorer's data. Keeping the data in a script lets the explorer work from `file://`.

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

- **Palette "Carbon Ops"** (IBM Carbon colours, `@carbon/colors` 11.62.0). Light (Carbon White) is the default and is always used for print and the poster; dark (Carbon Gray 100) is the alternate web theme (system preference or the toggle). Tool = teal-60 `#007d79` (text teal-70 `#005d5d`); analyst = yellow-30 `#f1c21b` fill, yellow-70 `#684e00` text/lines; grades TP red-60 `#da1e28`, BP orange-40 `#ff832b` (dark text; BP as text orange-70 `#8a3800`), FP gray-70 `#525252`; severity Critical red, High dashed red outline, Medium orange, Low gray, Correct green-60 `#198038` (green only for Correct and the safe auto-close proposal). Tokens: `assets/tokens.css`, with the palette recorded in `assets/visuals/palette.json` and `palette.md`; every text pair passes 4.5:1 (table in `palette.md`). The script that generated these files is not in the repository.
- **Tokens and type:** `assets/tokens.css` has three tiers: primitives (`--p-*`), semantic roles (colour per theme, type scale, spacing, radius, motion) and component tokens (buttons, tables, cards, the poster's millimetre scale). `base.css`, `poster.css` and the generated `stage.css` read only `var(--...)`; breakpoints are the only literals. Source Sans 3 sets all text: Semibold for headings, Regular for body, labels and numbers (its digits are tabular). Numeric table columns are right-aligned. Motion runs 150 to 300 ms and is instant under reduced motion.
- **Icons:** Lucide (`lucide-static` 1.85.0), ISC licence (a few icons derive from Feather, MIT), only the ones used, in `assets/icons/` with `LICENSE`. The journey pictograms are the same Lucide set drawn larger, so the site uses one icon family. `build.js` inlines them as one hidden SVG sprite (`<use href="#i-...">` / `#p-...`); they are outline icons coloured with `currentColor`, with stroke widths set by tokens (`--icon-stroke`, `--picto-stroke`), and it warns if a referenced file is missing.
- **Journey graphic:** one SVG (`stageSvg` in `build/components.js`) with six full states (`st-1` ... `st-6`) written to `assets/stage.css` by `build.js`. `assets/journey.js` only picks the step on the trigger line and calls `render(n)`, which sets the whole state; layout is CSS (`position: sticky`, `svh` units, `isolation: isolate`, no overflow on ancestors). Mobile keeps the graphic stuck in a compact band at the top. JavaScript off or reduced motion: every step is a static card with its own picture. The reading progress bar uses `animation-timeline: scroll()` inside `@supports`, with a tiny JS fallback.

</details>

## GitHub Pages

The pages work offline with the private source ZIP. If Pages hosting is configured, it can serve `/docs` on `main`. `.nojekyll` is included, and all paths are relative.

## Fonts

<details>
<summary>Font files and licence</summary>

Adobe Source Sans 3 (Regular and Semibold), the typeface of the notebook figures, ships unmodified in `assets/fonts/`, under the SIL Open Font License 1.1 (`assets/fonts/OFL.txt`). The site uses no monospace font: Source Sans 3 digits are tabular by default, so numbers, labels and code use the same family. The standalone SVG diagrams embed a subset of the same two fonts, so they render in Source Sans 3 offline.

</details>

## QA

<details>
<summary>Inspect the QA checks</summary>

The QA scripts used for these pages are not in the repository. They took screenshots at 1440x900 and 390x844 (light and dark) and one per journey step, rendered the JavaScript-off and reduced-motion variants, and checked text contrast, overflow, headings, alt text and keyboard focus.

</details>

[Back to top](#triagelens--part-1-site)
