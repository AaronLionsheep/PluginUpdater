import pytest

from updater.inventory import is_built_in

# third_party() and inventory_lines() take PluginInfo objects. They get tests once pytest-indigo's PluginInfo has
# pluginDisplayName, pluginVersion and isEnabled(), and its getPluginList() takes includeDisabled.


@pytest.mark.parametrize(
    "plugin_id",
    [
        "com.indigodomo.webserver",
        "com.indigodomo.indigoserver",
        "com.indigodomo.indigoplugin.alexa",
        "com.perceptiveautomation.indigoplugin.zwave",
        "com.IndigoDomo.Example",
    ],
)
def test_built_in_ids(plugin_id):
    """IDs of the server's built-in plugins count as built in, whatever their case"""
    assert is_built_in(plugin_id)


@pytest.mark.parametrize(
    "plugin_id",
    [
        "com.lionsheeptechnology.PluginUpdater",
        "com.flyingdiver.indigoplugin.mqtt",
        "indigodomo.example",
        "com.indigodomoextra.plugin",
    ],
)
def test_third_party_ids(plugin_id):
    """Only IDs under Indigo's own prefixes count as built in"""
    assert not is_built_in(plugin_id)
