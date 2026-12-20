"""The plugins installed on the server, from the PluginInfo objects indigo.server.getPluginList() returns."""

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


def inventory_lines(infos) -> list[str]:
    """
    The inventory as event log lines: a summary, then one line per third-party plugin.

    :param infos: PluginInfos for every installed plugin, built-in ones included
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
        lines.append(
            f"  {info.pluginDisplayName} {version} ({info.pluginId}{state}){problem}{store_text}"
        )
    return lines
