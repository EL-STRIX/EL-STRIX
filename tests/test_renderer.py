"""Tests for SVGRenderer module."""

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../scripts")))

from exceptions import ELSTRIXError
from renderer import SVGRenderer


def test_dots_and_dashes() -> None:
    """Test helper functions _dots and _dashes."""
    dots = SVGRenderer._dots("Key", "Value", total=20)
    assert isinstance(dots, str)
    assert len(dots) >= 2
    assert set(dots) == {"."}

    dashes = SVGRenderer._dashes("Header", total=20)
    assert isinstance(dashes, str)
    assert len(dashes) == 14
    assert set(dashes) == {"\u2500"}


def test_render_line_escaping(tmp_path: Path) -> None:
    """Test XML/HTML escaping in _render_line."""
    renderer = SVGRenderer(output_dir=str(tmp_path))
    line = renderer._render_line(
        [("<script>alert('xss')</script>&", "#ffffff")],
        y=50,
    )
    assert "<script>" not in line
    assert "&lt;script&gt;alert('xss')&lt;/script&gt;&amp;" in line


def test_render_line_with_safe_links(tmp_path: Path) -> None:
    """Test that valid URLs render <a> wrappers and unsafe schemes are ignored."""
    renderer = SVGRenderer(output_dir=str(tmp_path))
    safe_line = renderer._render_line(
        [("Finzo", "#e3b341", "https://github.com/EL-STRIX/Finzo")],
        y=50,
    )
    assert '<a href="https://github.com/EL-STRIX/Finzo" target="_blank">' in safe_line

    unsafe_line = renderer._render_line(
        [("Bad", "#e3b341", "javascript:alert(1)")],
        y=50,
    )
    assert "<a " not in unsafe_line


def test_render_execution(mocker, tmp_path: Path) -> None:
    """Test full render loop outputs valid XML SVGs without LOC."""
    out_dir = tmp_path / "svg_out"
    out_dir.mkdir()

    mocker.patch("renderer.PathManager.GENERATED_STATS_DIR", new=tmp_path)
    mocker.patch("renderer.PathManager.GENERATED_SVG_DIR", new=tmp_path)

    renderer = SVGRenderer(output_dir=str(out_dir))
    renderer.stats = {
        "repositories": {
            "repository_count": 8,
            "public_repository_count": 6,
            "private_repository_count": 2,
        },
        "stars": {"total_stars": 23},
        "commits": {"total_commits": 1849},
        "contributions": {
            "total_contributions": 1989,
            "current_streak": 97,
            "longest_streak": 97,
        },
        "pull_requests": {"total_pull_requests": 127, "merged_pull_requests": 109},
        "profile": {"total_followers": 14},
    }
    renderer.render()

    light_svg = out_dir / "light.svg"
    dark_svg = out_dir / "dark.svg"
    assert light_svg.exists()
    assert dark_svg.exists()

    for svg_file in (light_svg, dark_svg):
        content = svg_file.read_text(encoding="utf-8")
        root = ET.fromstring(content)
        text_sizes = {
            elem.attrib.get("font-size")
            for elem in root.iter("{http://www.w3.org/2000/svg}text")
            if "font-size" in elem.attrib
        }
        assert text_sizes == {str(SVGRenderer.BASE_FONT_SIZE)}
        assert "Lines of Code" not in content
        assert "1,849" in content
        assert "{Merged: 109}" in content
        assert "97 days" in content
        assert "Followers:" in content


def test_render_failure_raises_error(mocker, tmp_path: Path) -> None:
    """Test error handling when writing SVG fails."""
    mocker.patch("renderer.PathManager.GENERATED_STATS_DIR", new=tmp_path)
    mocker.patch("renderer.PathManager.GENERATED_SVG_DIR", new=tmp_path)

    renderer = SVGRenderer(output_dir=str(tmp_path))
    mocker.patch("builtins.open", side_effect=OSError("Write permission denied"))

    with pytest.raises(ELSTRIXError):
        renderer.render()
