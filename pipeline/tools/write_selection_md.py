"""Write SELECTION.md from the selection run (work/selection.json, excluded.json, flagged.json) and decisions.json.

Usage: python -I write_selection_md.py <work_dir> <decisions.json> <catalog.json or -> <out.md>
"""
import collections
import json
import os
import sys

RULES = [
    ("tos", "ToS / Community Guidelines (excluded)"),
    ("review_sex", "Catalogue says sexual content; not reviewed by hand (excluded until someone looks)"),
    ("review_hate", "Catalogue says race/hate subject; not reviewed by hand (excluded until someone looks)"),
    ("reference", "Reference works"),
    ("periodical", "Periodicals and magazine issues"),
    ("gov_legal", "Government, political and legal documents"),
    ("data", "Audio and data entries"),
    ("scholarship", "Literary scholarship and textbooks"),
    ("not_literature", "Non-fiction outside literature (history, science, religion, philosophy treatises, how-to)"),
    ("compilation", "Collected-works compilations (the single works are in)"),
    ("duplicate", "Duplicates (another edition or translation is in)"),
    ("too_big", "Too big for the budget"),
    ("no_text", "No plain-text file"),
    ("removed", "Removed by an admin (Control Room)"),
    ("add_refused", "Added by number, but refused (the reason says why)"),
]


def esc(s):
    return (s or "").replace("|", "\\|").replace("$b", "").strip()


