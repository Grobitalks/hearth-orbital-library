"""Pick the Library's books from the parsed RDF catalog.

Usage: python -I select_books.py <rdf_catalog.json> <decisions.json> <out_dir> [target=1500]

Walks English, US-public-domain Text entries by download count (last 30 days, from the RDF feed) and sorts each one into:
  selected   - a story / readable literary work that passes every rule
  excluded   - with a rule name and a reason (reference, periodical, not literature, ToS, duplicate, too big, ...)
  flagged    - a borderline classic with dated content: listed for the main session; its default comes from decisions.json
               ("include" or "exclude"), and every flag is printed in SELECTION.md so nothing is silently in or out.
Writes selection.json (ordered selected list), excluded.json, flagged.json.
"""
import json
import os
import re
import sys

LIT_LOCC = ("PA", "PG", "PH", "PJ", "PK", "PL", "PN", "PQ", "PR", "PS", "PT", "PZ")
STORY_SHELVES = {
    "Category: Novels", "Category: Short Stories", "Category: Poetry", "Category: Plays/Films/Dramas",
    "Category: Children & Young Adult Reading", "Category: Science-Fiction & Fantasy",
    "Category: Crime, Thrillers and Mystery", "Category: Adventure", "Category: Humour", "Category: Romance",
    "Category: Mythology, Legends & Folklore", "Category: Essays, Letters & Speeches", "Category: Historical Novels",
    "Category: Classics of Literature",
    "Science Fiction", "Horror", "Detective Fiction", "Gothic Fiction", "Fantasy", "Adventure", "Poetry",
    "Historical Fiction", "Children's Literature", "Children's Picture Books", "Humor", "Fairy Tales",
    "Children's Fiction", "Mystery Fiction", "Crime Fiction", "Western", "Short Stories", "Best Books Ever Listings",
}
REFERENCE_SHELVES = {"Category: Encyclopedias/Dictionaries/Reference"}
REFERENCE_TITLE = re.compile(
    r"\b(dictionary|dictionaries|encyclopa?edia|glossary|lexicon|thesaurus|gazetteer|concordance|index of|"
    r"complete index|catalogue of|catalog of|bibliography|vocabulary|almanac|directory|handbook|manual of|"
    r"grammar of|phrase[- ]?book|word list|cyclopedia|atlas)\b", re.I)
REFERENCE_SUBJ = re.compile(r"\b(Dictionaries|Encyclopedias and dictionaries|Indexes|Concordances|Bibliography|"
                            r"Glossaries|Gazetteers|Catalogs|Statistics|Tables)\b")
PERIODICAL_TITLE = re.compile(
    r"\b(magazine|journal|gazette|review|quarterly|monthly|weekly|annual|punch,? or the london charivari|"
    r"the atlantic|harper's|scribner's|blackwood's|notes and queries|chambers's|the mentor|the nursery,?|"
    r"st\. nicholas|the bay state|the great round world|the american missionary|the irish penny|"
    r"lippincott's|the knickerbocker|the galaxy|the argosy|the girl's own paper|the boy's own paper)\b", re.I)
PERIODICAL_ISSUE = re.compile(r"\b(vol\.?|volume)\s*[ivxlc\d]+.*\b(no\.?|number|issue)\s*[\d]+|\b(no\.|number)\s*\d+,?\s*"
                              r"(january|february|march|april|may|june|july|august|september|october|november|december)", re.I)
GOV_LEGAL = re.compile(r"\b(act of congress|statutes?|constitution of|treaty|report of the|annual report|"
                       r"congressional|senate|house of representatives|code of|bill of rights|declaration of independence|"
                       r"state of the union|inaugural address|executive order|supreme court|federalist)\b", re.I)
GOV_LOCC = ("J", "K")                    # political science and law (JC/JK etc., K)
NONLIT_SHELF_HINT = ("Category: How To ...", "Category: Cooking & Drinking", "Category: Engineering & Technology",
                     "Category: Science - ", "Category: Health & Medicine", "Category: Economics", "Category: Business/Management",
                     "Category: Law & Criminology", "Category: Language & Communication")
DATA_TITLE = re.compile(r"\b(audio|mp3|data set|dataset|spreadsheet|first \d+ (digits|primes)|square root of|"
                        r"the value of pi|human genome|chromosome|numbers?)\b", re.I)

