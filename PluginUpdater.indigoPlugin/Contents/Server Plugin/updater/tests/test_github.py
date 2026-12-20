import json

import pytest
import requests
import responses
from packaging.version import Version

from updater.github import (
    GitHubClient,
    GitHubError,
    download_url,
    fetch_all,
    load_cache,
    parse_releases,
    save_cache,
    slim_release,
)
from updater.releases import GITHUB

URL = "https://api.github.com/repos/owner/repo/releases"
OTHER_URL = "https://api.github.com/repos/owner/other/releases"
AGENT = "Indigo-PluginUpdater/1.0"
NOW = 1_800_000_000
TOKEN = "github_pat_secret123"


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


def client(token="", cache=None, session=None):
    """A client whose clock is fixed at NOW."""
    return GitHubClient(
        AGENT, token=token, cache=cache, session=session, clock=lambda: NOW
    )


def saved(tag="v1.0.0", etag='W/"abc"'):
    """A cache holding one saved release list for owner/repo."""
    return {"owner/repo": {"etag": etag, "releases": [slim_release(release(tag))]}}


def limit_headers(remaining, reset=NOW + 600):
    """GitHub's rate-limit headers."""
    return {"X-RateLimit-Remaining": str(remaining), "X-RateLimit-Reset": str(reset)}


# ---- GitHubClient: fetching ----


@responses.activate
def test_fetch_returns_release_list():
    """A 200 with a JSON list is the release list"""
    responses.get(URL, json=[release("v1.0.0")])

    assert [r["tag_name"] for r in client().release_data("owner/repo")] == ["v1.0.0"]


@responses.activate
def test_releases_are_parsed():
    """releases() gives the stable releases as Release objects"""
    responses.get(URL, json=[release("v1.0.0"), release("v1.1.0", prerelease=True)])

    assert [r.version_text for r in client().releases("owner/repo")] == ["v1.0.0"]


@responses.activate
def test_fetch_sends_github_headers_and_page_size():
    """Requests name the plugin as user agent, ask for the v3 JSON API, and fetch a full page"""
    responses.get(URL, json=[])

    client().release_data("owner/repo")

    request = responses.calls[0].request
    assert request.headers["User-Agent"] == AGENT
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2022-11-28"
    assert "Authorization" not in request.headers
    assert "If-None-Match" not in request.headers
    assert request.params == {"per_page": "100"}


@responses.activate
def test_fetch_uses_the_session():
    """A shared session is used, so connections are reused across repositories"""
    responses.get(URL, json=[])
    session = requests.Session()
    session.headers["X-Test"] = "session"

    client(session=session).release_data("owner/repo")

    assert responses.calls[0].request.headers["X-Test"] == "session"


@responses.activate
def test_missing_repo():
    """A wrong or deleted repository is reported by name"""
    responses.get(URL, status=404, json={"message": "Not Found"})

    with pytest.raises(GitHubError, match="owner/repo wasn't found"):
        client().release_data("owner/repo")


@pytest.mark.parametrize("status", [403, 429, 500, 502])
@responses.activate
def test_other_http_errors(status):
    """A status that isn't 200 or a rate limit is an error that names the status"""
    responses.get(URL, status=status, headers=limit_headers(30))

    with pytest.raises(GitHubError, match=str(status)):
        client().release_data("owner/repo")


@responses.activate
def test_connection_error():
    """A network failure becomes a GitHubError, so one repository can't stop a check"""
    responses.get(URL, body=requests.ConnectionError("no network"))

    with pytest.raises(GitHubError, match="couldn't reach GitHub"):
        client().release_data("owner/repo")


@responses.activate
def test_timeout():
    """A slow GitHub becomes a GitHubError instead of hanging the check"""
    responses.get(URL, body=requests.Timeout("slow"))

    with pytest.raises(GitHubError):
        client().release_data("owner/repo")


