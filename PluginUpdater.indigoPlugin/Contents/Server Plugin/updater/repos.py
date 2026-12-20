"""Find each plugin's GitHub repository: from a GitHub download link, or from the user's override."""

import json
import re
from urllib.parse import urlsplit

# GitHub user and organization names: letters, digits and single hyphens, at most 39 characters
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_REPO = re.compile(r"[A-Za-z0-9._-]+")


def _owner_repo(owner: str, repo: str) -> str | None:
    """'owner/repo' if both parts are valid GitHub names, otherwise None."""
    repo = repo.removesuffix(".git")
    if not _OWNER.fullmatch(owner) or not _REPO.fullmatch(repo) or repo in (".", ".."):
        return None
    return f"{owner}/{repo}"


def repo_from_url(url) -> str | None:
    """
    The 'owner/repo' a GitHub link points into, or None for any other link.

    Handles repository pages, release asset downloads (github.com/<owner>/<repo>/releases/download/...), source
    archives on github.com and codeload.github.com, and API URLs (api.github.com/repos/<owner>/<repo>/...).
    Signed asset URLs on other GitHub hosts don't name the repository, so they give None.

    :param url: the link; anything that isn't a str gives None
    """
    if not isinstance(url, str):
        return None
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        return None
    host = parts.hostname or ""
    segments = [s for s in parts.path.split("/") if s]
    if host in ("github.com", "www.github.com", "codeload.github.com"):
        names = segments[:2]
    elif host == "api.github.com" and segments[:1] == ["repos"]:
        names = segments[1:3]
    else:
        return None
    return _owner_repo(*names) if len(names) == 2 else None


def parse_repo(text: str) -> str | None:
    """
    Read a repository the user typed: 'owner/repo', 'github.com/owner/repo' or any GitHub link into the repo.

    :return: 'owner/repo', or None if the text doesn't name a GitHub repository
    """
    text = text.strip()
    if "://" in text:
        return repo_from_url(text)
    if text.lower().startswith(("github.com/", "www.github.com/")):
        return repo_from_url(f"https://{text}")
    names = text.rstrip("/").split("/")
    return _owner_repo(*names) if len(names) == 2 else None


def load_overrides(text) -> dict[str, str]:
    """
    The repository overrides saved in plugin preferences, by plugin ID.

    :param text: the saved JSON object; anything unreadable gives no overrides
    """
    try:
        saved = json.loads(text)
    except (TypeError, ValueError):
        return {}
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str)}


def dump_overrides(overrides: dict[str, str]) -> str:
    """The overrides as JSON for plugin preferences, sorted so saves are stable."""
    return json.dumps(overrides, sort_keys=True)


def github_repo(plugin_id: str, download_url, overrides: dict[str, str]) -> str | None:
    """A plugin's repository: the user's override if there is one, otherwise the one in its download link."""
    return overrides.get(plugin_id) or repo_from_url(download_url)


def updated_overrides(
    overrides: dict[str, str], plugin_id: str, repo: str | None, detected: str | None
) -> dict[str, str]:
    """
    The overrides after the user saves a repository for a plugin.

    Saving nothing, or the repository already found in the download link, removes the override, so a later change
    to the store's link still takes effect.

    :param repo: the parsed repository the user entered, or None if they left it empty
    :param detected: the repository found in the plugin's download link, if any
    """
    updated = dict(overrides)
    if repo is None or (detected is not None and repo.lower() == detected.lower()):
        updated.pop(plugin_id, None)
    else:
        updated[plugin_id] = repo
    return updated
