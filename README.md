# kgbuilder

Turn any unstructured text file into an **interactive knowledge graph** —
a single self-contained HTML file you can open in your browser, click
nodes around, and explore the relationships extracted from the text.

- **LLM-driven** triple extraction (subject / predicate / object /
  evidence). Pluggable backend: **OpenAI** (or any OpenAI-compatible
  endpoint), or local **Ollama**. JSON-only output, validated and
  truncated.
- **Entity canonicalization** out of the box — `USA`, `U.S.`, `U.S.A.`,
  `the US`, and `America` all collapse to one `United States` node, with
  aliases retained on the node tooltip. Rule-based + explicit alias
  table; no LLM needed.
- **Inference layer** — deterministic transitive closure for
  `is_a`, `subclass_of`, `part_of`, `same_as`, `located_in`,
  `instance_of`, `type_of` (so if A `part_of` B and B `part_of` C, you
  get A `part_of` C inferred). Optional LLM-suggested edges on top, all
  marked dashed in the graph so you can see what's directly supported
  vs. inferred.
- **Single-file HTML output**, drag/zoom/pan via vis-network. Click a
  node to see its incident edges and the verbatim evidence quote each
  one came from.
- **TOML config**: model, base URL, alias map, chunk sizes, inference
  on/off, render options.
- **No CivitAI**, no model downloads, no telemetry, no third-party
  endpoints other than the LLM you configure and (by default) the
  vis-network CDN. Local copy of vis-network is supported for offline
  use.

## install

```
git clone <this-repo-url> kgbuilder
cd kgbuilder
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -v          # 55/55 should pass
```

## quickstart

```
# 1. Edit the example config:
cp config.example.toml config.toml
$EDITOR config.toml

# 2. Build a graph from any text file:
kgbuilder build chapter.txt -o graph.html -c config.toml

# 3. Open in your browser:
xdg-open graph.html      # or `open graph.html` on macOS
```

If you have **Ollama** running locally:

```
ollama pull llama3.1:8b
kgbuilder build chapter.txt -o graph.html
# (uses default config: provider=ollama, model=llama3.1:8b)
```

If you'd rather use **OpenAI** (or LM Studio / vLLM / OpenRouter):

```
export OPENAI_API_KEY=sk-...
kgbuilder build chapter.txt -o graph.html -c config.toml
# config.toml: [llm] provider="openai", model="gpt-4o-mini",
# optional base_url for OpenAI-compatible endpoints.
```

## what the HTML looks like

- **Nodes**: one per canonical entity. Size scales with mention count.
  Hover for the canonical name + any aliases.
- **Edges**: one per `(source, predicate, target)`. Solid = directly
  extracted from the text. Dashed = inferred (transitive closure or
  LLM-suggested).
- **Predicate legend** in the top-right; one colour per predicate,
  generated stably from the predicate name.
- **Click a node** to see all incident edges along with the verbatim
  quote each was extracted from.

## architecture

```
input text
   │
   ▼
chunk.py          paragraph-aware splitter (paragraph boundaries +
                  hard split for paragraphs > max_chars; optional
                  overlap so models see context on chunk transitions)
   │
   ▼
extract.py + llm.py
                  one JSON-mode LLM call per chunk; validated triples
                  ({subject, predicate, object, evidence}). Malformed
                  entries are dropped, lengths capped.
   │
   ▼
canonicalize.py   normalise → fold acronym dots (U.S. → US) → strip
                  leading articles → consult explicit alias table.
                  First-seen surface form wins for unaliased entities.
   │
   ▼
graph.py          idempotent triple insertion; aliases accumulated on
                  the canonical node; per-edge weight + evidence list.
   │
   ▼
infer.py          transitive closure for known-transitive predicates
                  (always on; deterministic). Optional LLM-suggested
                  edges on top, marked inferred.
   │
   ▼
render.py         single self-contained HTML, vis-network from CDN
                  (or a local copy via render.vis_source).
```

## configuration

All keys are optional; defaults shown.

