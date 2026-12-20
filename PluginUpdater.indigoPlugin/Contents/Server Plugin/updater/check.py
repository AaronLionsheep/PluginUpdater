"""A check for updates: every third-party plugin against the Plugin Store and GitHub."""

from dataclasses import dataclass

from updater.github import GitHubClient, GitHubError, fetch_all, parse_releases
from updater.inventory import plugin_repo, third_party
from updater.releases import Release
from updater.store import store_release
from updater.updates import UpdateOptions, update_options


@dataclass(frozen=True)
class PluginCheck:
    """One plugin's result from a check."""

    plugin_id: str
    name: str
    # The installed version as the plugin reports it
    installed: str
    enabled: bool
    repo: str | None
    # None when the installed version can't be parsed, so nothing could be compared
    options: UpdateOptions | None
    # Why GitHub couldn't be checked, if it couldn't; the Plugin Store result still counts
    github_error: str | None = None

    @property
    def has_updates(self) -> bool:
        return self.options is not None and self.options.has_updates


def check_plugins(
    infos, overrides: dict[str, str], client: GitHubClient
) -> list[PluginCheck]:
    """
    Check every third-party plugin for updates.

    GitHub is asked once per repository, longest-unchecked first. A repository GitHub can't answer for still gets
    the Plugin Store's result.

    :param infos: PluginInfos for every installed plugin, built-in ones included
    :param overrides: the user's GitHub repository overrides, by plugin ID
    :return: one result per third-party plugin, sorted by name
    """
    listed = third_party(infos)
    repos = {info.pluginId: plugin_repo(info, overrides) for info in listed}
    fetched = fetch_all(client, [repo for repo in repos.values() if repo])
    results = []
    for info in listed:
        repo = repos[info.pluginId]
        data = fetched.get(repo) if repo else None
        github = parse_releases(data) if isinstance(data, list) else []
        results.append(
            PluginCheck(
                plugin_id=info.pluginId,
                name=info.pluginDisplayName or info.pluginId,
                installed=info.pluginVersion or "",
                enabled=info.isEnabled(),
                repo=repo,
                options=update_options(info.pluginVersion, store_release(info), github),
                github_error=str(data) if isinstance(data, GitHubError) else None,
            )
        )
    return results


def _release_dict(release: Release | None) -> dict | None:
    """A release for the saved check, without its notes, which can be long."""
    if release is None:
        return None
    return {
        "source": release.source,
        "version": release.version_text,
        "download_url": release.download_url,
    }


def check_dict(checked_at: str, results: list[PluginCheck]) -> dict:
    """
    A check's results as JSON-ready data, for the plugin's data folder.

    :param checked_at: when the check ran, as an ISO 8601 time
    """
    plugins = []
    for result in results:
        options = result.options
        plugins.append(
            {
                "plugin_id": result.plugin_id,
                "name": result.name,
                "installed": result.installed,
                "enabled": result.enabled,
                "repo": result.repo,
                "github_error": result.github_error,
                "comparable": options is not None,
                "targets": {
                    label: _release_dict(release)
                    for label, release in options.targets()
                }
                if options
                else {},
                "store_latest": _release_dict(options.store_latest)
                if options
                else None,
                "github_latest": _release_dict(options.github_latest)
                if options
                else None,
            }
        )
    return {
        "checked_at": checked_at,
        "pending": sum(1 for r in results if r.has_updates),
        "plugins": plugins,
    }
