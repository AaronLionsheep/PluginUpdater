"""The plugins installed on the server, from the PluginInfo objects indigo.server.getPluginList() returns."""

from updater.releases import GITHUB
from updater.repos import github_repo
from updater.store import store_release
from updater.versions import parse_version

# Plugins bundled with Indigo. Their Plugin Store matches can be wrong, and includedWithServer doesn't mark them all.
BUILT_IN_PREFIXES = ("com.indigodomo.", "com.perceptiveautomation.")


def is_built_in(plugin_id: str) -> bool:
    """Whether a plugin ID belongs to a plugin bundled with Indigo."""
    return plugin_id.lower().startswith(BUILT_IN_PREFIXES)


def third_party(infos) -> list:
    """The PluginInfos of plugins not bundled with Indigo, sorted by name."""
    return sorted(
        (info for info in infos if not is_built_in(info.pluginId)),
        key=lambda info: ((info.pluginDisplayName or "").casefold(), info.pluginId),
    )


def plugin_repo(info, overrides: dict[str, str]) -> str | None:
    """A plugin's GitHub repository: the user's override, or the one in its Plugin Store download link."""
    store = store_release(info)
    return github_repo(info.pluginId, store.download_url if store else "", overrides)


def inventory_lines(infos, overrides: dict[str, str]) -> list[str]:
    """
    The inventory as event log lines: a summary, then one line per third-party plugin.

    Each line shows the plugin's GitHub repository, or its store download link when that isn't on GitHub.

    :param infos: PluginInfos for every installed plugin, built-in ones included
    :param overrides: the user's GitHub repository overrides, by plugin ID
    """
    listed = third_party(infos)
    enabled = sum(1 for info in listed if info.isEnabled())
    summary = (
        f"Inventory: {len(listed)} plugins ({enabled} enabled, {len(listed) - enabled} disabled), "
        f"not counting {len(infos) - len(listed)} bundled with Indigo"
    )
    lines = [summary]
    for info in listed:
        state = "" if info.isEnabled() else ", disabled"
        problem = (
            "" if parse_version(info.pluginVersion) else " (version can't be parsed)"
        )
        version = info.pluginVersion or "(no version)"
        store = store_release(info)
        store_text = f"; {store.source} {store.version_text}" if store else ""
        download_url = store.download_url if store else ""
        repo = plugin_repo(info, overrides)
        if repo:
            set_by = " (set by you)" if info.pluginId in overrides else ""
            repo_text = f"; {GITHUB} {repo}{set_by}"
        elif download_url:
            repo_text = f"; store download isn't on {GITHUB}: {download_url}"
        else:
            repo_text = ""
        lines.append(
            f"  {info.pluginDisplayName} {version} ({info.pluginId}{state}){problem}{store_text}{repo_text}"
        )
    return lines
