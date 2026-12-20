"""The GitHub source: a repository's releases, from the GitHub REST API."""

import json
import time
from datetime import datetime

import requests

from updater.files import save_json
from updater.releases import GITHUB, Release
from updater.versions import is_stable, parse_version

API_URL = "https://api.github.com"
# One page of the newest releases is plenty to find the latest patch, minor and major release
PER_PAGE = 100
TIMEOUT_SECONDS = 15
# How long to wait after a rate-limit reply that doesn't say when to retry
DEFAULT_WAIT_SECONDS = 60


class GitHubError(Exception):
    """A repository's releases couldn't be fetched or read."""


def slim_release(item: dict) -> dict:
    """The fields of a GitHub release the plugin uses, to keep saved release lists small."""
    assets = [a for a in item.get("assets") or [] if isinstance(a, dict)]
    return {
        "tag_name": item.get("tag_name"),
        "draft": item.get("draft"),
        "prerelease": item.get("prerelease"),
        "body": item.get("body"),
        "zipball_url": item.get("zipball_url"),
        "assets": [
            {k: a.get(k) for k in ("name", "browser_download_url", "digest")}
            for a in assets
        ],
    }


def load_cache(path: str) -> dict:
    """
    The saved release lists, by repository: {"etag": ..., "releases": [...], "checked_at": <epoch seconds>}.

    A missing or damaged file gives an empty cache; the lists are fetched again.
    """
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(saved, dict):
        return {}
    return {
        repo: entry
        for repo, entry in saved.items()
        if isinstance(entry, dict) and isinstance(entry.get("releases"), list)
    }


def save_cache(path: str, cache: dict) -> None:
    """Save the release lists."""
    save_json(path, cache)


def fetch_all(client: "GitHubClient", repos) -> dict:
    """
    Fetch each repository's release list once, longest-unchecked first.

    :return: each repository's release list, or the GitHubError that stopped it
    """
    fetched = {}
    for repo in client.oldest_first(repos):
        try:
            fetched[repo] = client.release_data(repo)
        except GitHubError as exc:
            fetched[repo] = exc
    return fetched


