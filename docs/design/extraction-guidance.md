# Backend-Managed Extraction Guidance

How the canonical extraction guidance reaches agents at runtime. Implements
the Phase 2 resource-and-injection design from the extraction behaviour
configuration epic ([#675](https://github.com/redhat-ai-americas/memory-hub/issues/675),
[#687](https://github.com/redhat-ai-americas/memory-hub/issues/687)), building on the
canonical guidance document and consumer alignment from
[#686](https://github.com/redhat-ai-americas/memory-hub/issues/686).

Related: [mcp-server.md](mcp-server.md) (server surface),
[agent-host-integrations.md](agent-host-integrations.md) (plugin architecture),
[agent-integration-guide.md](../guides/agent-integration-guide.md) (custom-host contract).

## The problem

MemoryHub has several memory-creation pathways (direct writes, conversation
extraction, SDK trace extraction, promotion) and several agent-instruction
surfaces (MCP tool descriptions, generated Claude Code rule files, the plugin
protocol injected into OpenClaw/OpenCode). Before #686/#687 each pathway and
surface carried its own — drifting — idea of what to extract, and the
canonical guidance referenced by tool descriptions was a repo path that hosted
agents could not read at all.

## Design

MemoryHub owns one canonical set of extraction guidance
([`prompts/extraction-guidelines.md`](../../prompts/extraction-guidelines.md)).
The MCP server exposes it through a **read-only MCP resource**; host
integrations retrieve the resource and add the retrieved text to their
existing agent-instruction paths.

```mermaid
flowchart LR
    G[Canonical guidance\nprompts/extraction-guidelines.md]
    S[MCP server]
    R[Read-only resource\nmemoryhub://extraction-guidelines]

    C[Claude Code\ngenerated rule files]
    O[OpenClaw / OpenCode\nshared plugin core]
    L[Custom hosts\ndocumented contract]

    G --> S --> R
    R --> C
    R --> O
    R --> L
```

It is deliberately a **resource, not a tool**: hosts read it; they do not
call it to perform a memory operation. The internal server-side extraction
prompts (`prompts/conversation_extraction.yaml`, `fact_extraction.yaml`,
`entity_extraction.yaml`) are a separate runtime path used by the
dreaming/fact/entity pipelines and are **not** wired into host plugins.

## The resource

| Property | Value |
|---|---|
| URI | `memoryhub://extraction-guidelines` |
| Content | The canonical guidance document, verbatim (`text/markdown`) |
| Version | Parsed from the document's `Version:` line; exposed as machine-readable `meta.fastmcp.version` in `list_resources`, enabling clients to pin reads (`read_resource(uri, version="1.0")`) |
| Availability | Static file shipped in the server image (`deploy/build-context.sh` copies `prompts/`); always registered, all tool profiles |
| Registration | Explicit, on the active `src/main.py` FastMCP instance — this server does not use the dynamic loader |

## Host injection paths

Each host reuses its **existing** instruction-injection mechanism; the
guidance is added alongside what is already injected, never through a
parallel mechanism:

| Host | Injection point | Behaviour |
|---|---|---|
| OpenCode V1 | `experimental.chat.system.transform` | Appends the guidance next to the bundled protocol; both idempotent |
| OpenCode V2 | `ctx.session.hook("context")` session hook | Fetched once during `setup()`; pushed as a system text part |
| OpenClaw | `before_prompt_build` → `prependSystemContext` | Composed with the protocol into one prepend string |
| Claude Code | Generated rule file (`.claude/rules/memoryhub-loading.md`) | `memoryhub config init` / `config regenerate` fetch-and-embed |
| LlamaStack / custom hosts | Documented contract (see [agent-integration-guide.md](../guides/agent-integration-guide.md)) | Deferred: no adapter until ownership is confirmed |

## Decisions

The original design note left these open; they are now settled:

- **Version metadata**: the resource exposes the guidance's own `Version:`
  line as `meta.fastmcp.version`. Consumers that need the version can read
  it from resource metadata or parse the document; both carry the same
  value, and `tests/test_extraction_guidance.py` pins the document so the
  two cannot diverge.
- **When hosts retrieve**: once per session. Plugins fetch during
  initialization (OpenCode V2) or lazily on first use with a session-scoped
  cache (V1, OpenClaw); the CLI fetches during `config init` /
  `config regenerate`.
- **Caching**: session-scoped in the plugins (a mid-session guidance update
  applies on the next session); generation-time in the CLI (applies on the
  next `config regenerate`).
- **Unavailable resource**: **bundled-snapshot fallback with an explicit
  diagnostic** — never a silent no-op. Plugins and the CLI each ship a
  byte-for-byte copy of the canonical document
  (`integrations/common/extraction-guidelines.md`,
  `memoryhub-cli/src/memoryhub_cli/extraction-guidelines.md`); both copies
  are pinned to the canonical file by the root contract test, so a guidance
  edit forces the snapshots to be re-copied. The injected/embedded block
  records `version="…"` and `source="server"|"bundled"` so a stale copy is
  visible in the generated context itself.
- **Changed version → reinjection**: no automatic reinjection within a
  running session. A version change is picked up at the next session
  (plugins) or the next regeneration (CLI). This keeps the injection paths
  stateless and predictable.

## Injection format

All hosts wrap the guidance in the same stable block so consumers can
detect it and stay idempotent across version changes:

```text
<memoryhub-extraction-guidelines version="1.0" source="server">
…canonical guidance text…
</memoryhub-extraction-guidelines>
```

## Relationship to extraction profiles (#803)

Minimal/Verbose extraction profiles layer **on top of** this guidance: a
profile selects how aggressively the guidance's extract/skip rules apply;
it does not replace the guidance. The config-init template's profile
section (from #803) should compose with the embedded guidance section
rather than duplicate it, and profile-aware guidance variants
(`memoryhub://extraction-guidelines?profile=…`) remain future work.

## What this does not do

- Does not expose the internal `prompts/*.yaml` extraction prompts.
- Does not wire guidance into the SessionStart hook (the generated rule
  file carries it; hook-time fetching is a possible follow-up if
  per-session freshness matters).
- Does not implement the LlamaStack adapter (ownership unconfirmed).