@responses.activate
def test_answer_that_is_not_json():
    """An HTML error page from a proxy is reported instead of raising a JSON error"""
    responses.get(URL, body="<html>oops</html>")

    with pytest.raises(GitHubError, match="isn't JSON"):
        client().release_data("owner/repo")


@responses.activate
def test_answer_that_is_not_a_list():
    """A JSON object, such as an error message, isn't a release list"""
    responses.get(URL, json={"message": "something"})

    with pytest.raises(GitHubError, match="isn't a release list"):
        client().release_data("owner/repo")


# ---- GitHubClient: token ----


@responses.activate
def test_token_is_sent_as_bearer():
    """A token from the preferences is sent to GitHub, without stray whitespace"""
    responses.get(URL, json=[])

    client(token=f"  {TOKEN}\n").release_data("owner/repo")

    assert responses.calls[0].request.headers["Authorization"] == f"Bearer {TOKEN}"


@responses.activate
def test_rejected_token_is_reported_without_the_token():
    """A bad token gives a clear error that never repeats the token"""
    responses.get(URL, status=401, json={"message": "Bad credentials"})

    with pytest.raises(GitHubError, match="didn't accept the token") as error:
        client(token=TOKEN).release_data("owner/repo")
    assert TOKEN not in str(error.value)


# ---- GitHubClient: ETags and saved lists ----


@responses.activate
def test_new_list_is_saved_with_its_etag():
    """A fetched list is saved, slimmed, with GitHub's ETag for the next request"""
    full = release("v1.0.0")
    full["author"] = {"login": "someone"}
    responses.get(URL, json=[full], headers={"ETag": 'W/"abc"'})
    cache = {}

    client(cache=cache).release_data("owner/repo")

    assert cache == {
        "owner/repo": {
            "etag": 'W/"abc"',
            "releases": [slim_release(full)],
            "checked_at": NOW,
        }
    }
    assert "author" not in cache["owner/repo"]["releases"][0]


@responses.activate
def test_saved_etag_is_sent():
    """The saved ETag is sent back, so GitHub can answer 304 when nothing changed"""
    responses.get(URL, status=304)

    client(cache=saved()).release_data("owner/repo")

    assert responses.calls[0].request.headers["If-None-Match"] == 'W/"abc"'


@responses.activate
def test_not_modified_uses_saved_list():
    """A 304 answer uses the saved list"""
    responses.get(URL, status=304)

    assert [
        r.version_text for r in client(cache=saved("v2.0.0")).releases("owner/repo")
    ] == ["v2.0.0"]


@responses.activate
def test_not_modified_marks_the_list_checked():
    """A 304 counts as a check, so the repository moves to the back of the fetch order"""
    responses.get(URL, status=304)
    cache = saved()

    client(cache=cache).release_data("owner/repo")

    assert cache["owner/repo"]["checked_at"] == NOW


@responses.activate
def test_changed_list_replaces_saved_one():
    """A 200 answer replaces the saved list and its ETag"""
    responses.get(URL, json=[release("v3.0.0")], headers={"ETag": 'W/"new"'})
    cache = saved("v2.0.0")

    client(cache=cache).release_data("owner/repo")

    assert cache["owner/repo"]["etag"] == 'W/"new"'
    assert cache["owner/repo"]["releases"][0]["tag_name"] == "v3.0.0"


@responses.activate
def test_not_modified_without_saved_list_is_an_error():
    """A 304 with nothing saved can't be used, so it's reported"""
    responses.get(URL, status=304)

    with pytest.raises(GitHubError, match="304"):
        client().release_data("owner/repo")


@responses.activate
def test_saved_entry_without_etag_sends_no_etag():
    """A saved list without an ETag is fetched again in full"""
    responses.get(URL, json=[])

    client(cache=saved(etag="")).release_data("owner/repo")

    assert "If-None-Match" not in responses.calls[0].request.headers


# ---- GitHubClient: rate limit ----