```toml
[llm]
provider    = "ollama"        # or "openai"
model       = "llama3.1:8b"
# base_url  = "http://localhost:11434"   # override endpoint if needed
api_key_env = "OPENAI_API_KEY"          # used when provider = "openai"
temperature = 0.0
timeout     = 120.0

[extract]
chunk_chars           = 4000
chunk_overlap         = 200
max_triples_per_chunk = 30

[canonicalize]
mode = "rules"   # "rules" | "llm" | "off"

[canonicalize.aliases]
"United States"  = ["USA", "U.S.", "U.S.A.", "the US", "America"]
"United Kingdom" = ["UK", "U.K.", "Britain", "Great Britain"]

[infer]
enabled            = true
max_inferred_edges = 50

[render]
title      = "knowledge graph"
physics    = true
vis_source = "https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"
```

To go fully offline, download vis-network once:

```
curl -o vis-network.min.js https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js
# then in config.toml:
# vis_source = "./vis-network.min.js"
```

## CLI

```
kgbuilder build INPUT [-o OUTPUT.html] [-c CONFIG.toml] [--no-infer]
```

- `INPUT` — any UTF-8 text file (book chapter, article, transcript, …).
- `-o` / `--output` — output HTML path (default `graph.html`).
- `-c` / `--config` — TOML config path; defaults are used if omitted.
- `--no-infer` — disable LLM-suggested edges (transitive closure still
  runs).

The CLI streams chunk progress to stdout so you can watch a long run.

## tests (55, no LLM access required)

```
pytest -v
```

Every test runs locally with no network or API keys:

- `test_config.py` — defaults, full TOML load, invalid provider /
  canon-mode / aliases, env-var lookup, missing file (8)
- `test_chunk.py` — paragraph boundaries, max-chars cap, hard-split for
  oversized paragraphs, overlap carry-over, sequential indices,
  validation (8)
- `test_canonicalize.py` — punctuation/article stripping,
  acronym-dot folding, alias map, first-seen wins, off mode, `unify` (6)
- `test_graph.py` — node/edge add, idempotence + weight, alias merge
  via canonicalizer, inferred → explicit promotion, `to_dict` shape (5)
- `test_extract.py` — validation + normalisation of LLM output,
  triple-count cap, graceful failure, multi-chunk iteration (5)
- `test_infer.py` — transitive `is_a` / `part_of`, non-transitive
  predicates skipped, no self-loops, LLM-suggested edges marked
  inferred, edge cap, empty-graph case (7)
- `test_llm.py` — `parse_json_relaxed` (fenced, prose-prefixed,
  string-with-braces, garbage rejection); OpenAI auth + body shape +
  custom base URL + HTTP error path; Ollama body shape + missing-content
  error (9)
- `test_render.py` — nodes / edges in HTML, alias preservation,
  inferred flag, title escaping, physics flag, `write_html` round-trip
  (4)
- `test_build.py` — full text → graph → HTML pipeline with stub LLM,
  canonicalisation merging, transitive closure verified in HTML; no-infer
  mode skips inference call; `output_path=None` doesn't write a file (3)

## what this is NOT

- **Not OCR / scanned PDF**. Inputs must be machine-readable text.
- **Not multi-tenant / no auth**. Designed for local single-user runs.
- **Not a graph database**. `kgbuilder` builds and renders the graph in
  one shot; if you want persistence, dump `graph.to_dict()` to JSON.
- **Not a fact-checker**. Triples are whatever the LLM extracts; the
  evidence quote tells you which sentence supported each.

## license

MIT.

## Using Grok (xAI)

kgbuilder talks to anything that speaks the OpenAI chat-completions schema, and Grok
is available as its own provider name so you do not have to hand-set the URL:

```toml
[llm]
provider = "xai"                   # alias for the OpenAI-compatible client
model = "grok-4.7"
# base_url defaults to https://api.x.ai/v1
# api_key_env defaults to XAI_API_KEY
```

```bash
export XAI_API_KEY="..."           # create a key at console.x.ai
kgbuilder build chapter.txt -o graph.html -c config.toml
```

The same thing without the alias:

```toml
[llm]
provider = "openai"
model = "grok-4.7"
base_url = "https://api.x.ai/v1"
api_key_env = "XAI_API_KEY"
```

The xAI API is billed per token and has no free tier, so the key needs credits on
console.x.ai before a build will run.

> Status: the `xai` provider is wired in the code, but no build in this repository has
> been run against the live xAI API. No request has been made with a real key here.
