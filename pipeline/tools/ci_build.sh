#!/usr/bin/env bash
# The library build for GitHub Actions (L2 staging, 2026-11-30). The same steps as tools/rebuild.sh, in the same
# order with the same scripts, plus fetching any book text that isn't in raw/texts yet (harvest.py: one request at a
# time, 2 s apart, resumable). Writes the site into $1 (default ../site_out). Inside pipeline/ it writes only what
# rebuild.sh does there too (work/, raw/texts); the published site comes only from $1.
#   run from pipeline/:  bash tools/ci_build.sh <out_dir>
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-../site_out}"
mkdir -p work raw/texts "$OUT"
# decisions.json is the source of truth (L3, 2026-11-30); make_decisions.py is archived in pipeline/archive/
python -I tools/select_books.py raw/rdf_catalog.json decisions.json work
# texts the selection needs that aren't here yet (the cache, or the seed from the PC, normally has them all)
python -I - <<'PY'
import json, os
sel = json.load(open("work/selection.json", encoding="utf-8"))
missing = [str(b["id"]) for b in sel if not (os.path.exists(f"raw/texts/{b['id']}.txt") and os.path.getsize(f"raw/texts/{b['id']}.txt") > 0)]
open("work/missing_ids.txt", "w").write("\n".join(missing) + ("\n" if missing else ""))
print(f"{len(sel)} books selected, {len(missing)} texts to fetch")
PY
if [ -s work/missing_ids.txt ]; then python -I tools/harvest.py work/missing_ids.txt raw/texts; fi
python -I tools/process_books.py work/selection.json raw/texts "$OUT"
python -I tools/site_files.py "$OUT"
# L3 (2026-11-30): what happened to each book added by number (in / refused with the reason; a text that turned out to
# have no body is refused here, never dropped silently). Read by compare-tree.mjs --adds for the Control Room.
python -I - "$OUT" <<'PY'
import json, os, sys
out = sys.argv[1]
dec = json.load(open("decisions.json", encoding="utf-8"))
cat = {b["id"]: b for b in json.load(open(os.path.join(out, "catalog.json"), encoding="utf-8"))["books"]}
refused = {r["id"]: r for r in json.load(open("work/add_refused.json", encoding="utf-8"))}
rep_path = os.path.join(out, "..", "process_report.json")
dropped = {r["id"]: r["error"] for r in json.load(open(rep_path, encoding="utf-8")) if "error" in r} if os.path.exists(rep_path) else {}
report = []
for raw in dec.get("add", []):
    i = int(raw)
    if i in cat:
        report.append({"id": i, "status": "in", "title": cat[i]["t"], "author": cat[i]["a"], "shelf": cat[i]["s"]})
    elif i in refused:
        report.append({"id": i, "status": "refused", "title": refused[i]["title"], "why": refused[i]["why"]})
    else:
        report.append({"id": i, "status": "refused", "why": "no text in the file" + (f" ({dropped[i]})" if i in dropped else "")})
json.dump(report, open("work/add_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for r in report:
    print(f"add #{r['id']}: {r['status']}" + (f" ({r['why']})" if r.get("why") else ""))
PY
python -I tools/write_selection_md.py work decisions.json "$OUT/catalog.json" work/SELECTION.md
du -sh "$OUT"
