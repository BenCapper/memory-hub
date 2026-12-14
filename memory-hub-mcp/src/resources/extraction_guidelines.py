"""Read-only MCP resource exposing the canonical extraction guidance.

MemoryHub owns one canonical set of extraction guidance
(``prompts/extraction-guidelines.md``). This module exposes it at
``memoryhub://extraction-guidelines`` so agent hosts can retrieve it and
add it to their existing agent-instruction paths (#687). It is a
resource, not a tool: hosts read it, they do not call it to perform a
memory operation.

The internal server-side extraction prompts (``prompts/*.yaml``) are a
separate runtime path used by the dreaming/fact/entity pipelines and are
intentionally not exposed through this resource.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastmcp import FastMCP

RESOURCE_URI = "memoryhub://extraction-guidelines"

# Host checkout (repo root) and container path, mirroring the
# fact-extraction prompt loading in src/tools/write_memory.py.
# deploy/build-context.sh copies prompts/ into the image at
# memoryhub_core/prompts.
_PROMPT_DIR = Path(__file__).resolve().parents[3] / "prompts"
_PROMPT_DIR_CONTAINER = Path("/opt/app-root/src/memoryhub_core/prompts")

_VERSION_RE = re.compile(r"^Version:\s*(.+)$", re.MULTILINE)


def _load_guidance() -> str:
    """Read the canonical guidance, trying host then container paths."""
    for base in (_PROMPT_DIR, _PROMPT_DIR_CONTAINER):
        path = base / "extraction-guidelines.md"
        if path.is_file():
            return path.read_text()
    raise RuntimeError(
        "extraction-guidelines.md not found under "
        f"{_PROMPT_DIR} or {_PROMPT_DIR_CONTAINER}. The canonical guidance "
        "must ship with the server image (deploy/build-context.sh copies "
        "prompts/ into the build context)."
    )


def _parse_version(text: str) -> str:
    """Extract the guidance version from its ``Version:`` line."""
    match = _VERSION_RE.search(text)
    return match.group(1).strip() if match else "unknown"


def register_extraction_guidelines_resource(mcp: FastMCP) -> str:
    """Register the guidance resource on the given FastMCP instance.

    Returns the resource URI. Registration is explicit — called from
    ``src/main.py`` against the active instance — because this server
    does not use the template's dynamic loader, and a resource
    registered on any other instance would silently no-op.
    """
    content = _load_guidance()
    version = _parse_version(content)

    @mcp.resource(
        RESOURCE_URI,
        name="MemoryHub extraction guidelines",
        version=version,
        description=(
            "Canonical guidance for what MemoryHub extracts: extract/skip "
            "rules, scope, weight bands, content_type, and sensitive-data "
            "handling. Read-only. Hosts retrieve this and add it to their "
            "agent instructions; it is not a memory operation."
        ),
        mime_type="text/markdown",
    )
    async def extraction_guidelines() -> str:
        return content

    return RESOURCE_URI
