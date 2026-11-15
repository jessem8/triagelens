#!/usr/bin/env sh
# Rebuild poster.pdf (A2 portrait, 1 page) from poster.html with headless Chrome.
set -e
cd "$(dirname "$0")"
node build.js
google-chrome --headless --no-sandbox --disable-gpu --no-pdf-header-footer --allow-file-access-from-files --virtual-time-budget=5000 --print-to-pdf=poster.pdf poster.html
pdfinfo poster.pdf | grep -E "Pages|Page size"