def main(work, dec_path, cat_path, out):
    sel = json.load(open(os.path.join(work, "selection.json"), encoding="utf-8"))
    exc = json.load(open(os.path.join(work, "excluded.json"), encoding="utf-8"))
    flg = json.load(open(os.path.join(work, "flagged.json"), encoding="utf-8"))
    dec = json.load(open(dec_path, encoding="utf-8"))
    cat = json.load(open(cat_path, encoding="utf-8")) if cat_path != "-" and os.path.exists(cat_path) else None
    by = collections.defaultdict(list)
    for e in exc:
        by[e["rule"]].append(e)
    L = []
    w = L.append
    w("# Hearth Orbital Library: book selection")
    w("")
    w("Staged by the gutenberg_library session for the main session's review. **Nothing here is final until main says so.** "
      "Flags (section 3) are listed with the default the build uses now; flip any of them in `pipeline/decisions.json` "
      "and re-run `tools/rebuild.sh` (selection, processing, catalog).")
    w("")
    w(f"- **Selected: {len(sel)} books** (raw text {sum(x['size'] for x in sel) / 1e6:.0f} MB before cleaning)."
      + (f" Hosted size after cleaning: see STATUS.md." if cat else ""))
    w(f"- Excluded while walking the list: {len(exc)} (every one is listed in section 4 with its rule).")
    w(f"- Flagged for main: {len(flg)} ({sum(1 for f in flg if f['default'] == 'include')} in by default, "
      f"{sum(1 for f in flg if f['default'] != 'include')} out by default).")
    w(f"- Popularity cut-off: the 1,500th book scores {sel[-1]['score']:,} (see section 1).")
    w("")
    w("## 1. Source and ranking")
    w("")
    w("- Catalogue: Project Gutenberg's offline catalogs (`pg_catalog.csv` and the RDF feed `rdf-files.tar.bz2`, both from "
      "gutenberg.org/cache/epub/feeds/, public domain). The CSV has no download counts, so the ranking uses the RDF feed's "
      "`pgterms:downloads` (downloads in the last 30 days, the same number as the site's \"Top 100\").")
    w("- Candidates: type Text, language exactly English, rights \"Public domain in the USA\", a plain-text UTF-8 file, "
      "walked from most to least downloaded until 1,500 pass every rule below.")
    w("- **Bot traffic correction.** The raw 30-day counts have artefacts: the whole block of ebooks 78000-78134 shows about "
      "24,400 downloads each (an automated crawl; their neighbours get about 400), and recent releases get a first-month bump. "
      "So the ranking uses a *score*: downloads minus the larger of the medians of the 10 ebook numbers just below and just "
      "above. Old books barely move (Pride and Prejudice 208,430 -> 207,690); crawled blocks fall to what readers actually add. "
      "Tables below show the raw downloads.")
    w("- Books added in the last year or two (ids 75000+: 1920s-50s novels, pulps, westerns that recently entered the US public "
      "domain) still pass when readers take to them. I read every title, but could not read each of these lesser-known books; "
      "their ToS screen is the catalogue subjects plus the title.")
    w("")
    w("## 2. Rules")
    w("")
    w("**In: stories and readable literature.** A book is in when Gutenberg shelves it as Novels, Short Stories, Poetry, "
      "Plays, Children's, Sci-Fi & Fantasy, Crime/Mystery, Adventure, Humour, Romance, Historical Novels, Horror, Gothic, "
      "Fairy Tales or Westerns; or its Library of Congress class is literature (PA, PG-PT, PZ) with fiction / poetry / drama / "
      "tales subjects; or it is a literature-class essay, letters or 'Classics of Literature' book (so Plato's dialogues, "
      "Montaigne-style essays, Marcus Aurelius' Meditations in the PA class, Emerson, Thoreau, Wilde's essays are in).")
    w("")
    w("**Out:**")
    w("- *Reference*: dictionaries, encyclopaedias, indexes, thesauri, handbooks and manuals, gazetteers, quotations, CIA "
      "factbooks, etiquette and cookery books.")
    w("- *Periodicals*: magazine and journal issues (Punch, Strand, Astounding, Weird Tales, Household Words, ...).")
    w("- *Government / legal / political documents*: constitutions, treaties, reports, law texts and political treatises "
      "(Leviathan, The Prince, Federalist Papers, Democracy in America ...): not stories.")
    w("- *Audio and data entries*; *literary scholarship and textbooks*; *non-fiction outside literature* (history, "
      "science, religion and scripture, philosophy treatises outside the literature class, how-to, hobby and school books).")
    w("- *Duplicates*: other editions, translations and illustrated reprints of a book that's in; volumes of a work whose "
      "complete edition is in; the giant collected-works compilations (Complete Works of Shakespeare, Cambridge Edition "
      "volumes, Entire Works of Mark Twain) because the single works are in.")
    w(f"- *Size*: a book over {dec.get('max_book_bytes', 0) / 1e6:.1f} MB of text is in only with at least "
      f"{dec.get('big_min_downloads', 0):,} downloads (so War and Peace, Les Misérables, Monte Cristo, Middlemarch, Moby-Dick "
      f"stay) and never over {dec.get('hard_max_bytes', 0) / 1e6:.1f} MB; this keeps the site well under GitHub Pages' 1 GB.")
    w("- **VRChat ToS / Community Guidelines**: explicit sexual works (Victorian erotica and similar), hateful or extremist "
      "propaganda (the Klan novel The Clansman), racist content, glorification of violence. Screened by catalogue subjects "
      "(Erotic, Erotica, Sexuality & Erotica shelf, Flagellation, Courtesans, Ku Klux Klan, Racism, Race relations, Eugenics, "
      "Propaganda, Lynching, ...), then every hit and all 1,500 selected titles read by hand. Anti-racist and documentary works "
      "that only *carry* such a subject (Ida B. Wells, Passage to India, Autobiography of an Ex-Colored Man) are not excluded "
      "for it; the Wells pamphlets are out as non-literature.")
    w("")
    w("## 3. Flags for the main session (borderline classics with dated content)")
    w("")
    w("Decided by the main session with the user on 2026-11-14 (the last column). \"Include\" books are in the 1,500 and "
      "hosted; \"exclude\" books are not hosted. Any line can still be flipped in `pipeline/decisions.json`.")
    w("")
    w("| id | title | author | downloads | why it's flagged | my recommendation | **main's decision** |")
    w("|---|---|---|---|---|---|---|")
    ids = dec.get("ids", {})
    for f in sorted(flg, key=lambda x: -x["downloads"]):
        rec = ids.get(str(f["id"]), {}).get("rec", "")
        main_d = ids.get(str(f["id"]), {}).get("main", "(pending: default " + f["default"] + ")")
        w(f"| {f['id']} | {esc(f['title'])[:70]} | {esc(f['author'])[:30]} | {f['downloads']:,} | {esc(f['why'])} | "
          f"{rec} | **{main_d}** |")
    w("")
    w("Manual calls that are *not* flags (applied, listed for transparency):")
    w("")
    for kind, label in (("ok", "kept after review"), ("tos", "excluded under ToS"), ("not_literature", "excluded as non-literature"),
                        ("scholarship", "excluded as scholarship"), ("duplicate", "excluded as duplicates")):
        group = collections.defaultdict(list)
        for k, v in ids.items():
            if v["kind"] == kind:
                group[v["why"]].append(k)
        for why, ks in group.items():
            w(f"- {label}: {why}: {', '.join(sorted(ks, key=int))}")
    w("")
    w("### Readable non-fiction that the story focus leaves out (could be opted in)")
    w("")
    w("The most-read books excluded only as non-literature or political/legal: memoirs, philosophy, scripture, travel and "
      "history people do read for pleasure. To add any, add it by number from the Control Room (or put its id in \"add\" in `pipeline/decisions.json`) "
      "and rebuild; added books come on top of the 1,500.")
    w("")
    w("| id | title | author | downloads | rule |")
    w("|---|---|---|---|---|")
    nonlit = sorted([e for e in exc if e["rule"] in ("not_literature", "gov_legal")], key=lambda x: -x.get("score", x["downloads"]))[:40]
    for e in nonlit:
        w(f"| {e['id']} | {esc(e['title'])[:80]} | {esc(e['author'])[:30]} | {e['downloads']:,} | {e['rule']} |")
    w("")
    w("## 4. Everything excluded, by rule")
    w("")
    w("Only books that were reached while walking down the download ranking are listed (the walk stops at the 1,500th book in). "
      "Sorted by downloads.")
    for rule, label in RULES:
        items = sorted(by.get(rule, []), key=lambda x: -x["downloads"])
        if not items:
            continue
        w("")
        w(f"### {label}: {len(items)}")
        w("")
        w("| id | title | author | downloads | reason |")
        w("|---|---|---|---|---|")
        for e in items:
            w(f"| {e['id']} | {esc(e['title'])[:80]} | {esc(e['author'])[:30]} | {e['downloads']:,} | {esc(e['why'])[:110]} |")
    w("")
    w("## 5. The 1,500 (rank, id, title, author, shelf, pages)")
    w("")
    shelf = {b["id"]: b for b in cat["books"]} if cat else {}
    w("| # | id | title | author | shelf | pages |")
    w("|---|---|---|---|---|---|")
    for i, b in enumerate(sel):
        c = shelf.get(b["id"], {})
        w(f"| {i + 1} | {b['id']} | {esc(c.get('t', b['title']))[:80]} | {esc(c.get('a', b['author']))[:30]} | {c.get('s', '')} | {c.get('p', '')} |")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote", out, len(L), "lines")


if __name__ == "__main__":
    main(*sys.argv[1:5])
