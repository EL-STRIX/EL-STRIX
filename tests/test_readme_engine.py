"""Unit tests for ReadmeEngine."""

import os
import sys
from pathlib import Path

# Add scripts directory to path to allow importing modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../scripts")))

from readme_engine import ReadmeEngine


def test_autoescape_enabled(mocker, tmp_path: Path) -> None:
    """Test that Jinja2 autoescape is enabled to prevent XSS/HTML injection."""
    template_dir = tmp_path / "templates"
    template_dir.mkdir()
    template_file = template_dir / "README.template.md"
    template_file.write_text("Bio: {{ bio }}")

    mocker.patch("readme_engine.PathManager.TEMPLATES_DIR", new=template_dir)
    mocker.patch("readme_engine.PathManager.ROOT_DIR", new=tmp_path)

    engine = ReadmeEngine()

    malicious_payload = "<script>alert(1)</script>"
    mocker.patch.object(engine, "_prepare_data", return_value={"bio": malicious_payload})

    content = engine.render()

    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content
    assert "<script>" not in content


def test_timestamp_preserved_when_data_generation_fails(mocker, tmp_path: Path) -> None:
    """Test that Last updated timestamp is preserved when update_timestamp=False."""
    template_dir = tmp_path / "templates"
    template_dir.mkdir()
    (template_dir / "README.template.md").write_text("Updated: {{ last_updated }}")

    readme_file = tmp_path / "README.md"
    readme_file.write_text("<sub>Last updated: 01 Dec 2026, 09:00 AM IST</sub>", encoding="utf-8")

    mocker.patch("readme_engine.PathManager.TEMPLATES_DIR", new=template_dir)
    mocker.patch("readme_engine.PathManager.ROOT_DIR", new=tmp_path)
    mocker.patch("readme_engine.PathManager.GENERATED_STATS_DIR", new=tmp_path)
    mocker.patch(
        "readme_engine.ConfigLoader.load_all",
        return_value={"profile": {"timezone": "Asia/Kolkata"}},
    )

    engine = ReadmeEngine()
    rendered = engine.render(update_timestamp=False)

    assert rendered == "Updated: 01 Dec 2026, 09:00 AM IST"


def test_timestamp_format_ist(mocker, tmp_path: Path) -> None:
    """Test that timestamp uses clear IST format when timezone is Asia/Kolkata."""
    mocker.patch("readme_engine.PathManager.TEMPLATES_DIR", new=tmp_path)
    mocker.patch("readme_engine.PathManager.ROOT_DIR", new=tmp_path)

    engine = ReadmeEngine()
    formatted, cache_bust = engine._format_timestamp({"timezone": "Asia/Kolkata"})

    assert formatted.endswith(" IST")
    assert isinstance(cache_bust, int)
    assert cache_bust > 0
