"""Automation Engine for Git Operations and Change Detection."""

import os
import subprocess
from datetime import UTC, datetime

from exceptions import ELSTRIXError
from logger import logger
from paths import PathManager


class AutomationEngine:
    """Handles git operations, change detection, and automated commits."""

    def __init__(self, branch: str = "main"):
        self.cwd = str(PathManager.ROOT_DIR)
        self.branch = branch
        self.files_to_track = [
            "config/profile.json",
            "config/settings.json",
            "config/theme.json",
            "README.md",
            "assets/svg/light.svg",
            "assets/svg/dark.svg",
            "assets/ascii/matrix.json",
            "assets/image/avatar.png",
            "generated/json/profile.json",
            "generated/json/repos.json",
            "generated/json/contributions.json",
            "generated/json/loc_stats.json",
            "generated/json/pinned_repos.json",
            "generated/json/pull_requests.json",
            "generated/json/issues.json",
            "generated/json/releases.json",
            "generated/json/activity.json",
            "generated/stats/processed_statistics.json",
        ]

    def _run_git(self, args: list[str]) -> tuple[bool, str]:
        """Execute a git command and return its success status and stdout."""
        cmd = ["git"] + args
        try:
            result = subprocess.run(
                cmd,
                cwd=self.cwd,
                capture_output=True,
                text=True,
                check=True,
            )
            return True, result.stdout.strip()
        except subprocess.CalledProcessError as e:
            # We don't want to log error here for things like git diff which might return non-zero
            # Actually git diff returns 0 if no changes, 1 if changes (with --exit-code).
            # If we don't use --exit-code, it returns 0.
            return False, e.stderr.strip() if e.stderr else ""
        except FileNotFoundError:
            raise ELSTRIXError("Git is not installed or not found in system path.")

    def _detect_changes(self) -> list[str]:
        """Detect modified, added, or deleted files."""
        # Add all tracked files explicitly so untracked new files are staged
        # We only want to track changes in our specific files
        changed_files = []
        for file in self.files_to_track:
            file_path = PathManager.ROOT_DIR / file
            if file_path.exists():
                self._run_git(["add", file])
            else:
                self._run_git(["add", "-u", file])

        # Check what is staged
        success, stdout = self._run_git(["diff", "--cached", "--name-only"])
        if success and stdout:
            changed_files = [f for f in stdout.split("\n") if f]

        return changed_files

    def _generate_commit_message(self, changed_files: list[str]) -> str:
        """Generate a meaningful commit message based on changed files."""
        timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

        updates = []
        if "README.md" in changed_files:
            updates.append("Regenerate README")
        if any("svg" in f for f in changed_files):
            updates.append("Update SVG Profile")
        if any("ascii" in f for f in changed_files):
            updates.append("Update Avatar ASCII")
        if any("json" in f or "stats" in f for f in changed_files):
            updates.append("Refresh GitHub Statistics")

        if updates:
            action = ", ".join(updates)
        else:
            action = "Automated Profile Refresh"

        return f"chore: {action} [{timestamp}] [skip ci]"

    def _configure_git(self) -> None:
        """Configure git user and authenticated remote if running in CI or locally."""
        from config_loader import ConfigLoader
        from env import EnvManager

        configs = ConfigLoader.load_all()
        profile = configs.get("profile", {})
        name = profile.get("name", "EL-STRIX")
        email = profile.get("email", "sujaypaul892@gmail.com")

        self._run_git(["config", "user.name", name])
        self._run_git(["config", "user.email", email])

        # If running in GitHub Actions, set remote url with token for authenticated push
        if os.environ.get("GITHUB_ACTIONS") == "true":
            token = (
                os.environ.get("EL_STRIX_TOKEN")
                or os.environ.get("GH_TOKEN")
                or os.environ.get("GITHUB_TOKEN")
            )
            repo = os.environ.get("GITHUB_REPOSITORY")
            if token and repo and not EnvManager._is_placeholder_token(token):
                self._run_git(
                    [
                        "remote",
                        "set-url",
                        "origin",
                        f"https://x-access-token:{token}@github.com/{repo}.git",
                    ]
                )

    def run(self) -> None:
        """Execute the automation pipeline."""
        logger.info("--- PHASE 07: FULL AUTOMATION ENGINE ---")

        try:
            self._configure_git()

            # Detect changes
            logger.info("Detecting file changes...")
            changed_files = self._detect_changes()

            if not changed_files:
                logger.info("No changes detected. Workflow finished successfully.")
                logger.info("--- PHASE 07 COMPLETED ---")
                return

            logger.info(f"Detected changes in: {', '.join(changed_files)}")

            # Commit
            commit_message = self._generate_commit_message(changed_files)
            logger.info(f"Creating commit: {commit_message}")
            success, output = self._run_git(["commit", "-m", commit_message])

            if not success:
                logger.error(f"Failed to create commit: {output}")
                raise ELSTRIXError(f"Git commit failed: {output}")

            # Push
            logger.info("Pushing changes to remote repository...")

            # In GitHub actions, we push to origin main
            success, output = self._run_git(["push", "origin", f"HEAD:{self.branch}"])

            if not success and (
                "rejected" in output or "fetch first" in output or "non-fast-forward" in output
            ):
                logger.warning("Remote contains newer changes. Attempting to pull and rebase...")
                rebase_success, rebase_out = self._run_git(["pull", "--rebase", "-X", "theirs", "origin", self.branch])
                if not rebase_success:
                    logger.error(f"Failed to rebase: {rebase_out}")
                    self._run_git(["rebase", "--abort"])
                    raise ELSTRIXError(f"Git pull rebase failed: {rebase_out}")

                logger.info("Rebase successful. Retrying push...")
                success, output = self._run_git(["push", "origin", f"HEAD:{self.branch}"])

            if not success:
                logger.error(f"Failed to push changes: {output}")
                raise ELSTRIXError(f"Git push failed: {output}")

            logger.info("Successfully pushed changes.")
            logger.info("--- PHASE 07 COMPLETED ---")

        except ELSTRIXError:
            raise
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            logger.error(f"Unexpected error in Automation Engine: {e}")
            raise ELSTRIXError(f"Automation failed: {e}")
