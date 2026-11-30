#!/usr/bin/env bash
# Rebuild everything after a change to the rules or decisions (run from staging/gutenberg_library):
#   decisions.json -> work/selection.json -> site/ (chunks, catalog.json, README, index) -> SELECTION.md
# Books that a flip brings in must already be in raw/texts (every flagged book is downloaded); otherwise run
#   python -I tools/harvest.py <ids.txt> raw/texts   first.
set -euo pipefail
cd "$(dirname "$0")/.."
python -I tools/make_decisions.py decisions.json
python -I tools/select_books.py raw/rdf_catalog.json decisions.json work
python -I tools/process_books.py work/selection.json raw/texts site
python -I tools/site_files.py site
python -I tools/write_selection_md.py work decisions.json site/catalog.json SELECTION.md
du -sh site
