"""Tests for the memoryhub://extraction-guidelines resource (#687)."""

import pytest
from fastmcp import Client, FastMCP

from src.resources.extraction_guidelines import (
    RESOURCE_URI,
    _load_guidance,
    _parse_version,
    register_extraction_guidelines_resource,
)


def _make_server() -> FastMCP:
    server = FastMCP("test")
    register_extraction_guidelines_resource(server)
    return server


@pytest.mark.asyncio
async def test_resource_returns_canonical_guidance_content():
    async with Client(_make_server()) as client:
        contents = await client.read_resource(RESOURCE_URI)

    assert len(contents) == 1
    text = contents[0].text
    # The canonical contract, pinned by tests/test_extraction_guidance.py
    # at the repo root. Here we assert the resource serves that contract.
    assert "Version: 1.0" in text
    for section in ("## Extract", "## Skip", "## Scope", "## Weight",
                    "## Content types"):
        assert section in text


@pytest.mark.asyncio
async def test_resource_is_discoverable_with_version_metadata():
    async with Client(_make_server()) as client:
        resources = await client.list_resources()

    matching = [r for r in resources if str(r.uri) == RESOURCE_URI]
    assert len(matching) == 1
    resource = matching[0]
    assert "extraction guidelines" in resource.name.lower()
    # #687 acceptance: the resource exposes a version identifier.
    # FastMCP carries it in meta.fastmcp.version (machine-readable, and
    # usable for read_resource(uri, version=...) pinning).
    assert resource.meta["fastmcp"]["version"] == "1.0"
    assert resource.mimeType == "text/markdown"


@pytest.mark.asyncio
async def test_resource_is_registered_on_the_active_server_instance():
    """The resource must be registered on src.main's mcp instance.

    This server does not use the dynamic loader; registering on any
    other FastMCP instance (e.g. src/core/app.py) silently no-ops.
    """
    import src.main as main_module

    async with Client(main_module.mcp) as client:
        contents = await client.read_resource(RESOURCE_URI)
        assert "Version: 1.0" in contents[0].text


def test_parse_version_reads_version_line():
    assert _parse_version("# Title\n\nVersion: 2.3\n") == "2.3"


def test_parse_version_defaults_when_line_missing():
    assert _parse_version("# Title with no version line\n") == "unknown"


def test_load_guidance_raises_when_file_missing(monkeypatch, tmp_path):
    import src.resources.extraction_guidelines as mod

    monkeypatch.setattr(mod, "_PROMPT_DIR", tmp_path / "host")
    monkeypatch.setattr(mod, "_PROMPT_DIR_CONTAINER", tmp_path / "container")

    with pytest.raises(RuntimeError, match="extraction-guidelines.md not found"):
        _load_guidance()


def test_load_guidance_falls_back_to_container_path(monkeypatch, tmp_path):
    import src.resources.extraction_guidelines as mod

    host_dir = tmp_path / "host"
    container_dir = tmp_path / "container"
    container_dir.mkdir()
    (container_dir / "extraction-guidelines.md").write_text(
        "# MemoryHub Extraction Guidelines\n\nVersion: 9.9\n"
    )
    monkeypatch.setattr(mod, "_PROMPT_DIR", host_dir)
    monkeypatch.setattr(mod, "_PROMPT_DIR_CONTAINER", container_dir)

    text = _load_guidance()
    assert "Version: 9.9" in text
