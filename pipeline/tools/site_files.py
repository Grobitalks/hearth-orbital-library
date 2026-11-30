"""Write the site's static files next to the chunks: README.md, index.html, .nojekyll.

Usage: python -I site_files.py <site_dir>
Generic text only: no personal details, no world-specific links.
"""
import html
import json
import os
import sys


def main(site):
    cat = json.load(open(os.path.join(site, "catalog.json"), encoding="utf-8"))
    n = cat["count"]
    chunks = sum(b["c"] for b in cat["books"])
    readme = f"""# Hearth Orbital Library

A reading copy of {n:,} public-domain books, split into small plain-text page files so that a VRChat world can load and
show them with VRChat's string loader. It's a non-commercial project.

## Where the texts come from

The texts come from [Project Gutenberg](https://www.gutenberg.org/), the free library of public-domain e-books, and we're
grateful to its volunteers. Each book was downloaded once through Project Gutenberg's own mirror. The Project Gutenberg header,
footer and licence, and every other mention of Project Gutenberg, were removed from the text files, as the Project Gutenberg
licence asks when texts are redistributed in a changed form. So these files are **not Project Gutenberg eBooks**, and they are
not endorsed by Project Gutenberg. To read the originals, or for e-book formats, visit gutenberg.org.

All the texts are in the **public domain in the United States**. Copyright laws differ between countries; if you are
outside the United States, check your local laws before you use these texts.

## Layout

- `catalog.json`: the list of books: `id` (the Project Gutenberg number), `t` title, `a` author, `l` language, `s` shelf,
  `sub` subjects, `p` pages, `c` chunk files, `r` popularity rank.
- `b/<id>/<n>.txt`: chunk `n` of book `id`, UTF-8. Records are separated by a form feed (`\\f`). Record 0 is a header:
  `HOLB1 <id> <chunk> <firstPage> <pagesInChunk> <totalPages> <contentsCount>` (tab-separated), followed by the contents
  lines (`<page>\\t<label>`). Each later record is one page, about 1,500 to 1,900 characters, in TextMesh Pro rich text (only
  `<i>` and `<b>`). There are {cat['pagesPerChunk']} pages in a chunk, so page `p` is in chunk `p / {cat['pagesPerChunk']}`.

{n:,} books, {chunks:,} chunk files.
"""
    open(os.path.join(site, "README.md"), "w", encoding="utf-8", newline="\r\n").write(readme)  # CRLF pinned: the live bytes, on any OS
    open(os.path.join(site, ".nojekyll"), "w").write("")
    shelves = {}
    for b in cat["books"]:
        shelves[b["s"]] = shelves.get(b["s"], 0) + 1
    rows = "".join(f"<li>{html.escape(s)}: {c}</li>" for s, c in sorted(shelves.items(), key=lambda x: -x[1]))
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hearth Orbital Library</title>
<style>body{{font:16px/1.55 Georgia,serif;max-width:40em;margin:2em auto;padding:0 16px;color:#2b2622;background:#faf6ee}}
h1{{font-weight:normal}}code{{font-size:.9em}}</style></head>
<body><h1>Hearth Orbital Library</h1>
<p>{n:,} public-domain stories, split into page files for reading inside a VRChat world. Non-commercial.</p>
<p>The texts come from <a href="https://www.gutenberg.org/">Project Gutenberg</a>, with thanks to its volunteers. The Project
Gutenberg header, footer and licence were removed from these files, so they are not Project Gutenberg eBooks. All of them are
in the public domain in the United States; check your local laws if you are elsewhere.</p>
<p>The book list is in <a href="catalog.json"><code>catalog.json</code></a>; the pages are in <code>b/&lt;id&gt;/&lt;n&gt;.txt</code>.</p>
<h2>Shelves</h2><ul>{rows}</ul>
</body></html>
"""
    open(os.path.join(site, "index.html"), "w", encoding="utf-8", newline="\r\n").write(page)
    print("site files written:", n, "books,", chunks, "chunks")


if __name__ == "__main__":
    main(sys.argv[1])
