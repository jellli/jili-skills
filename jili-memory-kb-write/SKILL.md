---
name: jili-memory-kb-write
description: "MUST load before writing, saving, updating, or archiving anything to memory or knowledge base/notes (记一下/存记忆/写笔记) — routes memory vs KB, checks duplicates before creating, merges first, prunes outdated."
---

# Memory & Knowledge Base Write Rules

Walk the two flowcharts and run `<skill_dir>/scripts/hygiene.py` before every write, update, or cleanup across:
- **Always-on context**: rules or profile injected on every turn
- **Memory store**: cross-session semantic memory, auto-recalled into context (Push)
- **Knowledge base (KB)**: reference docs pulled on demand by human or agent (Pull)

**First-action rule**: `<skill_dir>/scripts/hygiene.py` already exists (Python 3 stdlib only, JSON stdout). Your FIRST tool call MUST execute `python3 <skill_dir>/scripts/hygiene.py <subcmd>` directly. **NEVER run `ls`, `find`, or inspect the skill or KB directory first.**

## 1. Placement Flowchart

```
Preparing to persist information
├── Exceeds 300 chars, OR contains multi-step commands / config tables / full troubleshooting / benchmarks / full profiles?
│   └── Yes → Write to [KB]; NEVER store full text in [Memory store] (omit, or keep <=300-char summary + KB path pointer)
├── High-frequency preference or zero-tolerance guardrail triggered on every turn?
│   └── Yes → Write to [Always-on context]
└── Atomic conclusion needed via automatic cross-session recall (final decision + rationale / pitfall guardrail / high-level summary)?
    └── Yes → Write to [Memory store] (NEVER hardcode machine-specific local paths)
```

## 2. Write & Dedup Flowchart

```
After choosing the target layer (mandatory before writing)
├── Target is [KB]
│   ├── 1) Run `python3 <skill_dir>/scripts/hygiene.py find-similar --kb <dir> --query "<topic>"`
│   ├── 2) Suggestion is `merge` (or same-topic doc exists) → Merge into existing doc (run `kb-index` to locate H2 section); NEVER create a second file
│   └── 3) Confirmed no match → Create one single-topic doc and update the KB index file
├── Target is [Memory store]
│   ├── 1) Pipe draft to `python3 <skill_dir>/scripts/hygiene.py check-draft`
│   ├── 2) Non-zero exit code → Strip local paths or move long text to [KB]; NEVER save a failing draft
│   └── 3) Search [Memory store] for same-topic entries: merge/update if found, else create one atomic entry
└── Does this change supersede an old tool, architecture, or habit?
    ├── Yes → Delete outdated entries from BOTH [Always-on context] and [Memory store] in the same turn
    └── No → Done
```

## Atomic Tools (`<skill_dir>/scripts/hygiene.py`)

```bash
# 1. Compact KB map (paths, H1/H2, tags, char counts — replaces blind ls/read_file)
python3 <skill_dir>/scripts/hygiene.py kb-index --kb <kb_dir>

# 2. Pre-write KB duplicate check (returns Top-5 + merge/create suggestion)
python3 <skill_dir>/scripts/hygiene.py find-similar --kb <kb_dir> --query "<topic or keywords>"

# 3. Pre-write memory gate (exit 0=ok, exit 2=too long / code block / table / local path)
printf '%s' "<draft>" | python3 <skill_dir>/scripts/hygiene.py check-draft --max-chars 300

# 4. KB audit (broken wikilinks + unindexed orphans + possible duplicate pairs)
python3 <skill_dir>/scripts/hygiene.py audit-kb --kb <kb_dir> --index README.md
```

## Rules & Why

1. **Search first, merge by default**: Always query the target layer before writing; merge into any existing same-topic entry or doc and NEVER create a duplicate.
   *Why*: Duplicate fragments dilute semantic ranking and inevitably drift into conflicting versions on future edits.

2. **Stay atomic when creating**: Only create a new entry/doc when nothing matches; keep one independent topic per unit and NEVER bind cross-device memory to machine-specific paths.
   *Why*: Semantic memory recalls by chunk — mixed topics hurt precision, and hardcoded paths break on other machines.

3. **Zero redundancy (Pull to KB, Push to Memory)**: Reference manuals, step-by-step commands, parameter tables, and full records belong in the KB; memory NEVER holds full copies (keep at most a <=300-char takeaway + KB pointer, or nothing).
   *Why*: Long text in semantic memory bloats auto-recalled context, dilutes attention, and creates dual-maintenance drift.

4. **Prune superseded entries immediately**: When a tool is retired, architecture changes, or a habit is dropped, delete old entries from both always-on context and memory in the same turn — NEVER keep them "just in case".
   *Why*: Stale entries get auto-recalled and silently override current decisions.

## Never Do

- NEVER create a memory entry or KB doc without searching first.
- NEVER save a memory draft that fails `check-draft` (over 300 chars, code blocks/tables, or hardcoded local paths).
- NEVER keep a >300-char duplicate in memory when the full doc already lives in the KB.
- NEVER prune always-on context while leaving synced stale entries in the memory store.
