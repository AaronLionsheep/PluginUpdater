import pytest
from packaging.version import Version

from updater.releases import GITHUB, PLUGIN_STORE, Release
from updater.updates import MAJOR, MINOR, PATCH, update_options


def gh(*tags):
    """GitHub releases, newest first as parse_releases() returns them."""
    releases = [
        Release(
            GITHUB,
            tag,
            Version(tag),
            f"https://github.com/o/r/releases/download/{tag}/X.zip",
        )
        for tag in tags
    ]
    return sorted(releases, key=lambda r: r.version, reverse=True)


def store(tag):
    """The Plugin Store's latest release."""
    return Release(PLUGIN_STORE, tag, Version(tag), f"https://store.example/{tag}.zip")


def texts(options):
    """The targets as (label, version text, source), for compact assertions."""
    return [(label, r.version_text, r.source) for label, r in options.targets()]


def test_patch_minor_and_major_targets():
    """Each target is the newest release that moves that far"""
    options = update_options(
        "1.6.2", None, gh("1.6.3", "1.6.4", "1.7.0", "1.8.1", "2.0.0", "2.1.0")
    )

    assert texts(options) == [
        (PATCH, "1.6.4", GITHUB),
        (MINOR, "1.8.1", GITHUB),
        (MAJOR, "2.1.0", GITHUB),
    ]
    assert options.has_updates


def test_targets_are_listed_once_under_smallest_label():
    """With no newer minor or major, the patch release is listed once, as a patch"""
    options = update_options("1.1.1", None, gh("1.1.2", "1.1.0"))

    assert texts(options) == [(PATCH, "1.1.2", GITHUB)]
    assert options.minor is options.patch is options.major


def test_minor_without_patch():
    """A minor release can be the smallest update when there's no newer patch, as with Domio 2026.4.14"""
    options = update_options(
        "2026.4.14", None, gh("2026.5.3", "2026.5.0", "2026.4.14", "2026.4.13")
    )

    assert options.patch is None
    assert texts(options) == [(MINOR, "2026.5.3", GITHUB)]


def test_major_only():
    """A plugin a major version behind, like MQTT Shims 2023.2.2, gets only a major target"""
    options = update_options("2023.2.2", store("2025.0.3"), gh("2025.0.3", "2023.2.2"))

    assert texts(options) == [(MAJOR, "2025.0.3", GITHUB)]


def test_up_to_date():
    """A plugin at the newest release has nothing to offer"""
    options = update_options("1.6.2", store("1.6.2"), gh("1.6.2", "1.6.1"))

    assert not options.has_updates
    assert options.targets() == []
    assert options.store_latest is None
    assert options.github_latest is None


def test_never_offers_older_store_version():
    """MQTT Connector 2025.0.1 is installed and the store lags at 2023.2.1, so nothing is offered"""
    options = update_options("2025.0.1", store("2023.2.1"), gh("2023.2.1", "2023.2.0"))

    assert not options.has_updates
    assert options.store_latest is None


def test_never_offers_older_or_equal_github_version():
    """Releases at or below the installed version are never targets"""
    options = update_options("1.6.2", None, gh("1.6.2", "1.6.1", "1.5.0"))

    assert options.targets() == []


def test_store_only_plugin_gets_one_target():
    """Without a GitHub repository, the store's latest is the only target, labelled by how far it moves"""
    options = update_options("1.1.1", store("1.2.0"), [])

    assert texts(options) == [(MINOR, "1.2.0", PLUGIN_STORE)]
    assert options.store_latest.version_text == "1.2.0"
    assert options.github_latest is None


def test_sources_that_differ_are_both_kept():
    """HomeKitLink: the store has 0.8.45 and GitHub 0.8.53; both are shown, labelled by source"""
    options = update_options(
        "0.8.05", store("0.8.45"), gh("0.8.53", "0.8.45", "0.8.08")
    )

    assert options.sources_differ
    assert options.store_latest.source == PLUGIN_STORE
    assert options.store_latest.version_text == "0.8.45"
    assert options.github_latest.version_text == "0.8.53"
    assert texts(options) == [(PATCH, "0.8.53", GITHUB)]


def test_store_ahead_of_github():
    """If the store has a newer version than GitHub, the store's release is the target"""
    options = update_options("1.0.0", store("1.2.0"), gh("1.1.0", "1.0.0"))

    assert options.sources_differ
    assert texts(options) == [(MINOR, "1.2.0", PLUGIN_STORE)]
    assert options.github_latest.version_text == "1.1.0"


def test_same_version_in_both_sources_uses_github():
    """When both sources have the version, GitHub's release is used for its digest and notes"""
    options = update_options("2026.4.14", store("2026.5.3"), gh("2026.5.3"))

    assert not options.sources_differ
    assert options.minor.source == GITHUB
    assert options.store_latest.source == PLUGIN_STORE


def test_versions_compare_as_numbers():
    """'v1.6.2' and '1.6.2' are the same release, and 0.8.05 is older than 0.8.45"""
    options = update_options("v1.6.2", store("1.6.2"), gh("v1.6.2"))

    assert not options.has_updates
    assert update_options("0.8.05", store("0.8.45"), []).patch.version_text == "0.8.45"


def test_installed_prerelease_gets_the_release():
    """An installed prerelease is offered the stable release it leads to"""
    options = update_options("1.7.0b1", None, gh("1.7.0", "1.6.9"))

    assert texts(options) == [(PATCH, "1.7.0", GITHUB)]


def test_four_part_versions():
    """A fourth version part counts as a patch-level change"""
    options = update_options("1.6.2.1", None, gh("1.6.2.4", "1.6.2"))

    assert texts(options) == [(PATCH, "1.6.2.4", GITHUB)]


def test_unstable_store_version_is_not_offered():
    """A store version with a prerelease suffix isn't offered, like GitHub prereleases"""
    beta = Release(
        PLUGIN_STORE, "2.0.0b1", Version("2.0.0b1"), "https://store.example/x.zip"
    )

    options = update_options("1.0.0", beta, [])

    assert not options.has_updates
    assert options.store_latest is None


@pytest.mark.parametrize("installed", ["", "latest", None])
def test_unparseable_installed_version(installed):
    """Without a usable installed version nothing can be compared, so there are no options at all"""
    assert update_options(installed, store("1.0.0"), gh("1.0.0")) is None


def test_no_sources():
    """A plugin in neither the store nor GitHub has nothing to offer"""
    options = update_options("1.0.0", None, [])

    assert not options.has_updates
    assert not options.sources_differ
