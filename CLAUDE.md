# Alfred Desk: notes for Claude

## Read the code map first (graphify)
- A code graph of this repo lives in `graphify-out/` (graph.json + GRAPH_REPORT.md). Use it before opening files:
  `graphify def NAME`, `graphify callers NAME`, `graphify outline FILE`, `graphify query "question"`, `graphify path A B`.
- graphify is the PyPI package `graphifyy`, pinned to 0.9.131. Code mapping is local and free; never use the hosted service.
- After changing code, run `graphify update .`. Only `GRAPH_REPORT.md` is committed; graph.json (about 14 MB) is rebuilt locally
  (Alfred rebuilds it at start, after every git pull and nightly at 3 AM).
- `.graphifyignore` keeps keys, `.env` files, docs, tests and media out of the map.

## Hard rules
- Never print or move keys (`~/.openjarvis/cloud-keys.env`). Nothing is sent, spent or deleted without Elias's approval.
- Gmail, WhatsApp and community skills stay off. Telegram only through the Gamma HQ Worker.
- Warn Elias in one line before restarting the running app.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
