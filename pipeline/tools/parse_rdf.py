"""Stream the Project Gutenberg RDF offline catalog (rdf-files.tar.bz2) into one compact JSON list.

Usage: python -I parse_rdf.py <rdf-files.tar.bz2> <out.json>
Keeps, per ebook: id, type, title, authors (name, birth, death), language(s), subjects, LoCC, bookshelves,
downloads (last 30 days), rights, and whether a plain-text UTF-8 file exists.
"""
import json
import sys
import tarfile
import xml.etree.ElementTree as ET

NS = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "dcterms": "http://purl.org/dc/terms/",
    "pgterms": "http://www.gutenberg.org/2009/pgterms/",
    "dcam": "http://purl.org/dc/dcam/",
}
R = "{%s}" % NS["rdf"]


def txt(el):
    return (el.text or "").strip() if el is not None else ""


def parse(data):
    root = ET.fromstring(data)
    eb = root.find("pgterms:ebook", NS)
    if eb is None:
        return None
    about = eb.get(R + "about", "")
    try:
        bid = int(about.rsplit("/", 1)[-1])
    except ValueError:
        return None
    rec = {"id": bid}
    rec["title"] = " ".join(txt(eb.find("dcterms:title", NS)).split())
    rec["alt"] = [" ".join(txt(a).split()) for a in eb.findall("dcterms:alternative", NS)]
    rec["type"] = ""
    t = eb.find("dcterms:type/rdf:Description/rdf:value", NS)
    rec["type"] = txt(t)
    rec["lang"] = [txt(v) for v in eb.findall("dcterms:language/rdf:Description/rdf:value", NS)]
    rec["downloads"] = int(txt(eb.find("pgterms:downloads", NS)) or 0)
    rec["rights"] = txt(eb.find("dcterms:rights", NS))
    rec["issued"] = txt(eb.find("dcterms:issued", NS))
    authors = []
    for role in ("dcterms:creator",):
        for ag in eb.findall(role + "/pgterms:agent", NS):
            authors.append({
                "name": txt(ag.find("pgterms:name", NS)),
                "birth": txt(ag.find("pgterms:birthdate", NS)),
                "death": txt(ag.find("pgterms:deathdate", NS)),
            })
    rec["authors"] = authors
    subj, locc = [], []
    for d in eb.findall("dcterms:subject/rdf:Description", NS):
        mem = d.find("dcam:memberOf", NS)
        kind = mem.get(R + "resource", "").rsplit("/", 1)[-1] if mem is not None else ""
        v = txt(d.find("rdf:value", NS))
        (locc if kind == "LCC" else subj).append(v)
    rec["subjects"] = subj
    rec["locc"] = locc
    rec["shelves"] = [txt(v) for v in eb.findall("pgterms:bookshelf/rdf:Description/rdf:value", NS)]
    has_txt, size = False, 0
    for f in eb.findall("dcterms:hasFormat/pgterms:file", NS):
        for fmt in f.findall("dcterms:format/rdf:Description/rdf:value", NS):
            v = txt(fmt)
            if v.startswith("text/plain") and "utf-8" in v.lower():
                has_txt = True
                try:
                    size = max(size, int(txt(f.find("dcterms:extent", NS)) or 0))
                except ValueError:
                    pass
    rec["has_txt"] = has_txt
    rec["txt_size"] = size
    return rec


def main(src, dst):
    out = []
    with tarfile.open(src, "r:bz2") as tf:
        for m in tf:
            if not m.isfile() or not m.name.endswith(".rdf"):
                continue
            data = tf.extractfile(m).read()
            try:
                r = parse(data)
            except ET.ParseError:
                continue
            if r:
                out.append(r)
    out.sort(key=lambda r: -r["downloads"])
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    print(f"{len(out)} records -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
