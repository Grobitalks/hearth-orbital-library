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
const [folder, repo, branch = "main"] = args;
if (!folder || !repo) {
  console.error("Usage: node compare-tree.mjs <folder> <owner/repo> [branch]");
  process.exit(2);
}

function blobSha(buf) {
  return createHash("sha1").update(`blob ${buf.length}\0`).update(buf).digest("hex");
}

function walk(dir, out = new Map()) {
  for (const name of readdirSync(dir)) {
    if (name === ".git") continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else out.set(relative(folder, p).split(sep).join("/"), blobSha(readFileSync(p)));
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
process.exit(same ? 0 : 1);
