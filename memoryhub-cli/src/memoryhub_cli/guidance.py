"""Extraction-guidance resolution for generated rule files (#687).

``memoryhub config init`` / ``config regenerate`` embed the canonical
extraction guidance into the generated rule file so the agent receives
the same guidance the server-side extraction prompts and host plugins
follow. The guidance is fetched from the read-only
``memoryhub://extraction-guidelines`` MCP resource when a server is
reachable, and falls back to the snapshot bundled with this package
otherwise. The generated file records the source and version so stale
guidance is visible rather than silent.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, replace
from pathlib import Path

#: Read-only MCP resource carrying the canonical guidance (#687).
GUIDANCE_URI = "memoryhub://extraction-guidelines"

#: Wall-clock budget for the server fetch. Config generation is an
#: interactive flow; a slow server must not hang it.
FETCH_TIMEOUT_SECONDS = 5.0

_BUNDLED_PATH = Path(__file__).resolve().parent / "extraction-guidelines.md"
_VERSION_RE = re.compile(r"^Version:\s*(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class GuidanceInfo:
    """Resolved guidance ready to embed in a generated rule file."""

    text: str
    version: str
    source: str  # "server" | "bundled"
    #: Why the server fetch failed, when it was attempted and fell back.
    #: Surfaced in the user-facing diagnostic so the cause — an
    #: unreachable server, an auth failure, or an installed SDK too old
    #: to have ``get_extraction_guidelines`` — is not masked by a generic
    #: "could not reach the server" message.
    fetch_error: str | None = None


def parse_guidance_version(text: str) -> str:
    """Extract the guidance version from its ``Version:`` line."""
    match = _VERSION_RE.search(text)
    return match.group(1).strip() if match else "unknown"


def load_bundled_guidance() -> GuidanceInfo:
    """Load the guidance snapshot shipped with this package."""
    text = _BUNDLED_PATH.read_text()
    return GuidanceInfo(
        text=text,
        version=parse_guidance_version(text),
        source="bundled",
    )


def _fetch_from_server(url: str, api_key: str | None) -> GuidanceInfo:
    from memoryhub import MemoryHubClient

    async def _do() -> GuidanceInfo:
        async with MemoryHubClient(url=url, api_key=api_key) as client:
            result = await client.get_extraction_guidelines()
            return GuidanceInfo(
                text=result.text,
                version=result.version,
                source="server",
            )

    return asyncio.run(asyncio.wait_for(_do(), FETCH_TIMEOUT_SECONDS))


def resolve_guidance(
    url: str | None,
    api_key: str | None,
) -> GuidanceInfo:
    """Resolve the guidance to embed, preferring the live resource.

    Never raises: when no URL is configured or the fetch fails within
    :data:`FETCH_TIMEOUT_SECONDS`, the bundled snapshot is returned so
    rule generation always embeds *some* guidance. When a fetch was
    attempted and failed, the returned :class:`GuidanceInfo` carries the
    underlying error in ``fetch_error``; callers surface the fallback to
    the user (see ``main.py``) so the behaviour is an explicit
    diagnostic, not a silent no-op.
    """
    if url:
        try:
            return _fetch_from_server(url, api_key)
        except Exception as exc:  # noqa: BLE001 - any failure falls back
            bundled = load_bundled_guidance()
            return replace(
                bundled,
                fetch_error=f"{type(exc).__name__}: {exc}",
            )
    return load_bundled_guidance()