# ToS / Community Guidelines screens: subjects and titles. Hits are excluded with the rule name, or sent to the flag list.
TOS_SUBJ = [
    (re.compile(r"\b(Erotic|Erotica|Pornograph|Sex instruction|Sexual intercourse|Sex customs|Flagellation|Sadism|"
                r"Masochism|Prostitut|Courtesans)\b", re.I), "explicit sexual content"),
    (re.compile(r"\b(Ku Klux Klan|White supremacy|Racism -- |Antisemitism|Jewish question|Eugenics|Race hygiene|"
                r"Nazi|National socialism|Fascism|Propaganda|Lynching|Slavery -- Justification|"
                r"Proslavery|Anti-Catholicism|Nativism)\b", re.I), "hateful or extremist content / propaganda"),
    (re.compile(r"\bCategory: Sexuality & Erotica\b"), "explicit sexual content"),
]
# Known titles, by Gutenberg id, from reading the candidate list (see SELECTION.md for the reasons)
TOS_IDS_FILE = "tos_ids.json"


def norm_title(t):
    t = t.lower()
    t = re.sub(r"[—–\-:;,.]+\s*(complete|the complete|unabridged)\b.*$", "", t)
    t = re.sub(r"\s*[—–\-:;,(]+\s*(vol\.?|volume|book|part|tome)\s+[ivxlc\d]+.*$", "", t)
    # cut subtitles, edition and translation notes: "Alice's Adventures in Wonderland Illustrated by ...", "The Odyssey Rendered ..."
    t = re.split(r"[:;(\[]| \$b | or, | illustrated| translated| rendered| a new translation| with pictures| being | in prose|"
                 r" andrew lang edition| longfellow's translation", t)[0]
    t = re.sub(r"^(the )?(history of|life and adventures of|adventures of|tale of|book of)\s+", "", t.strip())
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    t = re.sub(r"\b(the|a|an|or|and|s)\b", " ", t)
    return " ".join(t.split())[:60]


def volume_marker(t):
    return re.search(r"(vol\.?|volume|part|book|tome)\s+[ivxlc\d]+\b", t, re.I) is not None


def first_author(r):
    return r["authors"][0]["name"] if r["authors"] else ""


STRONG_SHELVES = STORY_SHELVES - {"Category: Essays, Letters & Speeches", "Category: Classics of Literature",
                                   "Best Books Ever Listings", "Category: Mythology, Legends & Folklore"}
FICTION_SUBJ = re.compile(r"(Fiction|Poetry|Poems|Drama|Short stories|Tales|Fables|Fairy tales|Ballads|Epic poetry|"
                          r"Romances|Humorous|Humor|Satire|Comedies|Tragedies|Plays|Juvenile fiction|Nursery rhymes|"
                          r"Sonnets|Verse|Legends|Stories)", re.I)
SCHOLARSHIP_SUBJ = re.compile(r"(History and criticism|Criticism, interpretation|Grammar|Study and teaching|Textbooks|"
                              r"Bibliography|Language and languages|Philology|Etymology|Pronunciation|Versification|"
                              r"Theater -- .*History|Rhetoric|Composition and exercises)", re.I)
COMPILATION = re.compile(r"\bcomplete works of william shakespeare\b|\bcambridge edition\] \[vol|\bentire project gutenberg works\b|"
                         r"\bcomplete project gutenberg works\b|\bproject gutenberg compilation\b", re.I)
HATE_SUBJ = re.compile(r"\b(Ku Klux Klan|White supremacy|Racism|Antisemitism|Jewish question|Eugenics|Race hygiene|"
                       r"Nazi|National socialism|Fascism|Propaganda|Lynching|Slavery -- Justification|Proslavery|"
                       r"Anti-Catholicism|Nativism|Race relations|Racially mixed|Yellow peril)\b", re.I)
SEX_SUBJ = re.compile(r"\b(Erotic|Erotica|Pornograph|Sex instruction|Sexual intercourse|Sex customs|Flagellation|"
                      r"Sadism|Masochism|Prostitut|Courtesans)\b|Category: Sexuality & Erotica", re.I)


def is_lit(r):
    shelves = set(r["shelves"])
    locc = r["locc"]
    subj = " ; ".join(r["subjects"])
    litcls = any(l.startswith(LIT_LOCC) for l in locc)
    if shelves & STRONG_SHELVES:
        return True
    if FICTION_SUBJ.search(subj) and (litcls or any(l.startswith("GR") for l in locc)):
        return True
    if litcls and shelves & {"Category: Essays, Letters & Speeches", "Category: Classics of Literature",
                             "Category: Mythology, Legends & Folklore"} and not SCHOLARSHIP_SUBJ.search(subj):
        return True
    return False


