"""Turn the harvested Gutenberg plain-text files into the hosted Library: page chunks + catalog.json.

Usage: python -I process_books.py <selection.json> <texts_dir> <site_dir> [--only ID,ID]

For each selected book:
  1. Keep only the text between the "*** START OF ..." and "*** END OF ..." markers, then drop every line that still mentions
     Project Gutenberg (credits, "End of the Project Gutenberg EBook of ..."). That removes the licence and all references to
     Project Gutenberg, which is how the PG licence lets a public-domain text be redistributed without the trademark.
  2. Normalise: LF line ends, no tabs or control characters, [Illustration] notes removed, prose paragraphs unwrapped into one
     line each, verse / lists / letters keep their line breaks (dedented), "<" and ">" made harmless for TMP rich text,
     _italics_ turned into <i>...</i> per page.
  3. Paginate for a TMP book page (about 1,300 x 900 px at 28-30 px): at most PAGE_CHARS characters and PAGE_LINES visual lines
     (CPL characters per line, a blank line between paragraphs). Chapter headings start a new page and go into the contents.
  4. Write PAGES_PER_CHUNK pages per file: site/b/<id>/<chunk>.txt (about 100-200 KB). The reader works out the chunk of
     page p as p / PAGES_PER_CHUNK, so no per-book table is needed in-world.

Chunk file format (UTF-8, records separated by form feed \\f):
  record 0  = header:  "HOLB1\\t<id>\\t<chunk>\\t<firstPage>\\t<pagesInChunk>\\t<totalPages>\\t<tocCount>\\n"
              then tocCount lines "<page>\\t<label>\\n" (the whole book's contents, in every chunk)
  record 1..n = the pages' text (TMP rich text: only <i>, </i>, <b>, </b>)
"""
import json
import math
import os
import re
import sys
import unicodedata

PAGES_PER_CHUNK = 80
PAGE_CHARS = 1900
PAGE_LINES = 26
CPL = 78
TOC_MAX = 150
TOC_LABEL = 46

START_RX = re.compile(r"^\*{3}\s*START OF (THE|THIS) PROJECT GUTENBERG E-?BOOK.*$", re.I | re.M)
END_RX = re.compile(r"^\*{3}\s*END OF (THE|THIS) PROJECT GUTENBERG E-?BOOK.*$", re.I | re.M)
PG_RX = re.compile(r"gutenberg|pgdp\w*\.\w+|pglaf|distributed proofread", re.I)
# paragraphs that are PG-era file notes rather than the book (dropped whole, anywhere): ebook numbers, "next e-book",
# the "click on the file numbers" editions lists, "Credits: this e-text ..." lines
#   ("PG" is case-sensitive: lower-case "{pg 17}" / "[pg]" are errata page refs and an editor's siglum inside verse)
NOTE_RX = re.compile(r"\bPG\b|(?i:\be-?books?\b|\bfile ?numbers\b|^credits:)")
NOTE_HEAD_RX = re.compile(r"^(original )?transcriber.s notes?[.:]?$", re.I)
NUMLIST_RX = re.compile(r"^\d{3,6}\s")
CREDIT_RX = re.compile(r"^(produced by|e-?text prepared by|etext prepared by|prepared by|transcribed (from|by)|this (e-?text|e-?book) (was|is)|"
                       r"updated editions|html version by|scanned by|proofread by|created by|converted by)", re.I)
ILLUS_RX = re.compile(r"\[\s*(illustration|image|picture|frontispiece)[^\]]*\]", re.I | re.S)
HEAD_RX = re.compile(r"^(chapter|book|part|act|scene|stave|canto|letter|volume|section|prologue|epilogue|preface|introduction|"
                     r"fytte|fit|story|tale|adventure|song|chap\.)\b[\s\w.,:;'\-—’]*$", re.I)
