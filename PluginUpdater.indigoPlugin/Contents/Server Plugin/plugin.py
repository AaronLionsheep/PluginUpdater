import indigo  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
from updater.inventory import inventory_lines


class Plugin(indigo.PluginBase):
    def __init__(self, pluginId, pluginDisplayName, pluginVersion, pluginPrefs):
        super().__init__(pluginId, pluginDisplayName, pluginVersion, pluginPrefs)

    def installed_plugins(self) -> list:
        """PluginInfos for every installed plugin, enabled or not, built-in ones included."""
        try:
            return list(indigo.server.getPluginList(includeDisabled=True))
        except TypeError:
            # Which Indigo version added includeDisabled is unknown, so older ones get enabled plugins only
            self.logger.warning(
                "This Indigo version only lists enabled plugins, so disabled ones are left out"
            )
            return list(indigo.server.getPluginList())

    def log_inventory(self, values_dict=None, menu_id=None):
        """Menu item: write the installed plugins to the event log."""
        for line in inventory_lines(self.installed_plugins()):
            self.logger.info(line)
