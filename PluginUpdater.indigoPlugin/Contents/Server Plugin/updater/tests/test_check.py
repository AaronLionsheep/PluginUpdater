import json

from packaging.version import Version

from updater.check import PluginCheck, check_dict
from updater.releases import GITHUB, PLUGIN_STORE, Release
from updater.updates import update_options

# check_plugins() takes PluginInfo objects. It gets tests once pytest-indigo's PluginInfo has the fields it reads.

CHECKED_AT = "2026-12-20T15:00:00+00:00"


def release(source, tag, notes="long notes"):
    return Release(source, tag, Version(tag), f"https://example.com/{tag}.zip", notes)


def result(plugin_id, installed, store=None, github=(), **kwargs):
    """One plugin's check result, with options worked out as a real check would."""
    return PluginCheck(
        plugin_id=plugin_id,
        name=kwargs.pop("name", plugin_id.rsplit(".", 1)[-1]),
        installed=installed,
        enabled=kwargs.pop("enabled", True),
        repo=kwargs.pop("repo", None),
        options=update_options(installed, store, list(github)),
        **kwargs,
    )


def test_has_updates():
    """A plugin has updates when either source offers a newer stable release"""
    assert result(
        "com.example.a", "1.0.0", store=release(PLUGIN_STORE, "1.1.0")
    ).has_updates
    assert not result(
        "com.example.b", "1.1.0", store=release(PLUGIN_STORE, "1.1.0")
    ).has_updates


def test_unparseable_installed_version_has_no_updates():
    """A plugin whose version can't be compared never counts as having updates"""
    checked = result("com.example.a", "latest", store=release(PLUGIN_STORE, "1.0.0"))

    assert checked.options is None
    assert not checked.has_updates


def test_check_dict_records_targets_and_both_sources():
    """The saved check lists each plugin's targets and each source's latest, without release notes"""
    homekitlink = result(
        "com.example.hkl",
        "0.8.05",
        store=release(PLUGIN_STORE, "0.8.45"),
        github=[release(GITHUB, "0.8.53")],
        repo="Ghawken/HomeKitLink-Siri",
    )

    data = check_dict(CHECKED_AT, [homekitlink])

    assert data["checked_at"] == CHECKED_AT
    assert data["pending"] == 1
    assert data["plugins"] == [
        {
            "plugin_id": "com.example.hkl",
            "name": "hkl",
            "installed": "0.8.05",
            "enabled": True,
            "repo": "Ghawken/HomeKitLink-Siri",
            "github_error": None,
            "comparable": True,
            "targets": {
                "patch": {
                    "source": GITHUB,
                    "version": "0.8.53",
                    "download_url": "https://example.com/0.8.53.zip",
                }
            },
            "store_latest": {
                "source": PLUGIN_STORE,
                "version": "0.8.45",
                "download_url": "https://example.com/0.8.45.zip",
            },
            "github_latest": {
                "source": GITHUB,
                "version": "0.8.53",
                "download_url": "https://example.com/0.8.53.zip",
            },
        }
    ]
    assert "notes" not in json.dumps(data)


def test_check_dict_counts_only_plugins_with_updates():
    """The pending count leaves out up-to-date plugins and those that couldn't be compared"""
    results = [
        result("com.example.a", "1.0.0", store=release(PLUGIN_STORE, "1.1.0")),
        result("com.example.b", "1.1.0", store=release(PLUGIN_STORE, "1.1.0")),
        result("com.example.c", "", store=release(PLUGIN_STORE, "1.0.0")),
    ]

    data = check_dict(CHECKED_AT, results)

    assert data["pending"] == 1
    assert [p["comparable"] for p in data["plugins"]] == [True, True, False]
    assert data["plugins"][2]["targets"] == {}
    assert data["plugins"][2]["store_latest"] is None


def test_check_dict_keeps_github_errors_and_disabled_state():
    """A GitHub error and a disabled plugin are recorded, so later steps can explain them"""
    checked = result(
        "com.example.a",
        "1.0.0",
        enabled=False,
        repo="owner/a",
        github_error="owner/a wasn't found on GitHub",
    )

    plugin = check_dict(CHECKED_AT, [checked])["plugins"][0]

    assert plugin["enabled"] is False
    assert plugin["github_error"] == "owner/a wasn't found on GitHub"


def test_check_dict_is_json():
    """The saved check can be written as JSON"""
    data = check_dict(
        CHECKED_AT,
        [result("com.example.a", "1.0.0", github=[release(GITHUB, "2.0.0")])],
    )

    assert json.loads(json.dumps(data)) == data