ROMAN_RX = re.compile(r"^(?=[IVXLC])[IVXLC]{1,7}\.?$|^\d{1,3}\.?$")
DIGIT_TITLE_RX = re.compile(r"^\d{1,3}\.\s+[A-Z‘“\"'][^.!?]{0,60}\.?$")
ROMAN_TITLE_RX = re.compile(r"^(?=[IVXLC])[IVXLC]{1,7}\.\s+[A-Z‘“\"'].{0,60}$")


GLYPH_SWAP = {"❦": "*", "❧": "*", "☙": "*", "‣": "•", "・": "·", "✠": "+",
              "☞": "→", "☜": "←", "⁂": "* * *", "∴": "…"}


def clean_body(raw):
    t = raw.replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    m = END_RX.search(t)
    if m:
        t = t[:m.start()]
    starts = list(START_RX.finditer(t))      # some files repeat the header block and the START line: take the last
    if starts:
        t = t[starts[-1].end():]
    # drop illustration captions, but keep a chapter heading printed inside one ("[Illustration: ...\n\nChapter I.]")
    t = ILLUS_RX.sub(lambda m: "\n\n".join(l.strip() for l in m.group(0)[1:-1].split("\n")[1:]
                                           if HEAD_RX.match(l.strip())), t)
    t = t.replace("\t", "    ").replace("\f", "\n")
    t = "".join(ch for ch in t if ch == "\n" or unicodedata.category(ch)[0] != "C" or ch in "­")
    t = t.replace("­", "")
    t = t.replace("<", "‹").replace(">", "›")
    for a, b in GLYPH_SWAP.items():           # decorative marks the world's font (LiberationSans) lacks
        t = t.replace(a, b)
    lines = [l.rstrip() for l in t.split("\n")]
    dropped = 0
    raw_paras = split_paras("\n".join(lines))
    paras = []
    n = len(raw_paras)
    prev_note = False
    for i, p in enumerate(raw_paras):
        joined = " ".join(l.strip() for l in p)
        pg = any(PG_RX.search(l) for l in p)
        # a PG mention near either end of the book is a credit/licence paragraph: drop all of it (a dropped first line
        # would otherwise leave its continuation behind); in the body, drop only the lines that mention PG
        if pg and (i < 12 or i >= n - 12) or NOTE_RX.search(joined) or (prev_note and all(NUMLIST_RX.match(l.strip()) for l in p)):
            dropped += len(p)
            if paras and len(paras[-1]) == 1 and NOTE_HEAD_RX.match(paras[-1][0].strip()):
                dropped += 1
                paras.pop()
            prev_note = True
            continue
        prev_note = False
        if pg:
            keep = [l for l in p if not PG_RX.search(l)]
            dropped += len(p) - len(keep)
            if not keep:
                continue
            p = keep
        paras.append(p)
    # credit paragraphs at the very top (Produced by ...), before the book proper
    k = 0
    while k < min(len(paras), 6) and CREDIT_RX.match(paras[k][0].strip() if paras[k] else ""):
        k += 1
        dropped += 1
    return paras[k:], dropped


def split_paras(t):
    paras, cur = [], []
    for l in t.split("\n"):
        if l.strip() == "":
            if cur:
                paras.append(cur)
                cur = []
        else:
            cur.append(l)
    if cur:
        paras.append(cur)
    return paras


