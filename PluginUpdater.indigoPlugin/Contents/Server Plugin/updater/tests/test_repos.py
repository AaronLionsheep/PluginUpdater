import pytest

from updater.repos import (
    dump_overrides,
    github_repo,
    load_overrides,
    parse_repo,
    repo_from_url,
    updated_overrides,
)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://github.com/AaronLionsheep/ShellyNGMQTT/releases/download/v1.6.2/ShellyNGMQTT.indigoPlugin.zip",
            "AaronLionsheep/ShellyNGMQTT",
        ),
        (
            "https://github.com/FlyingDiver/Indigo-MQTT/releases/download/2025.0.1/MQTT.Connector.indigoPlugin.zip",
            "FlyingDiver/Indigo-MQTT",
        ),
        (
            "https://github.com/simons-plugins/indigo-domio-plugin/releases/download/v2026.5.3/Domio.indigoPlugin.zip",
            "simons-plugins/indigo-domio-plugin",
        ),
        (
            "https://api.github.com/repos/Ghawken/HomeKitLink-Siri/zipball/0.8.74",
            "Ghawken/HomeKitLink-Siri",
        ),
        ("https://github.com/owner/repo/archive/refs/tags/v1.0.zip", "owner/repo"),
        ("https://github.com/owner/repo/archive/1.0.zip", "owner/repo"),
        ("https://codeload.github.com/owner/repo/zip/refs/tags/v1.0", "owner/repo"),
        ("https://github.com/owner/repo", "owner/repo"),
        ("https://github.com/owner/repo/", "owner/repo"),
        ("https://github.com/owner/repo.git", "owner/repo"),
        ("http://www.github.com/owner/repo", "owner/repo"),
        ("https://GitHub.com/Owner/Repo", "Owner/Repo"),
        ("  https://github.com/owner/repo.name_x-1\n", "owner/repo.name_x-1"),
        ("https://github.com/owner/repo?tab=readme#top", "owner/repo"),
    ],
)
def test_repo_from_github_urls(url, expected):
    """Release assets, source archives and API links all name the repository"""
    assert repo_from_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://www.indigodomo.com/pluginstore/download/123/",
        "https://objects.githubusercontent.com/github-production-release-asset/1234/abcd",
        "https://github.com/owner",
        "https://github.com/",
        "https://api.github.com/users/owner/repos",
        "https://api.github.com/repos/owner",
        "ftp://github.com/owner/repo",
        "github.com/owner/repo",
        "https://github.com/-owner/repo",
        "https://github.com/owner/..",
        "https://github.com/own_er/repo",
        "https://evilgithub.com/owner/repo",
        "https://github.com.example.com/owner/repo",
        "",
        None,
        42,
    ],
)
def test_non_repo_urls(url):
    """Links that aren't into a GitHub repository give no repository instead of a wrong guess"""
    assert repo_from_url(url) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("owner/repo", "owner/repo"),
        ("  owner/repo/ ", "owner/repo"),
        ("owner/repo.git", "owner/repo"),
        ("github.com/owner/repo", "owner/repo"),
        ("GitHub.com/owner/repo", "owner/repo"),
        ("www.github.com/owner/repo/releases", "owner/repo"),
        ("https://github.com/owner/repo/releases/tag/v1.0", "owner/repo"),
    ],
)
def test_parse_typed_repo(text, expected):
    """Users can type owner/repo or paste any link into the repository"""
    assert parse_repo(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "repo",
        "owner/repo/extra",
        "owner repo",
        "/repo",
        "owner/",
        "https://example.com/owner/repo",
    ],
)
def test_parse_typed_repo_rejects_others(text):
    """Text that doesn't name a GitHub repository is rejected, so the dialog can say so"""
    assert parse_repo(text) is None


def test_overrides_round_trip():
    """Overrides saved to preferences load back unchanged"""
    overrides = {"com.example.b": "owner/b", "com.example.a": "owner/a"}

    assert load_overrides(dump_overrides(overrides)) == overrides
    assert dump_overrides(overrides).index("com.example.a") < dump_overrides(
        overrides
    ).index("com.example.b")


@pytest.mark.parametrize("text", ["", None, "not json", "[1, 2]", '"owner/repo"', "{"])
def test_unreadable_overrides_are_empty(text):
    """Missing or damaged saved overrides give none instead of stopping update checks"""
    assert load_overrides(text) == {}


def test_overrides_keep_only_string_entries():
    """An entry with a non-string repository is dropped and the rest are kept"""
    assert load_overrides('{"com.example.a": "owner/a", "com.example.b": 5}') == {
        "com.example.a": "owner/a"
    }


def test_override_wins_over_download_link():
    """A user's override is used even when the download link names another repository"""
    overrides = {"com.example.a": "fork/a"}

    assert (
        github_repo(
            "com.example.a", "https://github.com/owner/a/archive/1.0.zip", overrides
        )
        == "fork/a"
    )


def test_download_link_used_without_override():
    """Without an override, the repository comes from the store's download link"""
    assert (
        github_repo("com.example.a", "https://github.com/owner/a/archive/1.0.zip", {})
        == "owner/a"
    )


def test_no_repo_without_link_or_override():
    """A plugin with neither a GitHub link nor an override isn't checked on GitHub"""
    assert github_repo("com.example.a", "", {}) is None
    assert github_repo("com.example.a", None, {"com.example.b": "owner/b"}) is None


def test_saving_a_repo_adds_an_override():
    """Saving a repository for a plugin with no GitHub link records it"""
    assert updated_overrides({}, "com.example.a", "owner/a", None) == {
        "com.example.a": "owner/a"
    }


def test_saving_a_different_repo_replaces_the_override():
    """Saving again replaces the plugin's earlier override and leaves others alone"""
    overrides = {"com.example.a": "old/a", "com.example.b": "owner/b"}

    assert updated_overrides(overrides, "com.example.a", "new/a", "owner/a") == {
        "com.example.a": "new/a",
        "com.example.b": "owner/b",
    }


def test_saving_empty_removes_the_override():
    """Clearing the field goes back to the repository in the download link"""
    overrides = {"com.example.a": "fork/a"}

    assert updated_overrides(overrides, "com.example.a", None, "owner/a") == {}
    assert overrides == {"com.example.a": "fork/a"}


@pytest.mark.parametrize("repo", ["owner/a", "Owner/A"])
def test_saving_the_detected_repo_removes_the_override(repo):
    """Saving the repository the link already names stores nothing, so later link changes still apply"""
    assert (
        updated_overrides({"com.example.a": "fork/a"}, "com.example.a", repo, "owner/a")
        == {}
    )
