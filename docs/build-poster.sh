#!/usr/bin/env sh
# Rebuild poster.pdf (A2 portrait, 1 page) from poster.html with headless Chrome.
set -e
cd "$(dirname "$0")"
node build.js
google-chrome --headless --no-sandbox --disable-gpu --no-pdf-header-footer --allow-file-access-from-files --virtual-time-budget=5000 --print-to-pdf=poster.pdf poster.html 2>&1 \
  | grep -vE 'dbus|DBus|^\s*$' || true   # hide Chrome's harmless sandbox D-Bus noise; real errors still show
test -s poster.pdf
pdfinfo poster.pdf | grep -E "Pages|Page size"
[ "$(pdfinfo poster.pdf | awk '/^Pages:/{print $2}')" = 1 ] || { echo "poster.pdf is not one page" >&2; exit 1; }