def classify(r, tos_ids):
    title = r["title"]
    shelves = set(r["shelves"])
    subj = " ; ".join(r["subjects"])
    locc = r["locc"]
    allsubj = subj + " ; " + " ; ".join(r["shelves"])
    sid = str(r["id"])
    if sid in tos_ids:
        k = tos_ids[sid]
        return k.get("kind", "tos"), k["why"]
    lit = is_lit(r)
    m = SEX_SUBJ.search(allsubj)
    if m:
        return ("review_sex" if lit else "not_literature"), f"catalogue subject: {m.group(0)}"
    if shelves & REFERENCE_SHELVES or REFERENCE_SUBJ.search(subj) or (REFERENCE_TITLE.search(title) and not shelves & STRONG_SHELVES):
        return "reference", "reference work (dictionary, index, encyclopaedia, handbook, ...)"
    if any(l.startswith("AP") for l in locc) or "Periodicals" in subj or PERIODICAL_ISSUE.search(title) or             re.search(r"\b(magazine|punch,? or the london charivari|household words|astounding stories|weird tales|"
                      r"the strand|blackwood's|chambers's journal|the yellow book|notes and queries)\b", title, re.I):
        return "periodical", "periodical / magazine issue"
    if GOV_LEGAL.search(title) or (locc and all(l.startswith(GOV_LOCC) for l in locc) and not shelves & STRONG_SHELVES):
        return "gov_legal", "government, political or legal document"
    if DATA_TITLE.search(title) and not shelves & STRONG_SHELVES:
        return "data", "audio or data entry"
    if not lit:
        if SCHOLARSHIP_SUBJ.search(subj) and any(l.startswith(LIT_LOCC) for l in locc):
            return "scholarship", "literary scholarship / textbook (about literature, not literature)"
        return "not_literature", "non-fiction outside literature (history, science, religion, philosophy, how-to, ...)"
    m = HATE_SUBJ.search(allsubj)
    if m:
        return "review_hate", f"catalogue subject: {m.group(0)}"
    if COMPILATION.search(title) and not re.search(r"poe(m|tical|try)|ballad|verse|sonnet", title, re.I):
        return "compilation", "collected-works compilation (the single works are listed on their own)"
    return "ok", ""


