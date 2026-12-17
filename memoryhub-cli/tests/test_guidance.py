"""Tests for extraction-guidance resolution and embedding (#687)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from memoryhub_cli.guidance import (
    GuidanceInfo,
    load_bundled_guidance,
    parse_guidance_version,
    resolve_guidance,
)


def test_parse_guidance_version_reads_version_line():
    assert parse_guidance_version("# Title\n\nVersion: 2.3\n") == "2.3"


def test_parse_guidance_version_defaults_when_missing():
    assert parse_guidance_version("# Title\n") == "unknown"


def test_bundled_snapshot_matches_canonical_doc():
    """The snapshot shipped with the CLI must be the canonical guidance."""
    repo_root = Path(__file__).resolve().parents[2]
    canonical = (repo_root / "prompts" / "extraction-guidelines.md").read_text()
    bundled = load_bundled_guidance()
    assert bundled.source == "bundled"
    assert bundled.version == "1.0"
    assert bundled.text == canonical


def test_resolve_guidance_prefers_server(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, url, api_key):
            captured["url"] = url
            captured["api_key"] = api_key

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get_extraction_guidelines(self):
            return SimpleNamespace(
                text="# MemoryHub Extraction Guidelines\n\nVersion: 9.9\n",
                version="9.9",
            )

    monkeypatch.setattr("memoryhub.MemoryHubClient", FakeClient)
    info = resolve_guidance("https://memoryhub.example/mcp/", "mh-dev-test")
    assert info.source == "server"
    assert info.version == "9.9"
    assert captured == {
        "url": "https://memoryhub.example/mcp/",
        "api_key": "mh-dev-test",
    }


def test_resolve_guidance_falls_back_to_bundled_on_failure(monkeypatch):
    class FailingClient:
        def __init__(self, url, api_key):
            pass

        async def __aenter__(self):
            raise RuntimeError("server unreachable")

        async def __aexit__(self, *args):
            return None

    monkeypatch.setattr("memoryhub.MemoryHubClient", FailingClient)
    info = resolve_guidance("https://memoryhub.example/mcp/", "mh-dev-test")
    assert info.source == "bundled"
    assert info.version == "1.0"
    # The underlying cause is carried so the user-facing diagnostic does
    # not mask it behind a generic "could not reach the server" message.
    assert info.fetch_error == "RuntimeError: server unreachable"


def test_resolve_guidance_reports_sdk_too_old_for_the_method(monkeypatch):
    """A released SDK without get_extraction_guidelines degrades to the
    bundled snapshot, and the diagnostic says it is an SDK problem."""

    class OldSdkClient:
        def __init__(self, url, api_key):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        # No get_extraction_guidelines attribute — SDK < the version that
        # added it.

    monkeypatch.setattr("memoryhub.MemoryHubClient", OldSdkClient)
    info = resolve_guidance("https://memoryhub.example/mcp/", "mh-dev-test")
    assert info.source == "bundled"
    assert "AttributeError" in info.fetch_error
    assert "get_extraction_guidelines" in info.fetch_error


def test_resolve_guidance_bundled_when_no_url():
    info = resolve_guidance(None, None)
    assert info.source == "bundled"
    assert info.version == "1.0"
    assert info.fetch_error is None


# ── Rule-file embedding ──────────────────────────────────────────────────────


def _guidance(version="1.0", source="server"):
    return GuidanceInfo(
        text=(
            "# MemoryHub Extraction Guidelines\n\n"
            f"Version: {version}\n\n## Extract\n- rule one\n"
        ),
        version=version,
        source=source,
    )


def test_render_rule_file_embeds_guidance_section():
    from memoryhub_cli.project_config import render_rule_file
    from tests.test_project_config import _choices, build_project_config

    cfg = build_project_config(_choices(session_shape="broad", pattern="eager"))
    out = render_rule_file(cfg, guidance=_guidance())

    assert "## Extraction guidance" in out
    assert '<memoryhub-extraction-guidelines version="1.0" source="server">' in out
    assert "## Extract" in out
    assert "rule one" in out
    # Guidance sits between hygiene and contradiction handling.
    assert out.index("## Memory hygiene") < out.index("## Extraction guidance")
    assert out.index("## Extraction guidance") < out.index("## Contradiction handling")


def test_render_rule_file_without_guidance_has_no_section():
    from memoryhub_cli.project_config import render_rule_file
    from tests.test_project_config import _choices, build_project_config

    cfg = build_project_config(_choices(session_shape="broad", pattern="eager"))
    out = render_rule_file(cfg)
    assert "## Extraction guidance" not in out
    assert "memoryhub-extraction-guidelines" not in out


def test_rewrite_rule_file_embeds_guidance(tmp_path):
    from memoryhub_cli.project_config import rewrite_rule_file
    from tests.test_project_config import _choices, build_project_config

    cfg = build_project_config(_choices(session_shape="broad", pattern="eager"))
    result = rewrite_rule_file(cfg, tmp_path, guidance=_guidance(version="2.0"))
    text = result.rule_path.read_text()
    assert 'version="2.0"' in text
    assert "## Extract" in text
