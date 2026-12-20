def test_plugin_loads(plugin):
    """The plugin starts with the ID and version from Info.plist"""
    assert plugin.pluginId == "com.lionsheeptechnology.PluginUpdater"
    assert plugin.pluginVersion == "0.0.3"