@responses.activate
def test_remaining_requests_are_tracked():
    """The requests left this hour are read from every answer, for the event log"""
    responses.get(URL, json=[], headers=limit_headers(42))
    github = client()

    github.release_data("owner/repo")

    assert github.remaining == 42
    assert github.limited_until == 0


@responses.activate
def test_rate_limited_answer_uses_saved_list():
    """When GitHub refuses because the limit is used up, the saved list is used and noted as stale"""
    responses.get(URL, status=403, headers=limit_headers(0, reset=NOW + 900))
    github = client(cache=saved("v2.0.0"))

    assert github.release_data("owner/repo")[0]["tag_name"] == "v2.0.0"
    assert github.stale == ["owner/repo"]
    assert github.limited_until == NOW + 900


@responses.activate
def test_rate_limited_without_saved_list_is_an_error():
    """With no saved list, a rate-limited repository is reported, naming when the limit resets"""
    responses.get(URL, status=403, headers=limit_headers(0))

    with pytest.raises(GitHubError, match="rate limit is used up"):
        client().release_data("owner/repo")


@responses.activate
def test_no_requests_while_limited():
    """Once limited, other repositories aren't requested until the reset; saved lists are used"""
    responses.get(URL, status=403, headers=limit_headers(0))
    cache = saved()
    cache["owner/other"] = cache["owner/repo"]
    github = client(cache=cache)

    github.release_data("owner/repo")
    github.release_data("owner/other")

    assert len(responses.calls) == 1
    assert github.stale == ["owner/repo", "owner/other"]


@responses.activate
def test_last_request_stops_further_requests():
    """When a successful answer says none are left, the next repository isn't requested"""
    responses.get(URL, json=[], headers=limit_headers(0))
    github = client(cache={"owner/other": saved()["owner/repo"]})

    github.release_data("owner/repo")
    github.release_data("owner/other")

    assert len(responses.calls) == 1
    assert github.stale == ["owner/other"]


@responses.activate
def test_requests_resume_after_reset():
    """After the reset time, requests are sent again"""
    responses.get(URL, json=[])
    now = [NOW]
    github = GitHubClient(AGENT, clock=lambda: now[0])
    github.limited_until = NOW + 60

    now[0] = NOW + 61
    github.release_data("owner/repo")

    assert len(responses.calls) == 1


@pytest.mark.parametrize("status", [403, 429])
@responses.activate
def test_retry_after_is_respected(status):
    """A secondary rate limit's Retry-After sets when requests can resume"""
    responses.get(URL, status=status, headers={"Retry-After": "120"})
    github = client(cache=saved())

    github.release_data("owner/repo")

    assert github.limited_until == NOW + 120


@responses.activate
def test_limit_without_reset_waits_a_minute():
    """A used-up limit with no reset time waits a minute rather than retrying at once"""
    responses.get(URL, status=429, headers={"X-RateLimit-Remaining": "0"})
    github = client(cache=saved())

    github.release_data("owner/repo")

    assert github.limited_until == NOW + 60


@responses.activate
def test_unreadable_limit_headers_are_ignored():
    """Rate-limit headers that aren't numbers don't stop requests"""
    responses.get(URL, json=[], headers={"X-RateLimit-Remaining": "lots"})
    github = client()

    github.release_data("owner/repo")

    assert github.remaining is None
    assert github.limited_until == 0


@responses.activate
def test_fetch_all_fetches_each_repo_once_oldest_first():
    """Each repository is asked once, never-checked first, whatever order plugins list them in"""
    responses.get(URL, json=[release("v1.0.0")])
    responses.get(OTHER_URL, json=[release("v2.0.0")])
    cache = {"owner/repo": {"releases": [], "checked_at": NOW - 60}}

    fetched = fetch_all(
        client(cache=cache), ["owner/repo", "owner/other", "owner/repo"]
    )

    assert [call.request.url.split("?")[0] for call in responses.calls] == [
        OTHER_URL,
        URL,
    ]
    assert fetched["owner/other"][0]["tag_name"] == "v2.0.0"
    assert fetched["owner/repo"][0]["tag_name"] == "v1.0.0"


