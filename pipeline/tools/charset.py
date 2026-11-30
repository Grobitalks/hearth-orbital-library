"""Count the non-ASCII characters the hosted pages use (for the world's TMP font / fallback decision).

Usage: python -I charset.py <site_dir> <out.md> [font.ttf ...]
With font files given, also lists which characters none of them has.
"""
import collections
import os
import sys
import unicodedata


def cmap(path):
    """Code points in a TrueType font's Unicode cmap (formats 4 and 12), without fontTools."""
    import struct
    d = open(path, "rb").read()
    num = struct.unpack(">H", d[4:6])[0]
    off = None
    for i in range(num):
        tag, _, o, _ = struct.unpack(">4sIII", d[12 + 16 * i: 28 + 16 * i])
        if tag == b"cmap":
            off = o
    cps = set()
    n = struct.unpack(">H", d[off + 2: off + 4])[0]
    for i in range(n):
        pid, eid, so = struct.unpack(">HHI", d[off + 4 + 8 * i: off + 12 + 8 * i])
        t = off + so
        fmt = struct.unpack(">H", d[t: t + 2])[0]
        if fmt == 4:
            segx2 = struct.unpack(">H", d[t + 6: t + 8])[0]
            seg = segx2 // 2
            ends = struct.unpack(f">{seg}H", d[t + 14: t + 14 + segx2])
            starts = struct.unpack(f">{seg}H", d[t + 16 + segx2: t + 16 + 2 * segx2])
            deltas = struct.unpack(f">{seg}h", d[t + 16 + 2 * segx2: t + 16 + 3 * segx2])
            ro_at = t + 16 + 3 * segx2
            ros = struct.unpack(f">{seg}H", d[ro_at: ro_at + segx2])
            for k in range(seg):
                for c in range(starts[k], ends[k] + 1):
                    if c == 0xFFFF:
                        continue
                    if ros[k] == 0:
                        g = (c + deltas[k]) & 0xFFFF
                    else:
                        gi = ro_at + 2 * k + ros[k] + 2 * (c - starts[k])
                        g = struct.unpack(">H", d[gi: gi + 2])[0]
                        g = (g + deltas[k]) & 0xFFFF if g else 0
                    if g:
                        cps.add(c)
        elif fmt == 12:
            ng = struct.unpack(">I", d[t + 12: t + 16])[0]
            for k in range(ng):
                a, b, _ = struct.unpack(">III", d[t + 16 + 12 * k: t + 28 + 12 * k])
                cps.update(range(a, b + 1))
    return cps


def main(site, out, fonts):
    cnt = collections.Counter()
    books = collections.defaultdict(set)
    for root, _, files in os.walk(os.path.join(site, "b")):
        bid = os.path.basename(root)
        for f in files:
            t = open(os.path.join(root, f), encoding="utf-8").read()
            for ch in t:
                if ord(ch) > 126:
                    cnt[ch] += 1
                    books[ch].add(bid)
    have = set()
    for fp in fonts:
        have |= set(chr(c) for c in cmap(fp))
    blocks = collections.Counter()
    for ch, n in cnt.items():
        name = unicodedata.name(ch, "?")
        blocks[name.split()[0]] += n
    L = ["# Characters used by the hosted pages (beyond ASCII)", "",
         f"{len(cnt)} distinct characters, {sum(cnt.values()):,} uses.", "",
         "| char | code | name | uses | books |" + (" in font |" if fonts else ""),
         "|---|---|---|---|---|" + ("---|" if fonts else "")]
    for ch, n in cnt.most_common():
        cell = ch if not ch.isspace() and unicodedata.category(ch)[0] != "C" else " "
        L.append(f"| {cell} | U+{ord(ch):04X} | {unicodedata.name(ch, '?').lower()} | {n:,} | {len(books[ch])} |"
                 + ((" yes |" if ch in have else " **no** |") if fonts else ""))
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(len(cnt), "distinct non-ASCII chars ->", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