class GitHubClient:
    """
    Fetches release lists from GitHub within its rate limit.

    Each repository's last list is kept with its ETag and sent back as If-None-Match. GitHub answers 304 when the
    list hasn't changed; with a token that answer doesn't count against the rate limit, but without one it does.
    Once the limit is used up, no more requests are sent until it resets, and saved lists are used instead.
    """

    def __init__(
        self,
        user_agent: str,
        token: str = "",
        cache=None,
        session=None,
        clock=time.time,
    ):
        """
        :param user_agent: GitHub requires one; name the plugin, never the user
        :param token: an optional GitHub token, which raises the limit from 60 to 5,000 requests an hour
        :param cache: saved release lists from load_cache(); updated in place
        :param session: a requests.Session to reuse connections across repositories
        :param clock: returns the time in seconds since the epoch
        """
        self.user_agent = user_agent
        self.token = token.strip()
        self.cache = cache if cache is not None else {}
        self.http = session or requests
        self.clock = clock
        # When GitHub will take requests again, as seconds since the epoch; 0 when it isn't limiting
        self.limited_until = 0.0
        # Requests left in the current window, from GitHub's last reply
        self.remaining: int | None = None
        # Repositories answered from a saved list because of the rate limit
        self.stale: list[str] = []

    def oldest_first(self, repos) -> list[str]:
        """
        The repositories in the order to fetch them: never checked first, then those checked longest ago.

        Without a token the rate limit allows 60 requests an hour. Fetching in a fixed order would leave the same
        repositories past the 60th unchecked every time; this order lets them go first the next time.
        """

        def checked_at(repo):
            value = self.cache.get(repo, {}).get("checked_at")
            return value if isinstance(value, (int, float)) else 0

        return sorted(set(repos), key=lambda repo: (checked_at(repo), repo))

    def releases(self, repo: str) -> list[Release]:
        """A repository's stable releases, newest first. See parse_releases()."""
        return parse_releases(self.release_data(repo))

    def release_data(self, repo: str) -> list:
        """
        A repository's release list, from GitHub or, while rate limited, from its saved list.

        :raises GitHubError: if neither GitHub nor a saved list can supply it
        """
        saved = self.cache.get(repo)
        if self.clock() < self.limited_until:
            return self._saved(repo, saved)

        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": self.user_agent,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if saved and saved.get("etag"):
            headers["If-None-Match"] = saved["etag"]
        try:
            response = self.http.get(
                f"{API_URL}/repos/{repo}/releases",
                params={"per_page": PER_PAGE},
                headers=headers,
                timeout=TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise GitHubError(f"couldn't reach GitHub for {repo}: {exc}") from exc

        rate_limited = self._read_rate_limit(response)
        status = response.status_code
        if status == 304 and saved:
            saved["checked_at"] = self.clock()
            return saved["releases"]
        if status in (403, 429) and rate_limited:
            return self._saved(repo, saved)
        if status == 401:
            raise GitHubError(
                "GitHub didn't accept the token in the plugin's preferences"
            )
        if status == 404:
            raise GitHubError(f"{repo} wasn't found on GitHub")
        if status != 200:
            raise GitHubError(f"GitHub answered {status} for {repo}")
        try:
            data = response.json()
        except ValueError as exc:
            raise GitHubError(f"GitHub's answer for {repo} isn't JSON") from exc
        if not isinstance(data, list):
            raise GitHubError(f"GitHub's answer for {repo} isn't a release list")

        releases = [slim_release(item) for item in data if isinstance(item, dict)]
        self.cache[repo] = {
            "etag": response.headers.get("ETag", ""),
            "releases": releases,
            "checked_at": self.clock(),
        }
        return releases

    def limited_until_text(self) -> str:
        """When GitHub will take requests again, as local time, for the event log."""
        return datetime.fromtimestamp(self.limited_until).strftime("%H:%M")

    def _read_rate_limit(self, response) -> bool:
        """
        Note the rate-limit headers, and whether GitHub is refusing requests until later.

        :return: True if no more requests should be sent until limited_until
        """
        headers = response.headers
        now = self.clock()
        remaining = _int(headers.get("X-RateLimit-Remaining"))
        if remaining is not None:
            self.remaining = remaining
        retry_after = _int(headers.get("Retry-After"))
        if retry_after is not None and response.status_code in (403, 429):
            until = now + retry_after
        elif remaining == 0:
            until = _int(headers.get("X-RateLimit-Reset")) or now + DEFAULT_WAIT_SECONDS
        else:
            return False
        self.limited_until = max(self.limited_until, until)
        return True

    def _saved(self, repo: str, saved) -> list:
        if not saved:
            raise GitHubError(
                f"GitHub's rate limit is used up until {self.limited_until_text()}, "
                f"and there's no saved release list for {repo}"
            )
        self.stale.append(repo)
        return saved["releases"]


def _int(value) -> int | None:
    """A header value as an int, or None if it's missing or not a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def download_url(release: dict) -> str:
    """
    The link to download a release: its .indigoPlugin.zip asset, then any .zip asset, then GitHub's source zip.

    Some plugins, such as HomeKitLink, publish no assets, only the source zip.
    """
    assets = [a for a in release.get("assets") or [] if isinstance(a, dict)]
    for suffix in (".indigoplugin.zip", ".zip"):
        for asset in assets:
            url = asset.get("browser_download_url")
            if url and str(asset.get("name", "")).lower().endswith(suffix):
                return url
    return release.get("zipball_url") or ""


def parse_releases(data: list) -> list[Release]:
    """
    The stable releases in a GitHub release list, newest first.

    Drafts, releases GitHub marks as prereleases, tags with a prerelease suffix, and tags that aren't versions are
    skipped. When two tags name the same version, such as "1.4.0" and "v1.4.0", the first one GitHub lists is kept.

    :param data: a release list from GitHubClient.release_data()
    """
    releases: dict = {}
    for item in data:
        if not isinstance(item, dict) or item.get("draft") or item.get("prerelease"):
            continue
        tag = item.get("tag_name")
        version = parse_version(tag)
        if version is None or not is_stable(version) or version in releases:
            continue
        notes = item.get("body")
        releases[version] = Release(
            source=GITHUB,
            version_text=tag.strip(),
            version=version,
            download_url=download_url(item),
            notes=notes if isinstance(notes, str) else "",
        )
    return sorted(releases.values(), key=lambda r: r.version, reverse=True)
