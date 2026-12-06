"""SVG Banner renderer module for EL-STRIX."""

import os
import re
from typing import Any

from config_loader import ConfigLoader
from exceptions import ELSTRIXError
from logger import logger
from paths import PathManager
from utils import ensure_dir
from utils.json_helpers import load_json

# Type alias for styled SVG text spans: (text, fill_color, optional_href)
TextPart = tuple[str, str] | tuple[str, str, str | None]


class SVGRenderer:
    """Complete SVG Profile Rendering Engine (Phase 05).

    Renders a neofetch-style terminal banner with ASCII art on the left
    and profile data on the right. The SVG uses a unified base typography
    and shared horizontal boundaries across every section.
    """

    BANNER_WIDTH = 1860
    LEFT_MARGIN = 20
    RIGHT_MARGIN = 35
    CONTENT_RIGHT_X = BANNER_WIDTH - RIGHT_MARGIN  # 1825
    RIGHT_PANEL_X = 716
    RIGHT_PANEL_COLS = 72
    FULL_WIDTH_COLS = 117
    BASE_FONT_SIZE = 28
    BASE_FONT_FAMILY = "Consolas, 'Courier New', monospace"
    LINE_HEIGHT = 42
    PROJECT_INDENT_X = 50
    DESCRIPTION_WRAP_CHARS = 112

    def __init__(self, output_dir: str | None = None) -> None:
        """Initialize the SVGRenderer with configuration and processed stats."""
        self.output_dir = output_dir or str(PathManager.ASSET_SVG_DIR)
        ensure_dir(self.output_dir)

        self.width = self.BANNER_WIDTH
        self.font_family = self.BASE_FONT_FAMILY

        try:
            self.configs = ConfigLoader.load_all()
        except (ELSTRIXError, OSError, ValueError) as e:
            logger.error(f"Failed to load configurations in Renderer: {e}")
            self.configs = {"theme": {}, "profile": {}, "skills": {}}

        self.profile: dict[str, Any] = self.configs.get("profile", {})

        # Stats are generated in Phase 03/02, available in generated/stats
        stats_file = PathManager.GENERATED_STATS_DIR / "processed_statistics.json"
        if stats_file.exists():
            loaded_stats = load_json(stats_file)
            self.stats: dict[str, Any] = loaded_stats if isinstance(loaded_stats, dict) else {}
        else:
            logger.warning("Processed statistics not found. Rendering with empty stats.")
            self.stats = {}

    @staticmethod
    def _escape_xml(text: str) -> str:
        """Escape XML special characters for safe SVG text and attributes."""
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    def _get_ascii_svg_content(self, mode: str) -> tuple[str, float]:
        """Extract the <g class='ascii-text'> content from the generated avatar SVG, and its height."""
        ascii_path = PathManager.GENERATED_SVG_DIR / f"avatar_{mode}.svg"
        if not ascii_path.exists():
            logger.warning(f"ASCII SVG not found at {ascii_path}. Panel will be empty.")
            return "", 0.0

        try:
            with open(ascii_path, "r", encoding="utf-8") as f:
                content = f.read()

            match = re.search(r'height="([0-9.]+)"', content)
            height = float(match.group(1)) if match else 0.0

            start_tag = '<g class="ascii-text">'
            start_idx = content.find(start_tag)
            if start_idx == -1:
                return "", height

            end_idx = content.find("</g>", start_idx)
            if end_idx == -1:
                return "", height

            return content[start_idx + len(start_tag) : end_idx], height
        except (OSError, ValueError) as e:
            logger.error(f"Error reading ASCII SVG content: {e}")
            return "", 0.0

    def _render_spans(self, parts: list[TextPart], strip_trailing: bool = False) -> str:
        """Render a sequence of text spans, optionally wrapping linked spans in <a>."""
        spans = ""
        for part in parts:
            text = part[0]
            color = part[1]
            href = part[2] if len(part) > 2 else None
            if strip_trailing:
                text = text.rstrip()
            esc_text = self._escape_xml(text)
            tspan = f'<tspan fill="{color}">{esc_text}</tspan>'
            if href and href.startswith(("https://", "http://", "mailto:")):
                esc_href = self._escape_xml(href)
                spans += f'<a href="{esc_href}" target="_blank">{tspan}</a>'
            else:
                spans += tspan
        return spans

    def _render_line(
        self,
        parts: list[TextPart],
        y: int,
        font_size: int | None = None,
        right_align_index: int = -1,
        right_x: int = 0,
        left_x: int = 0,
        bold: bool = False,
    ) -> str:
        """Render a single line of terminal text with multiple colored spans."""
        size = font_size if font_size is not None else self.BASE_FONT_SIZE
        weight_attr = ' font-weight="700"' if bold else ""
        svg = ""
        left_parts = parts[:right_align_index] if right_align_index != -1 else parts
        if left_parts:
            svg += (
                f'<text x="{left_x}" y="{y}" xml:space="preserve" '
                f'font-size="{size}"{weight_attr}>'
            )
            svg += self._render_spans(left_parts)
            svg += "</text>\n"

        if right_align_index != -1 and right_x > 0:
            right_parts = parts[right_align_index:]
            svg += (
                f'<text x="{right_x}" y="{y}" text-anchor="end" '
                f'xml:space="preserve" font-size="{size}"{weight_attr}>'
            )
            svg += self._render_spans(right_parts, strip_trailing=True)
            svg += "</text>\n"

        return svg

    @staticmethod
    def _wrap_text(text: str, max_chars: int) -> list[str]:
        """Wrap text cleanly on word boundaries without exceeding max_chars."""
        words = text.split()
        if not words:
            return []
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            if len(current) + 1 + len(word) <= max_chars:
                current += " " + word
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    @staticmethod
    def _dots(key: str, val: str, total: int = 50) -> str:
        """Return a dot-padded string that right-aligns val at column total."""
        n = total - len(key) - len(val) - 5
        n = max(n, 2)
        return "." * n

    @staticmethod
    def _dashes(title: str, total: int = 50) -> str:
        """Return dashes to fill the rest of a section header line."""
        n = total - len(title)
        n = max(n, 0)
        return "\u2500" * n

    @staticmethod
    def _get_theme_palette(theme_colors: dict[str, str], mode: str) -> dict[str, str]:
        """Resolve theme colors for dark or light mode with safe defaults."""
        if mode == "dark":
            text_main = theme_colors.get("text_main", "#c9d1d9")
            return {
                "bg": theme_colors.get("background", "#0d1117"),
                "text_main": text_main,
                "text_dim": theme_colors.get("text_dim", "#4d5566"),
                "text_key": theme_colors.get("text_key", "#e3b341"),
                "text_val": theme_colors.get("text_val", "#79c0ff"),
                "text_green": theme_colors.get("text_green", "#7ee787"),
                "ascii": theme_colors.get("ascii", text_main),
            }
        text_main = theme_colors.get("text_main", "#24292f")
        return {
            "bg": theme_colors.get("background", "#ffffff"),
            "text_main": text_main,
            "text_dim": theme_colors.get("text_dim", "#8b949e"),
            "text_key": theme_colors.get("text_key", "#b08800"),
            "text_val": theme_colors.get("text_val", "#0969da"),
            "text_green": theme_colors.get("text_green", "#1a7f37"),
            "ascii": theme_colors.get("ascii", text_main),
        }

    def _render_right_panel(self, palette: dict[str, str]) -> tuple[str, int]:
        """Render the right-side terminal header, role, skills, and contact blocks."""
        right_svg = ""
        y = 30
        lh = self.LINE_HEIGHT
        panel_cols = self.RIGHT_PANEL_COLS

        text_main = palette["text_main"]
        text_dim = palette["text_dim"]
        text_key = palette["text_key"]
        text_val = palette["text_val"]

        # Header
        header_text = f"{self.profile.get('terminal_header', 'user@terminal')} "
        right_svg += self._render_line(
            [
                (header_text, text_main),
                (self._dashes(header_text, panel_cols), text_dim),
            ],
            y,
            bold=True,
        )
        y += lh

        # Concise professional identity line (if configured)
        role_text = self.profile.get("role", "")
        if role_text:
            right_svg += self._render_line([(role_text, text_val)], y, bold=True)
            y += lh

        # Technical Skills & Status
        tech_stack = self.profile.get("tech_stack", [])
        for item in tech_stack:
            key = item.get("name", "")
            val = item.get("value", "")
            if not key or not val:
                continue
            dots = self._dots(key, val, panel_cols)
            right_svg += self._render_line(
                [
                    (". ", text_dim),
                    (f"{key}: ", text_key),
                    (f"{dots} ", text_dim),
                    (val, text_main),
                ],
                y,
            )
            y += lh

        # Contact
        right_svg += self._render_line(
            [
                ("- Contact ", text_main),
                (self._dashes("- Contact ", panel_cols), text_dim),
            ],
            y,
            bold=True,
        )
        y += lh

        username = self.profile.get("username", "")
        email = self.profile.get("email", "")
        contacts: list[tuple[str, str, str | None]] = [
            ("Portfolio", self.profile.get("portfolio", ""), self.profile.get("portfolio_url")),
            ("LinkedIn", self.profile.get("linkedin", ""), self.profile.get("linkedin_url")),
            ("GitHub", username, f"https://github.com/{username}" if username else None),
            ("Email", email, f"mailto:{email}" if email else None),
            ("Location", self.profile.get("location", ""), None),
        ]

        for key, val, href in contacts:
            if not val:
                continue
            dots = self._dots(key, val, panel_cols)
            right_svg += self._render_line(
                [
                    (". ", text_dim),
                    (f"{key}: ", text_key),
                    (f"{dots} ", text_dim),
                    (val, text_val if href else text_main, href),
                ],
                y,
            )
            y += lh

        return right_svg, y

    def _render_featured_projects(self, palette: dict[str, str], start_y: int) -> tuple[str, int]:
        """Render the full-width Featured Projects block."""
        svg = ""
        y = start_y
        lh = self.LINE_HEIGHT

        text_main = palette["text_main"]
        text_dim = palette["text_dim"]
        text_key = palette["text_key"]
        text_val = palette["text_val"]
        text_green = palette["text_green"]

        svg += self._render_line(
            [
                ("- Featured Projects ", text_main),
                (self._dashes("- Featured Projects ", self.FULL_WIDTH_COLS), text_dim),
            ],
            y,
            bold=True,
        )
        y += lh

        projects = self.profile.get("featured_projects", [])
        full_right_x = self.CONTENT_RIGHT_X - self.LEFT_MARGIN
        for proj in projects:
            name = proj.get("name", "")
            status = proj.get("status", "")
            description = proj.get("description", "")
            stack = proj.get("stack", "")
            url = proj.get("url", "")

            if not name:
                continue

            status_badge = f"[{status}]" if status else ""
            if status_badge:
                status_color = text_green if status.lower() == "released" else text_val
                dots = self._dots(name, status_badge, self.FULL_WIDTH_COLS)
                svg += self._render_line(
                    [
                        (". ", text_dim),
                        (f"{name}: ", text_key, url or None),
                        (f"{dots} ", text_dim),
                        (status_badge, status_color),
                    ],
                    y,
                    bold=True,
                )
            else:
                svg += self._render_line(
                    [
                        (". ", text_dim),
                        (name, text_key, url or None),
                    ],
                    y,
                    bold=True,
                )

            if description:
                for desc_line in self._wrap_text(description, self.DESCRIPTION_WRAP_CHARS):
                    y += lh
                    svg += self._render_line(
                        [(desc_line, text_main)],
                        y,
                        left_x=self.PROJECT_INDENT_X,
                    )

            if stack or url:
                y += lh
                meta_parts: list[TextPart] = []
                if stack:
                    meta_parts.append(("Stack: ", text_dim))
                    meta_parts.append((stack, text_main))
                if url:
                    repo_label = url.replace("https://github.com/", "")
                    right_idx = len(meta_parts)
                    meta_parts.append((f"[Repo: {repo_label}]", text_val, url))
                    svg += self._render_line(
                        meta_parts,
                        y,
                        right_align_index=right_idx,
                        right_x=full_right_x,
                        left_x=self.PROJECT_INDENT_X,
                    )
                else:
                    svg += self._render_line(
                        meta_parts,
                        y,
                        left_x=self.PROJECT_INDENT_X,
                    )

            y += lh + 6

        return svg, y

    def _render_github_stats(self, palette: dict[str, str], start_y: int) -> tuple[str, int]:
        """Render the full-width GitHub Stats block without LOC."""
        svg = ""
        y = start_y
        lh = self.LINE_HEIGHT

        text_main = palette["text_main"]
        text_dim = palette["text_dim"]
        text_key = palette["text_key"]

        svg += self._render_line(
            [
                ("- GitHub Stats ", text_main),
                (self._dashes("- GitHub Stats ", self.FULL_WIDTH_COLS), text_dim),
            ],
            y,
            bold=True,
        )
        y += lh

        repo_stats = self.stats.get("repositories", {})
        repo_cnt = int(repo_stats.get("repository_count", 0))
        public_cnt = int(repo_stats.get("public_repository_count", 0))
        private_cnt = int(repo_stats.get("private_repository_count", 0))
        stars = int(self.stats.get("stars", {}).get("total_stars", 0))
        commits = int(self.stats.get("commits", {}).get("total_commits", 0))
        contributions = int(self.stats.get("contributions", {}).get("total_contributions", 0))
        pr_stats = self.stats.get("pull_requests", {})
        prs = int(pr_stats.get("total_pull_requests", 0))
        merged_prs = int(pr_stats.get("merged_pull_requests", 0))
        current_streak = int(self.stats.get("contributions", {}).get("current_streak", 0))
        longest_streak = int(self.stats.get("contributions", {}).get("longest_streak", 0))
        followers = int(self.stats.get("profile", {}).get("total_followers", 0))

        repo_scope = (
            f"{{Public: {public_cnt:,}, Private: {private_cnt:,}}}"
            if private_cnt > 0
            else f"{{Public: {public_cnt:,}}}"
        )
        repo_cnt_str = f"{repo_cnt:,}"
        stars_str = f"{stars:,}"
        commits_str = f"{commits:,}"
        contrib_str = f"{contributions:,}"
        prs_str = f"{prs:,}"
        merged_str = f"{{Merged: {merged_prs:,}}}"
        curr_streak_str = f"{current_streak:,} days"
        long_streak_str = f"{{Longest: {longest_streak:,} days}}"
        followers_str = f"{followers:,}"

        left_col = self.FULL_WIDTH_COLS // 2  # 58
        right_col = self.FULL_WIDTH_COLS - left_col - 2  # 57 (with "| ")

        d1 = max(left_col - len(". Repositories: ") - 1 - len(f"{repo_cnt_str} {repo_scope} "), 2)
        d2 = max(right_col - len("Stars Earned: ") - 1 - len(stars_str), 2)
        svg += self._render_line(
            [
                (". ", text_dim),
                ("Repositories: ", text_key),
                ("." * d1 + " ", text_dim),
                (f"{repo_cnt_str} ", text_main),
                (f"{repo_scope} ", text_key),
                ("| ", text_dim),
                ("Stars Earned: ", text_key),
                ("." * d2 + " ", text_dim),
                (stars_str, text_main),
            ],
            y,
        )
        y += lh

        contrib_note = f"{{Contributions: {contrib_str}}}"
        d1 = max(left_col - len(". Commits: ") - 1 - len(f"{commits_str} {contrib_note} "), 2)
        d2 = max(right_col - len("Pull Requests: ") - 1 - len(f"{prs_str} {merged_str}"), 2)
        svg += self._render_line(
            [
                (". ", text_dim),
                ("Commits: ", text_key),
                ("." * d1 + " ", text_dim),
                (f"{commits_str} ", text_main),
                (f"{contrib_note} ", text_key),
                ("| ", text_dim),
                ("Pull Requests: ", text_key),
                ("." * d2 + " ", text_dim),
                (f"{prs_str} ", text_main),
                (merged_str, text_key),
            ],
            y,
        )
        y += lh

        d1 = max(
            left_col - len(". Current Streak: ") - 1 - len(f"{curr_streak_str} {long_streak_str} "),
            2,
        )
        d2 = max(right_col - len("Followers: ") - 1 - len(followers_str), 2)
        svg += self._render_line(
            [
                (". ", text_dim),
                ("Current Streak: ", text_key),
                ("." * d1 + " ", text_dim),
                (f"{curr_streak_str} ", text_main),
                (f"{long_streak_str} ", text_key),
                ("| ", text_dim),
                ("Followers: ", text_key),
                ("." * d2 + " ", text_dim),
                (followers_str, text_main),
            ],
            y,
        )
        y += lh

        return svg, y

    def render(self) -> None:
        """Execute the dynamic layout engine and render light and dark SVGs."""
        logger.info("--- PHASE 05: SVG RENDERER STARTED ---")

        for mode in ["light", "dark"]:
            logger.info(f"Generating {mode} theme layout...")

            theme_colors = self.configs.get("theme", {}).get(mode, {})
            palette = self._get_theme_palette(theme_colors, mode)
            ascii_content, ascii_height = self._get_ascii_svg_content(mode)

            right_svg, y = self._render_right_panel(palette)

            # Ensure Y coordinate is safely below the left ASCII avatar before full width panels
            y = max(y, int(ascii_height) + 40)

            projects_svg, y = self._render_featured_projects(palette, y)
            stats_svg, y = self._render_github_stats(palette, y)
            full_width_svg = projects_svg + stats_svg

            final_height = max(y + 20, int(ascii_height) + 40, 500)
            right_x = self.RIGHT_PANEL_X
            left_x = self.LEFT_MARGIN

            svg = f'''<svg xmlns="http://www.w3.org/2000/svg"
     viewBox="0 0 {self.width} {final_height}"
     width="{self.width}" height="{final_height}">

  <!-- Background -->
  <rect width="100%" height="100%" fill="{palette['bg']}" rx="10"/>

  <style>
    text {{
      font-family: {self.font_family};
      white-space: pre;
    }}
    a {{
      text-decoration: none;
    }}
    a:hover tspan {{
      text-decoration: underline;
    }}
    .ascii {{
      font-family: {self.font_family};
      font-size: 14px;
      font-weight: 700;
      fill: {palette['ascii']};
      white-space: pre;
    }}
  </style>

  <!-- Left Panel: ASCII Avatar -->
  <g transform="translate(10, 20)">
    <g class="ascii">
      {ascii_content}
    </g>
  </g>

  <!-- Right Panel: Profile Data -->
  <g transform="translate({right_x}, 20)">
    {right_svg}
  </g>

  <!-- Full Width Panel: Featured Projects & GitHub Stats -->
  <g transform="translate({left_x}, 20)">
    {full_width_svg}
  </g>
</svg>'''

            output_path = os.path.join(self.output_dir, f"{mode}.svg")
            try:
                with open(output_path, "w", encoding="utf-8") as f:
                    f.write(svg)
                logger.info(f"Rendered dynamic SVG layout: {output_path}")
            except Exception as e:
                logger.error(f"Failed to write SVG {mode}: {e}")
                raise ELSTRIXError(f"Failed to write SVG {mode}: {e}") from e

        logger.info("--- PHASE 05 COMPLETED ---")


if __name__ == "__main__":
    PathManager.ensure_directories()
    renderer = SVGRenderer()
    renderer.render()
