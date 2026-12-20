from pytest_indigo import IndigoMock

from updater.store import store_release

# Store releases from PluginInfos with store fields get tests once pytest-indigo's PluginInfo has them.


def test_no_store_fields_gives_no_release(indigo: IndigoMock):
    """A PluginInfo without store fields, as on Indigo versions before 2026.1, gives no store release"""
    assert store_release(indigo.server.getPlugin("com.example.plugin")) is None
