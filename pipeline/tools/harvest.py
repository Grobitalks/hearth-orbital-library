"""Fetch the chosen books' plain-text UTF-8 files from PGLAF's listed mirror (gutenberg.pglaf.org, see
https://www.gutenberg.org/help/mirroring.html), one request at a time with a 2 s pause, like `wget -w 2`.
The www.gutenberg.org/robot/harvest endpoint answered 404 on 2026-11-14, so the mirror is used instead.

Usage: python -I harvest.py <ids.txt> <out_dir>
Skips files already downloaded, so it can be re-run to resume.
"""
import os
import sys
import time
import urllib.error
import urllib.request

MIRROR = "https://gutenberg.pglaf.org/cache/epub/{id}/pg{id}.txt"
UA = "hearth-orbital-library-builder/1.0 (single-threaded, 2s delay)"


def main(ids_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    ids = [l.strip() for l in open(ids_path) if l.strip()]
    log = open(os.path.join(out_dir, "_harvest.log"), "a", encoding="utf-8")
    done = fail = 0
    for n, i in enumerate(ids):
        dst = os.path.join(out_dir, f"{i}.txt")
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            continue
        url = MIRROR.format(id=i)
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                with open(dst + ".part", "wb") as fh:
                    fh.write(data)
                os.replace(dst + ".part", dst)
                done += 1
                log.write(f"ok {i} {len(data)}\n")
                break
            except urllib.error.HTTPError as e:
                log.write(f"http {e.code} {i}\n")
                if e.code == 404:
                    fail += 1
                    break
                time.sleep(10 * (attempt + 1))
            except Exception as e:  # network hiccup: back off and retry
                log.write(f"err {i} {e!r}\n")
                time.sleep(10 * (attempt + 1))
        else:
            fail += 1
        log.flush()
        if n % 100 == 0:
            print(f"{n}/{len(ids)} done={done} fail={fail}", flush=True)
        time.sleep(2)
    print(f"finished: {done} downloaded, {fail} failed", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
