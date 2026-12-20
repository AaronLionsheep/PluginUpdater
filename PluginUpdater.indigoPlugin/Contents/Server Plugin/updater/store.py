"""The Plugin Store source: Indigo 2026.1 puts the store's data on each PluginInfo, so no store API is called."""

from updater.releases import PLUGIN_STORE, Release
from updater.versions import parse_version


def store_release(info) -> Release | None:
    """
    The newest release the Plugin Store offers that runs on this Indigo version.

    The store gives only its latest version, and it can lag behind GitHub or even the installed version, so callers
    compare it with both. Plugins not in the store have an empty or None version, and Indigo versions before the
    store fields existed have no such attribute; both give None.

    :param info: the plugin's PluginInfo
    :return: the store's release, or None if the store has no usable version
    """
    version_text = getattr(info, "latestCompatibleVers", None)
    version = parse_version(version_text)
    if version is None:
        return None
    return Release(
        source=PLUGIN_STORE,
        version_text=version_text.strip(),
        version=version,
        download_url=getattr(info, "latestCompatibleDownloadURL", None) or "",
        notes=getattr(info, "latestCompatibleWhatsNewDesc", None) or "",
    )
