import pytest
import requests
import responses
from packaging.version import Version

from updater.github import (
    GitHubError,
    download_url,
    fetch_releases,
    parse_releases,
)
from updater.releases import GITHUB

URL = "https://api.github.com/repos/owner/repo/releases"
AGENT = "Indigo-PluginUpdater/1.0"


def release(tag, *, draft=False, prerelease=False, assets=(), body="notes"):
    """A release as the GitHub API returns it, with only the fields the plugin reads."""
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "body": body,
        "zipball_url": f"https://api.github.com/repos/owner/repo/zipball/{tag}",
        "assets": [
            {
                "name": name,
                "browser_download_url": f"https://github.com/owner/repo/releases/download/{tag}/{name}",
            }
            for name in assets
        ],
    }


# ---- fetch_releases ----


@responses.activate
def test_fetch_returns_release_list():
    """A 200 with a JSON list is the release list"""
    responses.get(URL, json=[release("v1.0.0")])

    assert [r["tag_name"] for r in fetch_releases("owner/repo", AGENT)] == ["v1.0.0"]


@responses.activate
def test_fetch_sends_github_headers_and_page_size():
    """Requests name the plugin as user agent, ask for the v3 JSON API, and fetch a full page"""
    responses.get(URL, json=[])

    fetch_releases("owner/repo", AGENT)

    request = responses.calls[0].request
    assert request.headers["User-Agent"] == AGENT
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2022-11-28"
    assert "Authorization" not in request.headers
    assert request.params == {"per_page": "100"}


@responses.activate
def test_fetch_uses_the_session():
    """A shared session is used, so connections are reused across repositories"""
    responses.get(URL, json=[])
    session = requests.Session()
    session.headers["X-Test"] = "session"

    fetch_releases("owner/repo", AGENT, session)

    assert responses.calls[0].request.headers["X-Test"] == "session"


@responses.activate
def test_missing_repo():
    """A wrong or deleted repository is reported by name"""
    responses.get(URL, status=404, json={"message": "Not Found"})

    with pytest.raises(GitHubError, match="owner/repo wasn't found"):
        fetch_releases("owner/repo", AGENT)


@pytest.mark.parametrize("status", [403, 429, 500, 502])
@responses.activate
def test_other_http_errors(status):
    """Any status but 200 is an error that names the status"""
    responses.get(URL, status=status)

    with pytest.raises(GitHubError, match=str(status)):
        fetch_releases("owner/repo", AGENT)


@responses.activate
def test_connection_error():
    """A network failure becomes a GitHubError, so one repository can't stop a check"""
    responses.get(URL, body=requests.ConnectionError("no network"))

    with pytest.raises(GitHubError, match="couldn't reach GitHub"):
        fetch_releases("owner/repo", AGENT)


@responses.activate
def test_timeout():
    """A slow GitHub becomes a GitHubError instead of hanging the check"""
    responses.get(URL, body=requests.Timeout("slow"))

    with pytest.raises(GitHubError):
        fetch_releases("owner/repo", AGENT)


@responses.activate
def test_answer_that_is_not_json():
    """An HTML error page from a proxy is reported instead of raising a JSON error"""
    responses.get(URL, body="<html>oops</html>")

    with pytest.raises(GitHubError, match="isn't JSON"):
        fetch_releases("owner/repo", AGENT)


@responses.activate
def test_answer_that_is_not_a_list():
    """A JSON object, such as an error message, isn't a release list"""
    responses.get(URL, json={"message": "something"})

    with pytest.raises(GitHubError, match="isn't a release list"):
        fetch_releases("owner/repo", AGENT)


# ---- download_url ----


def test_prefers_indigo_plugin_zip():
    """The .indigoPlugin.zip asset is the plugin, even when other zips are attached"""
    data = release("v1.0", assets=["source.zip", "Thing.indigoPlugin.zip", "notes.txt"])

    assert download_url(data).endswith("/Thing.indigoPlugin.zip")


def test_asset_names_compare_without_case():
    """Asset names are matched whatever their case"""
    assert download_url(release("v1.0", assets=["Thing.IndigoPlugin.ZIP"])).endswith(
        "/Thing.IndigoPlugin.ZIP"
    )


def test_falls_back_to_any_zip():
    """A release with only a differently named zip uses that zip"""
    assert download_url(release("v1.0", assets=["Thing.zip", "readme.md"])).endswith(
        "/Thing.zip"
    )


def test_falls_back_to_source_zip():
    """A release with no zip assets, like HomeKitLink's, uses GitHub's source zip"""
    assert (
        download_url(release("0.8.53"))
        == "https://api.github.com/repos/owner/repo/zipball/0.8.53"
    )


def test_asset_without_link_is_ignored():
    """An asset with no download link is skipped"""
    data = release("v1.0")
    data["assets"] = [{"name": "Thing.indigoPlugin.zip"}, "not a dict"]

    assert download_url(data).endswith("/zipball/v1.0")


def test_no_link_at_all():
    """A release with no assets and no source zip gives an empty link"""
    assert download_url({"tag_name": "v1.0"}) == ""


# ---- parse_releases ----


def test_parses_stable_releases_newest_first():
    """Releases become GitHub Releases sorted by version, keeping the tag as GitHub writes it"""
    releases = parse_releases(
        [
            release("v1.9.0"),
            release("v1.10.0"),
            release("1.8.5", assets=["X.indigoPlugin.zip"]),
        ]
    )

    assert [r.version_text for r in releases] == ["v1.10.0", "v1.9.0", "1.8.5"]
    assert releases[0].source == GITHUB
    assert releases[0].version == Version("1.10.0")
    assert releases[0].notes == "notes"
    assert releases[2].download_url.endswith("/X.indigoPlugin.zip")


def test_skips_drafts_and_prereleases():
    """Drafts and releases GitHub marks as prereleases aren't offered, as with MQTT Connector 2025.0.1"""
    releases = parse_releases(
        [
            release("2025.0.1", prerelease=True),
            release("2024.0.0", draft=True),
            release("2023.2.1"),
        ]
    )

    assert [r.version_text for r in releases] == ["2023.2.1"]


@pytest.mark.parametrize(
    "tag", ["v2.0.0-beta.1", "2.0.0rc1", "2.0.0.dev1", "latest", "", None, 5]
)
def test_skips_unusable_tags(tag):
    """Prerelease-suffixed and non-version tags are skipped, keeping the rest"""
    data = [release("1.0.0"), release("1.0.0")]
    data[0]["tag_name"] = tag

    assert [r.version_text for r in parse_releases(data)] == ["1.0.0"]


def test_same_version_twice_keeps_first():
    """When '1.4.0' and 'v1.4.0' both exist, the newer listing wins and the version appears once"""
    releases = parse_releases(
        [release("v1.4.0", body="new"), release("1.4.0", body="old")]
    )

    assert [(r.version_text, r.notes) for r in releases] == [("v1.4.0", "new")]


@pytest.mark.parametrize("body", [None, 5])
def test_missing_notes(body):
    """A release without text notes has empty notes"""
    assert parse_releases([release("1.0.0", body=body)])[0].notes == ""


def test_ignores_items_that_are_not_releases():
    """Unexpected entries in the list are skipped instead of raising"""
    assert [r.version_text for r in parse_releases(["x", None, release("1.0.0")])] == [
        "1.0.0"
    ]


def test_empty_list():
    """A repository with no releases has no GitHub releases"""
    assert parse_releases([]) == []