def main(src, decisions_path, out_dir, target=1500):
    data = json.load(open(src, encoding="utf-8"))
    decisions = json.load(open(decisions_path, encoding="utf-8")) if os.path.exists(decisions_path) else {}
    tos_ids = decisions.get("ids", {})
    max_bytes = decisions.get("max_book_bytes", 3_000_000)
    selected, excluded, flagged = [], [], []
    removed_slots = 0  # L3: books an admin removed keep their place in the 1,500
    seen = {}
    add_scores(data)
    data.sort(key=lambda r: -r["score"])
    for r in data:
        if r["type"] != "Text" or r["lang"] != ["en"]:
            continue
        if not r["rights"].startswith("Public domain in the USA"):
            continue
        if len(selected) + removed_slots >= target:
            break
        if not r["has_txt"]:
            excluded.append({**brief(r), "rule": "no_text", "why": "no plain-text UTF-8 file"})
            continue
        kind, why = classify(r, tos_ids)
        if kind == "removed":
            # L3 (2026-11-30): removed from the Control Room. It keeps its slot: added books come on top of the 1,500
            # and a removal never pulls an unseen book in.
            excluded.append({**brief(r), "rule": "removed", "why": why})
            removed_slots += 1
            continue
        if kind in ("review_sex", "review_hate"):
            excluded.append({**brief(r), "rule": kind, "why": why + " -- NEEDS A HUMAN LOOK (add to decisions.json)"})
            continue
        if kind == "flag":
            d = tos_ids[str(r["id"])]
            flagged.append({**brief(r), "why": why, "default": d.get("default", "include")})
            if d.get("default", "include") != "include":
                continue
        elif kind != "ok":
            excluded.append({**brief(r), "rule": kind, "why": why})
            continue
        if r["txt_size"] > max_bytes and str(r["id"]) not in decisions.get("big_ok", []) and                 not (r["txt_size"] <= decisions.get("hard_max_bytes", 4_000_000) and r["score"] >= decisions.get("big_min_downloads", 10**9)):
            excluded.append({**brief(r), "rule": "too_big", "why": f"text is {r['txt_size'] / 1e6:.1f} MB (cap {max_bytes / 1e6:.1f} MB)"})
            continue
        key = (norm_title(r["title"]), first_author(r))
        if key in seen and not volume_marker(r["title"]):
            excluded.append({**brief(r), "rule": "duplicate", "why": f"another edition is already in (#{seen[key]})"})
            continue
        if key in seen and volume_marker(r["title"]) and not volume_marker(next(x for x in selected if x["id"] == seen[key])["title"]):
            excluded.append({**brief(r), "rule": "duplicate", "why": f"a complete edition is already in (#{seen[key]})"})
            continue
        seen.setdefault(key, r["id"])
        selected.append({**brief(r), "shelf": decisions.get("shelf_override", {}).get(str(r["id"]), ""),
                         "subjects": r["subjects"], "shelves": r["shelves"], "locc": r["locc"],
                         "authors": r["authors"]})
    # L3 (2026-11-30): books added by Gutenberg number, on top of the walk's selection, with the walk's own rules
    # (checked by the gutenberg-library session). A refusal is never silent: it's in add_refused.json and SELECTION.md.
    add_refused = []
    by_id = {r["id"]: r for r in data}
    chosen = {b["id"] for b in selected}
    for raw_id in decisions.get("add", []):
        i = int(raw_id)
        r = by_id.get(i)

        def refuse(why):
            add_refused.append({"id": i, "title": r["title"] if r else "", "why": why})
            base = brief(r) if r else {"id": i, "title": "", "author": "", "downloads": 0, "score": 0, "size": 0}
            excluded.append({**base, "rule": "add_refused", "why": why})

        if r is None:
            refuse("not in the catalogue snapshot: needs an Update catalogue run")
            continue
        if i in chosen:
            continue  # already in the library
        if r["type"] != "Text" or r["lang"] != ["en"]:
            refuse("not an English text")
            continue
        if not r["rights"].startswith("Public domain in the USA"):
            refuse("not public domain in the USA")
            continue
        if not r["has_txt"]:
            refuse("no plain-text UTF-8 file")
            continue
        kind, why = classify(r, tos_ids)
        if kind == "flag":
            if tos_ids[str(i)].get("default", "include") != "include":
                refuse(f"flagged and left out: {why}")
                continue
        elif kind != "ok":
            refuse(f"{kind}: {why}" if why else kind)
            continue
        if r["txt_size"] > decisions.get("hard_max_bytes", 4_000_000) and str(i) not in decisions.get("big_ok", []):
            refuse(f"text is {r['txt_size'] / 1e6:.1f} MB (hard cap {decisions.get('hard_max_bytes', 4_000_000) / 1e6:.1f} MB)")
            continue
        key = (norm_title(r["title"]), first_author(r))
        if key in seen:
            refuse(f"another edition is already in (#{seen[key]})")
            continue
        seen[key] = r["id"]
        chosen.add(i)
        selected.append({**brief(r), "shelf": decisions.get("shelf_override", {}).get(str(r["id"]), ""),
                         "subjects": r["subjects"], "shelves": r["shelves"], "locc": r["locc"],
                         "authors": r["authors"], "added": True})
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "add_refused.json"), "w", encoding="utf-8") as fh:
        json.dump(add_refused, fh, ensure_ascii=False, indent=0)
    for name, obj in (("selection.json", selected), ("excluded.json", excluded), ("flagged.json", flagged)):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=0)
    tot = sum(x["size"] for x in selected)
    print(f"selected {len(selected)} ({tot / 1e6:.0f} MB raw), excluded {len(excluded)}, flagged {len(flagged)}")


def brief(r):
    return {"id": r["id"], "title": r["title"], "author": first_author(r), "downloads": r["downloads"], "score": r["score"],
            "size": r["txt_size"]}


def add_scores(data, half=10):
    """score = 30-day downloads minus the larger of the medians of the 10 ebook numbers below and the 10 above. Whole blocks of consecutive ids get
    the same bot traffic (78000-78134 had about 24,400 downloads each in Nov 2026) and new releases get a first-month bump;
    subtracting the neighbourhood's median leaves the interest in the book itself. Old books barely move (median ~400)."""
    import bisect
    import statistics
    by = sorted(data, key=lambda r: r["id"])
    vals = [r["downloads"] for r in by]
    for k, r in enumerate(by):
        left, right = vals[max(0, k - half):k], vals[k + 1:k + 1 + half]
        r["baseline"] = max(statistics.median(left) if left else 0, statistics.median(right) if right else 0)
        r["score"] = max(0, r["downloads"] - int(r["baseline"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1500)
