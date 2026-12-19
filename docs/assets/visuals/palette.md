# TriageLens - Part 1 palette: Carbon Ops

The palette is recorded in `palette.json` and `docs/assets/tokens.css`. The script that generated these files is not in the repository. Hexes are IBM Carbon colours (`@carbon/colors` 11.62.0).
Light (Carbon White) is the default on the web, in print and on the poster; dark (Carbon Gray 100) is the alternate web theme.

- **Tool:** teal-60 `#007d79` for fills and strokes, teal-70 `#005d5d` as text (teal-40/30 in dark). Critical and Correct text use red-70 / green-70 so they pass 4.5:1 on every surface, including gray-20. IBM blue `#0f62fe` is deliberately not used, so the product does not read as an IBM clone.
- **Analyst:** yellow-30 `#f1c21b` as a fill only; yellow-70 `#684e00` for text and lines. Yellow (not orange) keeps the analyst apart from BP and Medium, which are orange.
- **Grades** (always with a text label): TP red-60 `#da1e28`, BP orange-40 `#ff832b` fill with `#161616` text (BP as text: orange-70 `#8a3800`), FP gray-70 `#525252`.
- **Error-cost severity:** Critical red-60 fill/tint; High red outline (dashed); Medium orange; Low gray; Correct green-60 `#198038`. Green appears only for Correct and the safe auto-close proposal.
- **Poster:** big dark fills use rich black `#161616` (print as C60 M40 Y40 K100; small text and lines K100 only, per design.md).

## Roles

| Role | Light | Dark | Use |
|---|---|---|---|
| `bg` | `#ffffff` (white) | `#161616` (gray-100) | Page background |
| `surface` | `#f4f4f4` (gray-10) | `#262626` (gray-90) | Cards, nodes, panels (Carbon layer-01) |
| `surface-2` | `#e0e0e0` (gray-20) | `#393939` (gray-80) | Chips, table heads, raised |
| `hairline` | `#e0e0e0` (gray-20) | `#393939` (gray-80) | Borders, gridlines, dividers |
| `hairline-strong` | `#c6c6c6` (gray-30) | `#525252` (gray-70) | Axis lines, strong borders |
| `text` | `#161616` (gray-100) | `#f4f4f4` (gray-10) | Primary text |
| `text-muted` | `#525252` (gray-70) | `#c6c6c6` (gray-30) | Secondary text, eyebrows, axis labels |
| `low` | `#8d8d8d` (gray-50) | `#6f6f6f` (gray-60) | Low cost: fills and strokes only, never text |
| `tool` | `#007d79` (teal-60) | `#08bdba` (teal-40) | TriageLens / the tool: strokes, fills |
| `tool-text` | `#005d5d` (teal-70) | `#3ddbd9` (teal-30) | Tool colour as text |
| `analyst` | `#f1c21b` (yellow-30) | `#f1c21b` (yellow-30) | Analyst / human: fills only |
| `analyst-ink` | `#684e00` (yellow-70) | `#f1c21b` (yellow-30) | Analyst lines and borders (pictograms, outlines) |
| `analyst-text` | `#684e00` (yellow-70) | `#f1c21b` (yellow-30) | Analyst colour as text |
| `critical` | `#da1e28` (red-60) | `#fa4d56` (red-50) | Critical / High: missed or buried attack |
| `critical-text` | `#a2191f` (red-70) | `#ff8389` (red-40) | Critical as text |
| `correct` | `#198038` (green-60) | `#42be65` (green-40) | Correct / safe auto-close proposal only |
| `correct-text` | `#0e6027` (green-70) | `#42be65` (green-40) | Correct as text |
| `medium` | `#ff832b` (orange-40) | `#ff832b` (orange-40) | Medium severity: fills and strokes only |
| `medium-text` | `#8a3800` (orange-70) | `#ffb784` (orange-30) | Medium as text |
| `grade-tp` | `#da1e28` (red-60) | `#fa4d56` (red-50) | TP chip fill |
| `grade-bp` | `#ff832b` (orange-40) | `#ff832b` (orange-40) | BP chip fill |
| `grade-fp` | `#525252` (gray-70) | `#c6c6c6` (gray-30) | FP chip fill |
| `grade-tp-text` | `#da1e28` (red-60) | `#ff8389` (red-40) | TP as text |
| `grade-bp-text` | `#8a3800` (orange-70) | `#ffb784` (orange-30) | BP as text |
| `grade-fp-text` | `#525252` (gray-70) | `#c6c6c6` (gray-30) | FP as text |
| `on-tp` | `#ffffff` (white) | `#161616` (gray-100) | Label on TP chip |
| `on-bp` | `#161616` (gray-100) | `#161616` (gray-100) | Label on BP chip |
| `on-fp` | `#ffffff` (white) | `#161616` (gray-100) | Label on FP chip |
| `on-tool` | `#ffffff` (white) | `#161616` (gray-100) | Label on tool button |
| `rich-black` | `#161616` (gray-100) | `#161616` (gray-100) | Large dark fills on the poster (print as C60 M40 Y40 K100) |