def render_para(lines):
    """One paragraph as text: prose unwrapped, verse kept line by line (dedented). Returns (text, is_verse)."""
    if len(lines) == 1:
        return " ".join(lines[0].split()), False
    lens = sorted(len(l.strip()) for l in lines[:-1])
    med = lens[len(lens) // 2]
    indents = [len(l) - len(l.lstrip()) for l in lines]
    varied_indent = len(set(indents)) > 1 and max(indents) - min(indents) >= 2
    if med < 52 or (varied_indent and med < 62):
        base = min(indents)
        kept = []
        for l in lines:
            ind = min(len(l) - len(l.lstrip()) - base, 8)
            kept.append(" " * ind + " ".join(l.split()))
        return "\n".join(kept), True
    return " ".join(" ".join(l.split()) for l in lines), False


def vlines(text):
    return sum(max(1, math.ceil(len(s) / CPL)) for s in text.split("\n"))


def is_heading(text):
    if text.count("\n") == 1:          # "CHAPTER I." over "Down the Rabbit-Hole"
        a, b = text.split("\n")
        return len(b.strip()) <= 60 and is_heading(a)
    if "\n" in text or len(text) > 70:
        return False
    s = text.strip().strip("_").strip().replace(" ", "")
    return bool(HEAD_RX.match(s) or ROMAN_RX.match(s) or ROMAN_TITLE_RX.match(s) or DIGIT_TITLE_RX.match(s))


def title_case(h):
    if not h.isupper():
        return h
    return " ".join(w if re.fullmatch(r"[IVXLC]+[.:]?", w) else w.capitalize() for w in h.split())


def nice_label(head, nxt):
    if "\n" in head:
        head, nxt = head.split("\n")[0], head.split("\n")[1].strip()
    h = title_case(head.strip().strip("_").strip().replace(" ", ""))
    if nxt and "\n" not in nxt and len(nxt) <= 60 and not is_heading(nxt) and len(nxt) > 1 and not nxt.endswith((".", ",", ";")) \
            or (nxt and len(nxt) <= 40 and nxt.isupper()):
        n = nxt.strip().strip("_").strip()
        n = title_case(n)
        h = f"{h.rstrip('.')}. {n}" if not h.endswith(":") else f"{h} {n}"
    h = re.sub(r"\s+", " ", h)
    return h[:TOC_LABEL].rstrip() + ("…" if len(h) > TOC_LABEL else "")


def split_long(text, room_chars, room_lines):
    """Split a paragraph so the first part fits (chars, visual lines). Returns (head, tail) or (None, text)."""
    limit = min(room_chars, room_lines * CPL - 4)
    if limit < 120:
        return None, text
    if "\n" in text:  # verse: split between lines
        acc, used_c, used_l = [], 0, 0
        for ln in text.split("\n"):
            c, v = len(ln) + 1, max(1, math.ceil(len(ln) / CPL))
            if used_c + c > room_chars or used_l + v > room_lines:
                break
            acc.append(ln)
            used_c += c
            used_l += v
        if not acc:
            return None, text
        return "\n".join(acc), text[len("\n".join(acc)) + 1:]
    cut = -1
    window = text[:limit]
    for rx in (r"[.!?][”’\"')\]]*\s", r"[;:]\s", r",\s", r"\s"):
        ms = list(re.finditer(rx, window))
        if ms and ms[-1].end() > limit * 0.4:
            cut = ms[-1].end()
            break
    if cut < 0:
        cut = limit
    return text[:cut].rstrip(), text[cut:].lstrip()


ITAL_RX = re.compile(r"(?<![\w_])_(?=\S)([^_\n]{1,400}?)(?<=\S)_(?![\w_])")


def finish_page(parts):
    t = "\n\n".join(parts)
    t = ITAL_RX.sub(r"<i>\1</i>", t)
    return t


def norm(s):
    s = unicodedata.normalize("NFKD", s.replace("<b>", "").replace("</b>", "").replace("_", " "))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", s).split())


NUM_PREFIX = re.compile(r"^((chapter|chap\.|book|part|story|no\.)\s+)?([ivxlc]+|\d{1,3})(\.|:|\s)\s*", re.I)


def contents_fallback(items):
    """Index -> label for headings found through the book's printed contents list, or {} if that doesn't work out."""
    lim = min(len(items), max(40, len(items) // 6))
    ci = next((i for i in range(lim) if re.fullmatch(r"(table of )?contents[.:]?", norm(items[i]))), None)
    if ci is None:
        return {}
    entries, where = [], []
    j = ci + 1
    while j < len(items) and len(entries) < 300:
        lines = items[j].split("\n")
        if any(len(l) > 90 for l in lines):
            break
        for l in lines:
            e = re.sub(r"[\s.… ]*\b(page\s*)?\d{1,4}\s*$", "", l.replace("_", "").replace(" ", " ").strip()).strip(" .")
            if len(e) >= 3 and not re.fullmatch(r"(page|chapter|chap|part|book)s?\.?", e, re.I):
                entries.append(e)
                where.append(j)
        j += 1
    if len(entries) < 3:
        return {}
    pos = j
    # the short paragraphs after the list often run on into the first story's own heading: the list ends where it repeats
    k0 = norm(NUM_PREFIX.sub("", entries[0])) or norm(entries[0])
    for m in range(1, len(entries)):
        if (norm(NUM_PREFIX.sub("", entries[m])) or norm(entries[m])) == k0 and where[m] > where[0]:
            pos = where[m]
            entries = entries[:m]
            break
    found = {}
    for e in entries:
        key = norm(NUM_PREFIX.sub("", e)) or norm(e)
        if len(key) < 3:
            continue
        for k in range(pos, len(items)):
            t = items[k]
            if len(t) > 110 or t.count("\n") > 2:
                continue
            nt = norm(t)
            if nt == key or (nt.endswith(key) and len(nt) - len(key) <= 14):
                found[k] = (title_case(e)[:TOC_LABEL].rstrip() + ("…" if len(e) > TOC_LABEL else ""))
                pos = k + 1
                break
    return found if len(found) >= max(3, len(entries) // 3) else {}


def paginate(paras):
    items = []
    for p in paras:
        text, verse = render_para(p)
        if text:
            items.append(text)
    # headings that start a real section (enough text before the next heading): skip printed contents lists
    head_idx = [i for i, t in enumerate(items) if is_heading(t)]
    real = set()
    for n, i in enumerate(head_idx):
        nxt = head_idx[n + 1] if n + 1 < len(head_idx) else len(items)
        body = sum(len(items[j]) for j in range(i + 1, nxt))
        if body >= 800:
            real.add(i)
    labels = {}
    if len(real) < 3:                       # no chapter headings: use the book's own printed contents, if it has one
        labels = contents_fallback(items)
        if labels:
            real = set(labels)
    pages, toc = [], []
    cur, cur_c, cur_l = [], 0, 0

    def flush():
        nonlocal cur, cur_c, cur_l
        if cur:
            pages.append(finish_page(cur))
        cur, cur_c, cur_l = [], 0, 0

    i = 0
    act = ""
    while i < len(items):
        t = items[i]
        if i not in real and is_heading(t) and re.match(r"\s*act\b", t, re.I):
            act = title_case(t.split("\n")[0].strip().strip("_").strip().rstrip("."))[:12]
        if i in real:
            if cur_c >= 250:
                flush()
            if len(toc) < TOC_MAX:
                label = labels[i] if i in labels else nice_label(t, items[i + 1] if i + 1 < len(items) else "")
                if re.match(r"\s*act\b", t, re.I):
                    act = title_case(t.split("\n")[0].strip().strip("_").strip().rstrip("."))[:12]
                elif act and re.match(r"scene\b", label, re.I):
                    label = (act + ", " + title_case(label))[:TOC_LABEL]
                toc.append((len(pages), label))
            if is_heading(t) or (i in labels and len(t) <= 100):
                t = "\n".join("<b>" + x.strip().strip("_").strip() + "</b>" for x in t.split("\n"))
            real.discard(i)
            items[i] = t
        c, v = len(t) + (2 if cur else 0), vlines(t) + (1 if cur else 0)
        if cur_c + c <= PAGE_CHARS and cur_l + v <= PAGE_LINES:
            cur.append(t)
            cur_c += c
            cur_l += v
            i += 1
            continue
        room_c, room_l = PAGE_CHARS - cur_c - 2, PAGE_LINES - cur_l - 1
        head, tail = split_long(t, room_c, room_l) if (cur_c < PAGE_CHARS * 0.75 and t[:3] != "<b>") else (None, t)
        if head:
            cur.append(head)
            items[i] = tail
            flush()
            continue
        if cur:
            flush()
            continue
        # an empty page and it still doesn't fit: force-split
        head, tail = split_long(t, PAGE_CHARS, PAGE_LINES)
        if head is None:
            head, tail = t[:PAGE_CHARS], t[PAGE_CHARS:]
        cur.append(head)
        flush()
        items[i] = tail
        if not tail.strip():
            i += 1
    flush()
    return pages, toc


SHELF_ORDER = [
    ("Poetry", lambda s, sub, lc: "Category: Poetry" in s or "Poetry" in s or re.search(r"\bPoetry\b|\bPoems\b|Ballads|Sonnets", sub)),
    ("Plays", lambda s, sub, lc: "Category: Plays/Films/Dramas" in s or re.search(r"\bDrama\b|Comedies|Tragedies|Plays\b", sub)),
    ("Children's", lambda s, sub, lc: "Category: Children & Young Adult Reading" in s or "Children's Literature" in s
     or "Children's Picture Books" in s or any(l.startswith("PZ") for l in lc)),
    ("Fairy Tales & Myths", lambda s, sub, lc: "Category: Mythology, Legends & Folklore" in s or re.search(r"Fairy tales|Folklore|Mythology|Legends", sub)),
    ("Horror & Ghosts", lambda s, sub, lc: "Horror" in s or "Gothic Fiction" in s or re.search(r"Horror|Ghost stories|Gothic", sub)),
    ("Sci-Fi & Fantasy", lambda s, sub, lc: "Category: Science-Fiction & Fantasy" in s or "Science Fiction" in s or "Fantasy" in s
     or re.search(r"Science fiction|Fantasy", sub)),
    ("Mystery & Crime", lambda s, sub, lc: "Category: Crime, Thrillers and Mystery" in s or "Detective Fiction" in s
     or re.search(r"Detective|Mystery|Crime", sub)),
    ("Adventure", lambda s, sub, lc: "Category: Adventure" in s or "Adventure" in s or re.search(r"Adventure|Sea stories|Western", sub)),
    ("Humour", lambda s, sub, lc: "Category: Humour" in s or "Humor" in s or re.search(r"Humor|Satire|Humorous", sub)),
    ("Romance", lambda s, sub, lc: "Category: Romance" in s or re.search(r"Love stories|Romance", sub)),
    ("Short Stories", lambda s, sub, lc: "Category: Short Stories" in s or "Short stories" in sub),
    ("Essays & Letters", lambda s, sub, lc: "Category: Essays, Letters & Speeches" in s),
    ("Ancient Classics", lambda s, sub, lc: any(l.startswith("PA") for l in lc)),
    ("Novels", lambda s, sub, lc: True),
]
SHELVES = [n for n, _ in SHELF_ORDER] + ["Non-fiction"]      # Non-fiction: only the curated list (decisions shelf_override)


def shelf_of(b):
    if b.get("shelf"):
        return b["shelf"]
    s = set(b["shelves"])
    sub = " ; ".join(b["subjects"])
    for n, f in SHELF_ORDER:
        if f(s, sub, b["locc"]):
            return n
    return "Novels"


def nice_author(b):
    if not b["authors"]:
        return "Anonymous"
    names = []
    for a in b["authors"][:2]:
        n = re.sub(r"\s*\([^)]*\)", "", a["name"]).strip()
        parts = [p.strip() for p in n.split(",") if p.strip()]
        if n in ("Anonymous", "Various", "Unknown"):
            names.append(n)
            continue
        if len(parts) >= 2 and parts[1][:1].isupper() and " of " not in parts[1] and not parts[1].startswith(("Emperor", "King", "Queen", "Saint", "Sir", "Baron", "Lord", "Earl", "graf")):
            nm = parts[1] + " " + parts[0]
            if any(p in ("Jr.", "Sr.") for p in parts[2:]):
                nm += " Jr."
        elif len(parts) >= 2 and parts[1][:1].islower() and not parts[1].startswith(("of ", "active", "graf", "fl.")):
            nm = parts[0] + " " + parts[1]
        else:
            nm = parts[0]
        names.append(nm)
    return " & ".join(names)


def nice_title(t):
    t = t.replace(" : $b ", ": ").replace(" $b ", ": ").replace("$b", "")
    t = re.sub(r"\s*[—–-]+\s*Complete\s*$|,\s*Complete\s*$", "", t)
    t = " ".join(t.split())
    if len(t) > 90:
        cut = re.split(r"(?<=\w)[:;]\s| Being | With | Or,? ", t)[0]
        t = cut if 8 <= len(cut) <= 90 else t[:88].rstrip() + "…"
    return t


def ascii_key(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return " ".join(s.split())


def main(sel_path, texts_dir, site_dir, only=None):
    sel = json.load(open(sel_path, encoding="utf-8"))
    os.makedirs(os.path.join(site_dir, "b"), exist_ok=True)
    catalog, report = [], []
    total = 0
    for rank, b in enumerate(sel):
        if only and b["id"] not in only:
            continue
        src = os.path.join(texts_dir, f"{b['id']}.txt")
        if not os.path.exists(src):
            report.append({"id": b["id"], "error": "missing text"})
            continue
        raw = open(src, encoding="utf-8", errors="replace").read()
        paras, dropped = clean_body(raw)
        pages, toc = paginate(paras)
        if len(pages) < 2:
            report.append({"id": b["id"], "error": f"only {len(pages)} pages"})
            continue
        chunks = math.ceil(len(pages) / PAGES_PER_CHUNK)
        bdir = os.path.join(site_dir, "b", str(b["id"]))
        os.makedirs(bdir, exist_ok=True)
        toc_txt = "".join(f"{p}\t{l}\n" for p, l in toc)
        sizes = []
        for c in range(chunks):
            first = c * PAGES_PER_CHUNK
            part = pages[first:first + PAGES_PER_CHUNK]
            head = f"HOLB1\t{b['id']}\t{c}\t{first}\t{len(part)}\t{len(pages)}\t{len(toc)}\n" + toc_txt
            data = ("\f".join([head] + part)).encode("utf-8")
            with open(os.path.join(bdir, f"{c}.txt"), "wb") as fh:
                fh.write(data)
            sizes.append(len(data))
        total += sum(sizes)
        # stale chunk files from an earlier run
        for f in os.listdir(bdir):
            if f.endswith(".txt") and int(f[:-4]) >= chunks:
                os.remove(os.path.join(bdir, f))
        title, author = nice_title(b["title"]), nice_author(b)
        catalog.append({
            "id": b["id"], "t": title, "a": author, "l": "en", "s": shelf_of(b),
            "sub": [re.sub(r"\s*--.*$", "", s) for s in b["subjects"][:3]],
            "p": len(pages), "c": chunks, "dl": b["downloads"], "r": rank + 1,
        })
        report.append({"id": b["id"], "pages": len(pages), "chunks": chunks, "bytes": sum(sizes), "max_chunk": max(sizes),
                       "toc": len(toc), "pg_lines_dropped": dropped,
                       "avg_page": round(sum(len(p) for p in pages) / len(pages))})
    cat = {"version": 1, "pagesPerChunk": PAGES_PER_CHUNK, "shelves": SHELVES, "count": len(catalog), "books": catalog}
    with open(os.path.join(site_dir, "catalog.json"), "w", encoding="utf-8") as fh:
        json.dump(cat, fh, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(site_dir, "..", "process_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=0)
    print(f"{len(catalog)} books, {sum(c['c'] for c in catalog)} chunk files, {total / 1e6:.1f} MB of chunks")


if __name__ == "__main__":
    only = None
    if "--only" in sys.argv:
        only = {int(x) for x in sys.argv[sys.argv.index("--only") + 1].split(",")}
    main(sys.argv[1], sys.argv[2], sys.argv[3], only)
