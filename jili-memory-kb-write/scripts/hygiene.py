#!/usr/bin/env python3
"""Atomic hygiene tools for memory & knowledge-base skills (Python 3 stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

IGNORE_DIRS = {".git", ".obsidian", ".stversions", ".trash", "node_modules", "__pycache__"}
PATH_PATTERNS = [
    (re.compile(r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s`'\")]*)?"), "absolute_user_home_path"),
    (re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:\\[^\s`'\")]+"), "windows_local_path"),
    (re.compile(r"(?<![A-Za-z0-9_])~/(?:work|personal|Documents|Desktop|Downloads)(?:/[^\s`'\")]*)?"), "machine_specific_tilde_path"),
]
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
TAG_INLINE_RE = re.compile(r"^tags:\s*\[([^\]]*)\]", re.MULTILINE)
H1_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
H2_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
CODE_FENCE_RE = re.compile(r"```")
TABLE_ROW_RE = re.compile(r"^\|.+\|\s*$", re.MULTILINE)
TOKEN_EN_RE = re.compile(r"[a-z0-9][a-z0-9._-]{1,}")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> Counter:
    low = text.lower()
    toks: list[str] = TOKEN_EN_RE.findall(low)
    for run in CJK_RUN_RE.findall(low):
        if len(run) == 1:
            toks.append(run)
        else:
            toks.extend(run[i : i + 2] for i in range(len(run) - 1))
    return Counter(toks)


def parse_md(path: Path, root: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    tags: list[str] = []
    body = raw
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 4)
        if end != -1:
            fm = raw[4:end]
            body = raw[end + 5 :]
            m = TAG_INLINE_RE.search(fm)
            if m:
                tags = [t.strip().strip("'\"") for t in m.group(1).split(",") if t.strip()]
            else:
                in_tags = False
                for line in fm.splitlines():
                    if re.match(r"^tags:\s*$", line):
                        in_tags = True
                        continue
                    if in_tags:
                        mt = re.match(r"^\s*-\s+(.+)$", line)
                        if mt:
                            tags.append(mt.group(1).strip().strip("'\""))
                        elif line.strip():
                            in_tags = False
    h1_m = H1_RE.search(body)
    h1 = h1_m.group(1).strip() if h1_m else path.stem
    h2s = [m.strip() for m in H2_RE.findall(body)]
    links = [m.strip() for m in WIKILINK_RE.findall(body)]
    return {
        "rel_path": path.relative_to(root).as_posix(),
        "stem": path.stem,
        "title": h1,
        "h2": h2s,
        "tags": tags,
        "chars": len(body.strip()),
        "links": links,
        "body": body,
    }


def scan_kb(kb_dir: Path) -> list[dict]:
    docs: list[dict] = []
    for dp, dns, fns in os.walk(kb_dir):
        dns[:] = sorted(d for d in dns if d not in IGNORE_DIRS and not d.startswith("."))
        for fn in sorted(fns):
            if fn.endswith(".md"):
                docs.append(parse_md(Path(dp) / fn, kb_dir))
    return docs


def weighted_jaccard(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    inter = sum(min(a[k], b[k]) for k in a.keys() & b.keys())
    union = sum(max(a[k], b[k]) for k in a.keys() | b.keys())
    return inter / union if union else 0.0


def cmd_kb_index(args: argparse.Namespace) -> int:
    docs = scan_kb(Path(args.kb).expanduser().resolve())
    items = [
        {
            "path": d["rel_path"],
            "title": d["title"],
            "h2": d["h2"],
            "tags": d["tags"],
            "chars": d["chars"],
        }
        for d in docs
    ]
    print(json.dumps({"kb": str(Path(args.kb).expanduser().resolve()), "count": len(items), "docs": items}, ensure_ascii=False, indent=2))
    return 0


def cmd_find_similar(args: argparse.Namespace) -> int:
    kb = Path(args.kb).expanduser().resolve()
    docs = scan_kb(kb)
    q_toks = tokenize(args.query)
    scored = []
    for d in docs:
        meta_toks = tokenize(" ".join([d["stem"], d["title"], " ".join(d["h2"]), " ".join(d["tags"])]))
        body_toks = tokenize(d["body"][:4000])
        meta_hit = sum(1 for k in q_toks if k in meta_toks) / max(len(q_toks), 1)
        body_hit = sum(1 for k in q_toks if k in body_toks) / max(len(q_toks), 1)
        score = round(meta_hit * 0.65 + body_hit * 0.35, 3)
        if score > 0:
            scored.append({"score": score, "path": d["rel_path"], "title": d["title"], "h2": d["h2"][:8]})
    scored.sort(key=lambda x: x["score"], reverse=True)
    top = scored[: args.limit]
    suggestion = "merge" if (top and top[0]["score"] >= args.merge_threshold) else "create"
    out = {"query": args.query, "suggestion": suggestion, "threshold": args.merge_threshold, "matches": top}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_check_draft(args: argparse.Namespace) -> int:
    if args.file:
        text = Path(args.file).expanduser().read_text(encoding="utf-8")
    elif args.text is not None:
        text = args.text
    else:
        text = sys.stdin.read()
    text = text.strip()
    chars = len(text)
    issues: list[dict] = []

    if chars > args.max_chars:
        issues.append({"code": "too_long", "detail": f"{chars} chars > limit {args.max_chars}", "action": "move_to_kb"})

    fences = len(CODE_FENCE_RE.findall(text)) // 2
    if fences >= 1:
        issues.append({"code": "has_code_block", "detail": f"{fences} fenced code block(s)", "action": "move_to_kb"})

    table_rows = len(TABLE_ROW_RE.findall(text))
    if table_rows >= 3:
        issues.append({"code": "has_table", "detail": f"{table_rows} markdown table rows", "action": "move_to_kb"})

    path_hits: list[str] = []
    for pat, label in PATH_PATTERNS:
        for m in pat.findall(text):
            path_hits.append(f"{label}:{m}")
    if path_hits:
        issues.append({"code": "machine_specific_path", "detail": path_hits[:5], "action": "generalize_or_move_to_kb"})

    actions = {i["action"] for i in issues}
    verdict = "ok" if not issues else ("move_to_kb" if "move_to_kb" in actions else "fix_draft")
    print(json.dumps({"verdict": verdict, "chars": chars, "max_chars": args.max_chars, "issues": issues}, ensure_ascii=False, indent=2))
    return 0 if verdict == "ok" else 2


def cmd_audit_kb(args: argparse.Namespace) -> int:
    kb = Path(args.kb).expanduser().resolve()
    docs = scan_kb(kb)
    stems = {d["stem"] for d in docs}
    rel_no_ext = {d["rel_path"][:-3] for d in docs}

    broken_links = []
    for d in docs:
        for lk in d["links"]:
            target = lk.strip()
            if target not in stems and target not in rel_no_ext:
                broken_links.append({"source": d["rel_path"], "target": target})

    orphans = []
    if args.index:
        idx_doc = next((d for d in docs if d["rel_path"] == args.index or d["stem"] == Path(args.index).stem), None)
        if idx_doc:
            idx_targets = set(idx_doc["links"])
            for d in docs:
                if d["rel_path"] == idx_doc["rel_path"]:
                    continue
                if d["stem"] not in idx_targets and d["rel_path"][:-3] not in idx_targets:
                    orphans.append(d["rel_path"])

    tok_map = {
        d["rel_path"]: tokenize(" ".join([d["stem"], d["title"], " ".join(d["h2"]), " ".join(d["tags"])]))
        for d in docs
    }
    dup_pairs = []
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            p1, p2 = docs[i]["rel_path"], docs[j]["rel_path"]
            sim = round(weighted_jaccard(tok_map[p1], tok_map[p2]), 3)
            if sim >= args.dup_threshold:
                dup_pairs.append({"similarity": sim, "a": p1, "b": p2})
    dup_pairs.sort(key=lambda x: x["similarity"], reverse=True)

    out = {
        "kb": str(kb),
        "total_docs": len(docs),
        "broken_links": broken_links,
        "unindexed_orphans": orphans,
        "possible_duplicates": dup_pairs[:10],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Atomic memory & KB hygiene tool.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_idx = sub.add_parser("kb-index", help="Compact index of all markdown docs in KB.")
    p_idx.add_argument("--kb", required=True)
    p_idx.set_defaults(fn=cmd_kb_index)

    p_sim = sub.add_parser("find-similar", help="Find similar existing docs before creating a new one.")
    p_sim.add_argument("--kb", required=True)
    p_sim.add_argument("--query", required=True)
    p_sim.add_argument("--limit", type=int, default=5)
    p_sim.add_argument("--merge-threshold", type=float, default=0.35)
    p_sim.set_defaults(fn=cmd_find_similar)

    p_chk = sub.add_parser("check-draft", help="Gate a memory draft for length, blocks, and local paths.")
    p_chk.add_argument("--text", default=None)
    p_chk.add_argument("--file", default=None)
    p_chk.add_argument("--max-chars", type=int, default=300)
    p_chk.set_defaults(fn=cmd_check_draft)

    p_aud = sub.add_parser("audit-kb", help="Audit broken wikilinks, unindexed orphans, and duplicate candidates.")
    p_aud.add_argument("--kb", required=True)
    p_aud.add_argument("--index", default="README.md")
    p_aud.add_argument("--dup-threshold", type=float, default=0.35)
    p_aud.set_defaults(fn=cmd_audit_kb)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