@responses.activate
def test_fetch_all_keeps_errors_per_repo():
    """One repository's error is kept for it, and the others are still fetched"""
    responses.get(URL, status=404)
    responses.get(OTHER_URL, json=[])

    fetched = fetch_all(client(), ["owner/repo", "owner/other"])

    assert isinstance(fetched["owner/repo"], GitHubError)
    assert fetched["owner/other"] == []


def test_oldest_first_order():
    """Never-checked repositories come first, then the longest-unchecked, each once"""
    cache = {
        "a/recent": {"releases": [], "checked_at": NOW},
        "b/old": {"releases": [], "checked_at": NOW - 3600},
        "c/damaged": {"releases": [], "checked_at": "yesterday"},
    }

    order = client(cache=cache).oldest_first(
        ["a/recent", "b/old", "c/damaged", "d/new", "b/old"]
    )

    assert order == ["c/damaged", "d/new", "b/old", "a/recent"]


@responses.activate
def test_repositories_past_the_limit_go_first_next_time():
    """With more repositories than the limit allows, the ones left out go first next hour, so none starve"""
    repos = ["owner/a", "owner/b", "owner/c"]
    for repo, remaining in zip(repos[:2], (1, 0), strict=True):
        responses.get(
            f"https://api.github.com/repos/{repo}/releases",
            json=[release("v1.0.0")],
            headers=limit_headers(remaining),
        )
    cache = {}
    now = [NOW]

    first = GitHubClient(AGENT, cache=cache, clock=lambda: now[0])
    first_order = first.oldest_first(repos)
    for repo in first_order[:2]:
        first.release_data(repo)
    with pytest.raises(GitHubError, match="rate limit"):
        first.release_data(first_order[2])

    now[0] = NOW + 3600
    second = GitHubClient(AGENT, cache=cache, clock=lambda: now[0])

    assert first_order == ["owner/a", "owner/b", "owner/c"]
    assert second.oldest_first(repos)[0] == "owner/c"


# ---- saved release lists on disk ----


def test_cache_round_trip(tmp_path):
    """Saved release lists load back unchanged, and the folder is created if needed"""
    path = tmp_path / "data" / "github-releases.json"
    cache = saved()

    save_cache(str(path), cache)

    assert load_cache(str(path)) == cache
    assert not (tmp_path / "data" / "github-releases.json.tmp").exists()


def test_missing_cache_is_empty(tmp_path):
    """A first run has no saved lists"""
    assert load_cache(str(tmp_path / "missing.json")) == {}


@pytest.mark.parametrize("content", ["not json", "[]", '"text"', ""])
def test_damaged_cache_is_empty(tmp_path, content):
    """A damaged file is ignored, so the lists are fetched again"""
    path = tmp_path / "github-releases.json"
    path.write_text(content)

    assert load_cache(str(path)) == {}


def test_cache_drops_bad_entries(tmp_path):
    """Entries without a release list are dropped and the rest kept"""
    path = tmp_path / "github-releases.json"
    good = saved()["owner/repo"]
    path.write_text(
        json.dumps({"owner/repo": good, "a/b": {"etag": "x"}, "c/d": "text"})
    )

    assert load_cache(str(path)) == {"owner/repo": good}


def test_slim_release_keeps_digest():
    """Saved lists keep each asset's sha256 digest, which Phase 3 uses to verify downloads"""
    full = release("v1.0", assets=["X.indigoPlugin.zip"])
    full["assets"][0]["digest"] = "sha256:abc"
    full["assets"][0]["uploader"] = {"login": "someone"}

    assert slim_release(full)["assets"] == [
        {
            "name": "X.indigoPlugin.zip",
            "browser_download_url": "https://github.com/owner/repo/releases/download/v1.0/X.indigoPlugin.zip",
            "digest": "sha256:abc",
        }
    ]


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
