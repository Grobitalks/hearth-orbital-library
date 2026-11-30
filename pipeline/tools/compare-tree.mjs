// Identical-output check for the Library migration: compares a local folder with a GitHub branch, file by file,
// using git blob ids (sha1 of "blob <len>\0" + bytes). Exit 0 only if identical.
// Usage: node compare-tree.mjs <folder> <owner/repo> [branch] [--ignore prefix/,prefix/]
// Public repos need no token; set GITHUB_TOKEN in the environment to raise the API rate limit.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";

// L2 staging (2026-11-30): --ignore pipeline/,.github/ leaves the repo's own pipeline and workflow folders out of the
// remote side (the built site never contains them).
const args = process.argv.slice(2);
const ig = args.indexOf("--ignore");
const ignore = ig >= 0 ? String(args.splice(ig, 2)[1] || "").split(",").map((x) => x.trim()).filter(Boolean) : [];
// L3 (2026-11-30): --changes <file> writes what a preview would change, for the Control Room: books in / out (with
// titles), shelf moves, existing books whose files differ (an older world has their page counts baked in: Publish
// refuses these unless it ships with a world upload), file counts, and the site size after Publish (removed books keep
// their files). --adds <file> merges the build's add report (work/add_report.json).
const ch = args.indexOf("--changes");
const changesOut = ch >= 0 ? args.splice(ch, 2)[1] : null;
const ad = args.indexOf("--adds");
const addsIn = ad >= 0 ? args.splice(ad, 2)[1] : null;
const [folder, repo, branch = "main"] = args;
if (!folder || !repo) {
  console.error("Usage: node compare-tree.mjs <folder> <owner/repo> [branch]");
  process.exit(2);
}

function blobSha(buf) {
  return createHash("sha1").update(`blob ${buf.length}\0`).update(buf).digest("hex");
}

const sizes = new Map();
function walk(dir, out = new Map()) {
  for (const name of readdirSync(dir)) {
    if (name === ".git") continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else {
      const buf = readFileSync(p);
      const key = relative(folder, p).split(sep).join("/");
      out.set(key, blobSha(buf));
      sizes.set(key, buf.length);
    }
  }
  return out;
}

const headers = { accept: "application/vnd.github+json", "user-agent": "hearth-compare-tree" };
if (process.env.GITHUB_TOKEN) headers.authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
const res = await fetch(`https://api.github.com/repos/${repo}/git/trees/${branch}?recursive=1`, { headers });
if (!res.ok) {
  console.error(`GitHub: ${res.status} ${await res.text()}`);
  process.exit(2);
}
const tree = await res.json();
if (tree.truncated) console.warn("Warning: GitHub truncated the tree listing; compare per folder instead.");
const remote = new Map(tree.tree.filter((e) => e.type === "blob" && !ignore.some((p) => e.path.startsWith(p))).map((e) => [e.path, e.sha]));
const local = walk(folder);

const added = [...local.keys()].filter((k) => !remote.has(k));
const removed = [...remote.keys()].filter((k) => !local.has(k));
const changed = [...local.keys()].filter((k) => remote.has(k) && remote.get(k) !== local.get(k));
console.log(`local ${local.size} files, remote ${remote.size} files`);
for (const [label, list] of [["only local", added], ["only remote", removed], ["different", changed]]) {
  if (list.length) console.log(`${label} (${list.length}):\n  ` + list.slice(0, 50).join("\n  ") + (list.length > 50 ? "\n  …" : ""));
}
const same = !added.length && !removed.length && !changed.length;
console.log(same ? "IDENTICAL" : "NOT IDENTICAL");
if (changesOut) await writeChanges();

async function writeChanges() {
  const { writeFileSync, existsSync } = await import("node:fs");
  const bookOf = (path) => (path.match(/^b\/(\d+)\//) || [])[1];
  const localBooks = new Set([...local.keys()].map(bookOf).filter(Boolean));
  const remoteBooks = new Set([...remote.keys()].map(bookOf).filter(Boolean));
  const touched = new Set([...added, ...removed, ...changed].map(bookOf).filter(Boolean));
  const changedExisting = [...touched].filter((id) => localBooks.has(id) && remoteBooks.has(id)).map(Number).sort((a, b) => a - b);
  const localCat = JSON.parse(readFileSync(join(folder, "catalog.json"), "utf8"));
  let remoteCat = { books: [] };
  const r = await fetch(`https://api.github.com/repos/${repo}/contents/catalog.json?ref=${branch}`, { headers: { ...headers, accept: "application/vnd.github.raw" } });
  if (r.ok) remoteCat = await r.json();
  const lc = new Map(localCat.books.map((b) => [b.id, b]));
  const rc = new Map(remoteCat.books.map((b) => [b.id, b]));
  const brief = (b) => ({ id: b.id, title: b.t, author: b.a, shelf: b.s });
  const booksIn = localCat.books.filter((b) => !rc.has(b.id)).map(brief);
  const booksOut = remoteCat.books.filter((b) => !lc.has(b.id)).map(brief);
  const shelfMoves = localCat.books.filter((b) => rc.has(b.id) && rc.get(b.id).s !== b.s).map((b) => ({ id: b.id, title: b.t, from: rc.get(b.id).s, to: b.s }));
  const localBytes = [...sizes.values()].reduce((a, b) => a + b, 0);
  // removed books keep their files on the live site (the user, 2026-11-30): they count towards the size after Publish
  const outIds = new Set(booksOut.map((b) => String(b.id)));
  const keptBytes = tree.tree.filter((e) => e.type === "blob" && outIds.has(bookOf(e.path))).reduce((a, e) => a + (e.size || 0), 0);
  // review (gutenberg-library): Pages serves the whole repo, so the repo's own folders count too (pipeline/ is ~41 MB)
  const repoBytes = tree.tree.filter((e) => e.type === "blob" && ignore.some((p) => e.path.startsWith(p))).reduce((a, e) => a + (e.size || 0), 0);
  const adds = addsIn && existsSync(addsIn) ? JSON.parse(readFileSync(addsIn, "utf8")) : [];
  const out = {
    base: branch, identical: same, booksIn, booksOut, shelfMoves, changedExisting, adds,
    files: { added: added.length, removed: removed.length, changed: changed.length },
    siteBytesAfterPublish: localBytes + keptBytes + repoBytes,
  };
  writeFileSync(changesOut, JSON.stringify(out, null, 1));
  console.log(`changes: ${booksIn.length} in, ${booksOut.length} out, ${shelfMoves.length} shelf moves, ${changedExisting.length} existing books changed, ${((localBytes + keptBytes + repoBytes) / 1e6).toFixed(1)} MB after publish`);
}
process.exit(same ? 0 : 1);