Tints (`*-tint`): Carbon 10-steps in light (critical red-10 `#fff1f1`, correct green-10 `#defbe6`, medium orange-10 `#fff2e8`, tool teal-10 `#d9fbfb`, analyst yellow-10 `#fcf4d6`, low gray-10 `#f4f4f4`); in dark, the fill mixed over `surface` (critical 16%, correct 14%, medium 14%, tool 14%, analyst 14%, low 18%).

## Contrast (WCAG 2.2, AA needs 4.5:1 for text)

Cross-checked against `research/sources/design/contrast.txt` (e.g. `#da1e28` on white 5.00, `#161616` on `#ff832b` 7.35, `#525252` on white 7.81).

| Theme | Text | on | Ratio | AA |
|---|---|---|---|---|
| light | `on-tp` #ffffff | `grade-tp` #da1e28 | 5.00 | pass |
| light | `on-bp` #161616 | `grade-bp` #ff832b | 7.35 | pass |
| light | `on-fp` #ffffff | `grade-fp` #525252 | 7.81 | pass |
| light | `on-tool` #ffffff | `tool` #007d79 | 4.99 | pass |
| light | `grade-tp-text` #da1e28 | `bg` #ffffff | 5.00 | pass |
| light | `grade-tp-text` #da1e28 | `surface` #f4f4f4 | 4.55 | pass |
| light | `grade-tp-text` #da1e28 | `critical-tint` #fff1f1 | 4.55 | pass |
| light | `grade-bp-text` #8a3800 | `bg` #ffffff | 7.94 | pass |
| light | `grade-bp-text` #8a3800 | `surface` #f4f4f4 | 7.21 | pass |
| light | `grade-bp-text` #8a3800 | `medium-tint` #fff2e8 | 7.22 | pass |
| light | `grade-fp-text` #525252 | `bg` #ffffff | 7.81 | pass |
| light | `grade-fp-text` #525252 | `surface` #f4f4f4 | 7.10 | pass |
| light | `text-muted` #525252 | `surface-2` #e0e0e0 | 5.92 | pass |
| light | `text` #161616 | `bg` #ffffff | 18.10 | pass |
| light | `text` #161616 | `surface` #f4f4f4 | 16.45 | pass |
| light | `text` #161616 | `surface-2` #e0e0e0 | 13.71 | pass |
| light | `text-muted` #525252 | `bg` #ffffff | 7.81 | pass |
| light | `text-muted` #525252 | `surface` #f4f4f4 | 7.10 | pass |
| light | `text-muted` #525252 | `surface-2` #e0e0e0 | 5.92 | pass |
| light | `tool-text` #005d5d | `bg` #ffffff | 7.71 | pass |
| light | `tool-text` #005d5d | `surface` #f4f4f4 | 7.01 | pass |
| light | `tool-text` #005d5d | `surface-2` #e0e0e0 | 5.84 | pass |
| light | `tool-text` #005d5d | `tool-tint` #d9fbfb | 7.03 | pass |
| light | `analyst-text` #684e00 | `bg` #ffffff | 7.84 | pass |
| light | `analyst-text` #684e00 | `surface` #f4f4f4 | 7.13 | pass |
| light | `analyst-text` #684e00 | `surface-2` #e0e0e0 | 5.94 | pass |
| light | `analyst-text` #684e00 | `analyst-tint` #fcf4d6 | 7.11 | pass |
| light | `critical-text` #a2191f | `bg` #ffffff | 7.79 | pass |
| light | `critical-text` #a2191f | `surface` #f4f4f4 | 7.08 | pass |
| light | `critical-text` #a2191f | `surface-2` #e0e0e0 | 5.90 | pass |
| light | `critical-text` #a2191f | `critical-tint` #fff1f1 | 7.09 | pass |
| light | `correct-text` #0e6027 | `bg` #ffffff | 7.72 | pass |
| light | `correct-text` #0e6027 | `surface` #f4f4f4 | 7.02 | pass |
| light | `correct-text` #0e6027 | `surface-2` #e0e0e0 | 5.85 | pass |
| light | `correct-text` #0e6027 | `correct-tint` #defbe6 | 7.00 | pass |
| light | `medium-text` #8a3800 | `bg` #ffffff | 7.94 | pass |
| light | `medium-text` #8a3800 | `surface` #f4f4f4 | 7.21 | pass |
| light | `medium-text` #8a3800 | `surface-2` #e0e0e0 | 6.01 | pass |
| light | `medium-text` #8a3800 | `medium-tint` #fff2e8 | 7.22 | pass |
| light | `text-muted` #525252 | `low-tint` #f4f4f4 | 7.10 | pass |
| light | `text` #161616 | `critical-tint` #fff1f1 | 16.46 | pass |
| light | `text` #161616 | `medium-tint` #fff2e8 | 16.47 | pass |
| light | `text` #161616 | `correct-tint` #defbe6 | 16.41 | pass |
| light | `text` #161616 | `low-tint` #f4f4f4 | 16.45 | pass |
| light | `text` #161616 | `analyst-tint` #fcf4d6 | 16.42 | pass |
| light | `text` #161616 | `tool-tint` #d9fbfb | 16.50 | pass |
| dark | `on-tp` #161616 | `grade-tp` #fa4d56 | 5.40 | pass |
| dark | `on-bp` #161616 | `grade-bp` #ff832b | 7.35 | pass |
| dark | `on-fp` #161616 | `grade-fp` #c6c6c6 | 10.59 | pass |
| dark | `on-tool` #161616 | `tool` #08bdba | 7.75 | pass |
| dark | `grade-tp-text` #ff8389 | `bg` #161616 | 7.63 | pass |
| dark | `grade-tp-text` #ff8389 | `surface` #262626 | 6.38 | pass |
| dark | `grade-tp-text` #ff8389 | `critical-tint` #482C2E | 5.29 | pass |
| dark | `grade-bp-text` #ffb784 | `bg` #161616 | 10.65 | pass |
| dark | `grade-bp-text` #ffb784 | `surface` #262626 | 8.91 | pass |
| dark | `grade-bp-text` #ffb784 | `medium-tint` #443327 | 7.07 | pass |
| dark | `grade-fp-text` #c6c6c6 | `bg` #161616 | 10.59 | pass |
| dark | `grade-fp-text` #c6c6c6 | `surface` #262626 | 8.86 | pass |
| dark | `text-muted` #c6c6c6 | `surface-2` #393939 | 6.76 | pass |
| dark | `text` #f4f4f4 | `bg` #161616 | 16.45 | pass |
| dark | `text` #f4f4f4 | `surface` #262626 | 13.76 | pass |
| dark | `text` #f4f4f4 | `surface-2` #393939 | 10.50 | pass |
| dark | `text-muted` #c6c6c6 | `bg` #161616 | 10.59 | pass |
| dark | `text-muted` #c6c6c6 | `surface` #262626 | 8.86 | pass |
| dark | `text-muted` #c6c6c6 | `surface-2` #393939 | 6.76 | pass |
| dark | `tool-text` #3ddbd9 | `bg` #161616 | 10.63 | pass |
| dark | `tool-text` #3ddbd9 | `surface` #262626 | 8.89 | pass |
| dark | `tool-text` #3ddbd9 | `surface-2` #393939 | 6.78 | pass |
| dark | `tool-text` #3ddbd9 | `tool-tint` #223B3B | 7.02 | pass |
| dark | `analyst-text` #f1c21b | `bg` #161616 | 10.75 | pass |
| dark | `analyst-text` #f1c21b | `surface` #262626 | 8.99 | pass |
| dark | `analyst-text` #f1c21b | `surface-2` #393939 | 6.86 | pass |
| dark | `analyst-text` #f1c21b | `analyst-tint` #423C24 | 6.55 | pass |
| dark | `critical-text` #ff8389 | `bg` #161616 | 7.63 | pass |
| dark | `critical-text` #ff8389 | `surface` #262626 | 6.38 | pass |
| dark | `critical-text` #ff8389 | `surface-2` #393939 | 4.87 | pass |
| dark | `critical-text` #ff8389 | `critical-tint` #482C2E | 5.29 | pass |
| dark | `correct-text` #42be65 | `bg` #161616 | 7.57 | pass |
| dark | `correct-text` #42be65 | `surface` #262626 | 6.33 | pass |
| dark | `correct-text` #42be65 | `surface-2` #393939 | 4.83 | pass |
| dark | `correct-text` #42be65 | `correct-tint` #2A3B2F | 4.98 | pass |
| dark | `medium-text` #ffb784 | `bg` #161616 | 10.65 | pass |
| dark | `medium-text` #ffb784 | `surface` #262626 | 8.91 | pass |
| dark | `medium-text` #ffb784 | `surface-2` #393939 | 6.80 | pass |
| dark | `medium-text` #ffb784 | `medium-tint` #443327 | 7.07 | pass |
| dark | `text-muted` #c6c6c6 | `low-tint` #333333 | 7.40 | pass |
| dark | `text` #f4f4f4 | `critical-tint` #482C2E | 11.40 | pass |
| dark | `text` #f4f4f4 | `medium-tint` #443327 | 10.92 | pass |
| dark | `text` #f4f4f4 | `correct-tint` #2A3B2F | 10.82 | pass |
| dark | `text` #f4f4f4 | `low-tint` #333333 | 11.49 | pass |
| dark | `text` #f4f4f4 | `analyst-tint` #423C24 | 10.03 | pass |
| dark | `text` #f4f4f4 | `tool-tint` #223B3B | 10.87 | pass |

Fill-only colours never carry text: `low` (gray-50/60), `analyst` (yellow-30), `medium` and `grade-bp` (orange-40, 2.46:1 on white).

## Type

- Source Sans 3 Semibold headings, Regular body, labels, numbers and codes (OFL 1.1); no monospace font.
- Icons: IBM Carbon icons; illustrations: IBM Carbon pictograms (both Apache-2.0), coloured with `currentColor`.

## Figures

Each figure is stored in the light palette (`visuals/*.svg|png`, 3840x2160) and as a dark copy (`visuals/dark/*-dark.svg|png`).
