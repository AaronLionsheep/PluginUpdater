from packaging.version import Version

from updater.check import PluginCheck
from updater.releases import GITHUB, PLUGIN_STORE, Release
from updater.summary import summary_lines
from updater.updates import update_options


def gh(*tags):
    return [
        Release(GITHUB, t, Version(t), f"https://github.com/o/r/{t}.zip") for t in tags
    ]


def store(tag):
    return Release(PLUGIN_STORE, tag, Version(tag), f"https://store.example/{tag}.zip")


def checked(name, installed, store_release=None, github=(), enabled=True):
    """A plugin's check result, with options worked out as a real check would."""
    return PluginCheck(
        plugin_id=f"com.example.{name.lower().replace(' ', '')}",
        name=name,
        installed=installed,
        enabled=enabled,
        repo=None,
        options=update_options(installed, store_release, list(github)),
    )


def test_summary_of_the_test_servers_check():
    """The four updates found on the test server read as expected, with both sources shown for HomeKitLink"""
    results = [
        checked("Domio", "2026.4.14", store("2026.5.3"), gh("v2026.5.3")),
        checked("HomeKitLink Siri", "0.8.05", store("0.8.45"), gh("0.8.53", "0.8.45")),
        checked("MQTT Connector", "2025.0.1", store("2023.2.1"), gh("2023.2.1")),
        checked("MQTT Shims", "2023.2.2", store("2025.0.3"), gh("2025.0.3")),
        checked("SmartRent", "1.1.1", store("1.1.2"), gh("v1.1.2")),
        checked("ShellyNGMQTT", "1.6.2", store("1.6.2"), gh("v1.6.2")),
    ]

    assert summary_lines(results) == [
        "Updates for 4 of 6 plugins:",
        "  Domio 2026.4.14 → 2026.5.3 (minor)",
        "  HomeKitLink Siri 0.8.05 → 0.8.53 (patch); GitHub has 0.8.53, the Plugin Store 0.8.45",
        "  MQTT Shims 2023.2.2 → 2025.0.3 (major)",
        "  SmartRent 1.1.1 → 1.1.2 (patch)",
    ]


def test_several_targets_are_listed_smallest_first():
    """A plugin with patch, minor and major updates lists all three, so the user can pick"""
    results = [checked("Thing", "1.6.2", None, gh("1.6.4", "1.8.1", "2.1.0"))]

    assert (
        summary_lines(results)[1]
        == "  Thing 1.6.2 → 1.6.4 (patch), 1.8.1 (minor), 2.1.0 (major)"
    )


def test_disabled_plugins_are_marked():
    """A disabled plugin's update is listed, marked disabled"""
    results = [checked("Spike", "1.0.0", store("1.0.1"), enabled=False)]

    assert summary_lines(results)[1] == "  Spike (disabled) 1.0.0 → 1.0.1 (patch)"


def test_store_ahead_of_github_shows_both():
    """When the store is ahead, the target is the store's, and both sources are still shown"""
    results = [checked("Thing", "1.0.0", store("1.2.0"), gh("v1.1.0"))]

    assert summary_lines(results)[1] == (
        "  Thing 1.0.0 → 1.2.0 (minor); GitHub has 1.1.0, the Plugin Store 1.2.0"
    )


def test_v_prefix_dropped_from_installed_version():
    """An installed version written with a v prefix reads like the others"""
    results = [checked("Thing", "v1.0.0", None, gh("v1.0.1"))]

    assert summary_lines(results)[1] == "  Thing 1.0.0 → 1.0.1 (patch)"


def test_no_updates():
    """With nothing to update, the summary is one line saying so"""
    results = [checked("Thing", "1.0.0", store("1.0.0")), checked("Other", "2.0.0")]

    assert summary_lines(results) == ["No updates: all 2 plugins are up to date"]


def test_uncomparable_plugins_are_left_out():
    """Plugins whose version can't be compared are counted but not listed; the check already warned about them"""
    results = [
        checked("Odd", "latest", store("1.0.0")),
        checked("Thing", "1.0.0", store("1.0.1")),
    ]

    assert summary_lines(results) == [
        "Updates for 1 of 2 plugins:",
        "  Thing 1.0.0 → 1.0.1 (patch)",
    ]
