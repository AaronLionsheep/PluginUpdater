"""The GitHub source: a repository's releases, from the GitHub REST API."""

import requests

from updater.releases import GITHUB, Release
from updater.versions import is_stable, parse_version

API_URL = "https://api.github.com"
# One page of the newest releases is plenty to find the latest patch, minor and major release
PER_PAGE = 100
TIMEOUT_SECONDS = 15


class GitHubError(Exception):
    """A repository's releases couldn't be fetched or read."""


def fetch_releases(repo: str, user_agent: str, session=None) -> list:
    """
    Fetch the newest page of a repository's releases.

    :param repo: 'owner/repo'
    :param user_agent: GitHub requires one; name the plugin, never the user
    :param session: a requests.Session to reuse connections across repositories
    :return: the releases as GitHub returns them, newest first
    :raises GitHubError: if GitHub can't be reached or doesn't return a release list
    """
    http = session or requests
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": user_agent,
    }
    try:
        response = http.get(
            f"{API_URL}/repos/{repo}/releases",
            params={"per_page": PER_PAGE},
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise GitHubError(f"couldn't reach GitHub for {repo}: {exc}") from exc
    if response.status_code == 404:
        raise GitHubError(f"{repo} wasn't found on GitHub")
    if response.status_code != 200:
        raise GitHubError(f"GitHub answered {response.status_code} for {repo}")
    try:
        data = response.json()
    except ValueError as exc:
        raise GitHubError(f"GitHub's answer for {repo} isn't JSON") from exc
    if not isinstance(data, list):
        raise GitHubError(f"GitHub's answer for {repo} isn't a release list")
    return data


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

    :param data: the list fetch_releases() returns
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
