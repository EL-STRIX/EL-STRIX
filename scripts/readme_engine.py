"""README Template Generation Engine."""

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import jinja2
from config_loader import ConfigLoader
from exceptions import ELSTRIXError
from logger import logger
from paths import PathManager
from utils.json_helpers import load_json


class ReadmeEngine:
    """Core engine for generating the README.md from templates and data."""

    def __init__(self) -> None:
        """Initialize the ReadmeEngine."""
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(PathManager.TEMPLATES_DIR)),
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.readme_path = PathManager.ROOT_DIR / "README.md"

    def _extract_existing_last_updated(self) -> str | None:
        """Read the previous 'Last updated:' timestamp from README.md if present."""
        if not self.readme_path.exists():
            return None
        try:
            content = self.readme_path.read_text(encoding="utf-8")
            match = re.search(r"Last updated:\s*([^<\r\n]+)", content)
            if match:
                return match.group(1).strip()
        except OSError:
            return None
        return None

    def _format_timestamp(self, profile_cfg: dict[str, Any]) -> tuple[str, int]:
        """Format current timestamp in configured timezone (default Asia/Kolkata / IST)."""
        tz_name = profile_cfg.get("timezone") or os.environ.get("TZ") or "Asia/Kolkata"
        try:
            user_tz = ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, ValueError):
            user_tz = timezone(timedelta(hours=5, minutes=30))

        local_time = datetime.now(user_tz)
        if tz_name == "Asia/Kolkata" or local_time.utcoffset() == timedelta(hours=5, minutes=30):
            tz_abbr = "IST"
        else:
            tz_abbr = local_time.strftime("%Z") or tz_name

        formatted = local_time.strftime(f"%d %b %Y, %I:%M %p {tz_abbr}")
        return formatted, int(local_time.timestamp())

    def _prepare_data(self, update_timestamp: bool = True) -> dict[str, Any]:
        """Gather all necessary data for the templates."""
        logger.debug("Loading configuration and statistical data for README generation.")

        try:
            configs = ConfigLoader.load_all()
            profile_cfg = configs.get("profile", {})

            stats_path = PathManager.GENERATED_STATS_DIR / "processed_statistics.json"
            stats = load_json(stats_path) if stats_path.exists() else {}
            if not isinstance(stats, dict):
                stats = {}

            profile_stats = stats.get("profile", {})
            repo_stats = stats.get("repositories", {})
            star_stats = stats.get("stars", {})
            fork_stats = stats.get("forks", {})
            lang_stats = stats.get("languages", {})
            contrib_stats = stats.get("contributions", {})
            pr_stats = stats.get("pull_requests", {})

            featured_repos = stats.get("featured_projects", [])

            formatted_time, cache_bust = self._format_timestamp(profile_cfg)
            if update_timestamp:
                last_updated = formatted_time
            else:
                last_updated = self._extract_existing_last_updated() or formatted_time

            context = {
                # Profile & Header
                "name": profile_cfg.get("name", "Unknown"),
                "username": profile_cfg.get("username", "Unknown"),
                "role": profile_cfg.get("role", ""),
                "bio": profile_cfg.get("bio", ""),
                "company": profile_cfg.get("company", ""),
                "location": profile_cfg.get("location", ""),
                "website": profile_cfg.get("website", ""),
                "email": profile_cfg.get("email", ""),
                "linkedin": profile_cfg.get("linkedin", ""),
                "linkedin_url": profile_cfg.get("linkedin_url", ""),
                "portfolio": profile_cfg.get("portfolio", ""),
                "portfolio_url": profile_cfg.get("portfolio_url", ""),
                "tech_stack": profile_cfg.get("tech_stack", []),
                "profile_projects": profile_cfg.get("featured_projects", []),
                # Stats
                "total_repos": repo_stats.get("repository_count", 0),
                "private_repos": repo_stats.get("private_repository_count", 0),
                "total_stars": star_stats.get("total_stars", 0),
                "total_forks": fork_stats.get("total_forks", 0),
                "public_repos": profile_stats.get("total_public_repositories", 0),
                "followers": profile_stats.get("total_followers", 0),
                "following": profile_stats.get("total_following", 0),
                "total_commits": stats.get("commits", {}).get("total_commits", 0),
                "total_contributions": contrib_stats.get("total_contributions", 0),
                "current_streak": contrib_stats.get("current_streak", 0),
                "longest_streak": contrib_stats.get("longest_streak", 0),
                "total_issues": stats.get("issues", {}).get("total_issues", 0),
                "total_prs": pr_stats.get("total_pull_requests", 0),
                "merged_prs": pr_stats.get("merged_pull_requests", 0),
                "total_releases": stats.get("releases", {}).get("total_releases", 0),
                # Languages
                "languages": lang_stats.get("percentage_per_language", {}),
                # Featured Projects (API-selected)
                "featured_repos": featured_repos,
                # Additional context
                "last_updated": last_updated,
                "cache_bust": cache_bust,
            }

            return context
        except Exception as e:
            logger.error(f"Failed to prepare data for README: {e}")
            raise ELSTRIXError(f"Data preparation failed: {e}") from e

    def render(self, update_timestamp: bool = True) -> str:
        """Render the README markdown."""
        try:
            logger.info("Loading README template...")
            template = self.env.get_template("README.template.md")

            logger.info("Rendering README content...")
            try:
                context = self._prepare_data(update_timestamp=update_timestamp)
            except TypeError:
                # Preserve compatibility if _prepare_data is mocked without arguments in tests
                context = self._prepare_data()
            content = template.render(**context)

            if not content.strip():
                raise ELSTRIXError("Rendered README is empty.")

            return content
        except jinja2.TemplateError as e:
            logger.error(f"Template rendering failed: {e}")
            raise ELSTRIXError(f"Template rendering error: {e}") from e
        except ELSTRIXError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error rendering README: {e}")
            raise ELSTRIXError(f"Unexpected error rendering README: {e}") from e

    def save(self, content: str) -> bool:
        """Save the README.md if content has changed."""
        current_content = ""
        if self.readme_path.exists():
            with open(self.readme_path, "r", encoding="utf-8") as f:
                current_content = f.read()

        if current_content == content:
            logger.info("README.md is identical to generated content. Skipping write.")
            return False

        try:
            with open(self.readme_path, "w", encoding="utf-8") as f:
                f.write(content)
            logger.info(f"Successfully generated and updated {self.readme_path}")
            return True
        except OSError as e:
            logger.error(f"Failed to write README.md: {e}")
            raise ELSTRIXError(f"Write failure: {e}") from e

    def run(self, update_timestamp: bool = True) -> None:
        """Execute the README generation pipeline."""
        logger.info("--- PHASE 06: README GENERATOR ENGINE ---")
        try:
            content = self.render(update_timestamp=update_timestamp)
            self.save(content)
            logger.info("--- PHASE 06 COMPLETED ---")
        except ELSTRIXError as e:
            logger.error(f"README Engine Failed: {e}")
            raise


if __name__ == "__main__":
    from logger import setup_logger

    setup_logger()
    engine = ReadmeEngine()
    engine.run()
