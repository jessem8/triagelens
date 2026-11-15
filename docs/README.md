# TriageLens · Part 1 site

Three static pages built from one source. They work offline, with no CDN or external requests, from `file://` or GitHub Pages.

| Page | File | What it is |
|---|---|---|
| Brief | `index.html` | The whole Part 1 doc, with a side nav, the clickable error-cost table and the auto-close explorer |
| Journey | `journey.html` | "One incident's journey": scrollytelling from evidence rows to the analyst's decision |
| Poster | `poster.html`, `poster.pdf` | One A2 portrait page |

## Rebuild

```sh
node build.js        # regenerates index.html, journey.html, poster.html, assets/content.js
./build-poster.sh    # runs build.js, then prints poster.pdf and checks it is 1 page
```

Poster only, one line (run in this folder):

```sh
google-chrome --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf=poster.pdf poster.html
```

Check: `pdfinfo poster.pdf` shows `Pages: 1` and `Page size: 1191.12 x 1684.08 pts (A2)`. CSS has no `A2` keyword, so `poster.css` sets `@page { size: 420mm 594mm }`.

## Single source of truth

All text comes from the Part 1 doc. Nothing is typed into the HTML by hand.

- **Text:** `docs/01_business_understanding.md`
- **Citations:** `docs/01_sources.md` (the `S1`–`S10` table)
- **Labels and examples:** `build/ui.json` holds the diagram labels, journey step titles, example cards and explorer settings. Any field it quotes from the doc must match the doc word for word. `build.js` checks this and prints a warning if a quote is missing.

`build.js` looks for the doc in this order:
1. `TL_DOC`
2. `../repo/docs/01_business_understanding.md`
3. `./01_business_understanding.md` (when this folder's contents are copied into the repo's `docs/`)
4. `../01_business_understanding.md`

The sources file is `TL_SOURCES`, or else `01_sources.md` next to the doc. The doc's `figures/` folder is copied to `assets/figures/`.

It writes the text into the HTML itself, so the pages read without JavaScript and can be crawled. It also writes the same content to `assets/content.js` (a script rather than JSON, because `fetch` of JSON fails on `file://`).

### How the doc's headings map to sections

`build/ui.json` → `sectionMap`. Each pattern is a case-insensitive regex, and French headings match too.

| `##` heading in the doc (pattern) | Section id | Brief | Journey | Poster |
|---|---|---|---|---|
| Context (`^context\|contexte`) | `#context` | full text | step 2 link | — |
| The business problem (`business problem\|problématique`) | `#problem` | full text; its first sentence is "the problem in one sentence" | hero | header |
| Objectives | `#objectives` | full text | steps 3–5 quote items 1–3 | numbered list |
| Problem types | `#problem-types` | three cards, then the doc table | step 3 link | three cards |
| Questions the model answers | `#questions` | full text | step 4 link | grouped lists |
| Success criteria | `#success` | chart and table | step 5 quote | chart, then the table's first three columns |
| Error-cost table (`error\|coût`) | `#error-costs` | the table becomes the clickable matrix, followed by the explorer | step 5 link | static matrix |
| TriageLens flow (`flow\|flux\|pipeline`) | `#flow` | diagram and list of journey steps | the whole page | diagram |
| Data source | `#data` | full text | step 1 quotes | — |
| Ethics | `#ethics` | full text | step 6 quote | — |

How the parts of the doc are used:
- The `#` title becomes the eyebrow.
- The paragraph before the first `##` is the intro.
- Image lines are swapped for live components, chosen by file name: `*problem_types*` becomes the cards, `*known_vs_unseen*` the chart, `*error_cost*` is replaced by the matrix, and `*flow*` the diagram.
- A heading that doesn't match the map is still rendered, and the build warns about it.

Inline marks:
- `[[S5]](url)` and `[S2]` become citation chips.
- The word "unverified" is always shown with a visible label.
- `[TODO: …]` is shown as a dashed marker. There are none at the moment.

## Example data

The explorer uses 200 made-up incidents, with a fixed seed set in `build/ui.json`. They are labelled "Example data — illustrative, not model results". Their class mix (98 BP, 61 FP, 41 TP) roughly follows the graded GUIDE incidents, and every score is invented. The journey's example cards are also labelled "Example".

## GitHub Pages

Copy the contents of this folder into the repo's `docs/`. Then go to Settings → Pages and choose "Deploy from a branch", `main`, `/docs`. `.nojekyll` is included, and all paths are relative.

## Fonts

IBM Plex Sans (variable) and IBM Plex Mono (Regular, Medium, SemiBold) ship unmodified in `assets/fonts/`, under the SIL Open Font License 1.1 (`assets/fonts/OFL.txt`). They aren't subset, because "Plex" is a Reserved Font Name.

## QA

`/workspace/part1/site-qa/qa.js` takes screenshots of every page:
- at 1440×900 and 390×844
- in dark, light, reduced-motion and JavaScript-off modes

It also logs every request (each one must be `file://`), checks that the poster fits, and tests the explorer with the mouse and keyboard. `sentences.js` checks that every shared string on the journey and the poster appears exactly as written in the brief.
