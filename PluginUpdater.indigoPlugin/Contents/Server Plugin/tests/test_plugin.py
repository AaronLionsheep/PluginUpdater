import pytest
from pytest_indigo import IndigoMock

OVERRIDES = '{"com.example.a": "fork/a"}'


def test_plugin_loads(plugin):
    """The plugin starts with the ID and version from Info.plist"""
    assert plugin.pluginId == "com.lionsheeptechnology.PluginUpdater"
    assert plugin.pluginVersion == "0.0.8"


def test_prefs_strip_token_whitespace(plugin, indigo: IndigoMock):
    """A pasted token loses stray spaces and newlines before it's saved"""
    ok, values = plugin.validatePrefsConfigUi(
        indigo.Dict({"githubToken": "  github_pat_abc\n"})
    )

    assert ok
    assert values["githubToken"] == "github_pat_abc"


def test_prefs_without_token(plugin, indigo: IndigoMock):
    """Saving preferences with no token stores an empty one"""
    assert plugin.validatePrefsConfigUi(indigo.Dict())[1]["githubToken"] == ""


@pytest.mark.indigo_plugin_prefs({"githubRepos": OVERRIDES})
def test_repo_overrides_come_from_prefs(plugin):
    """Saved overrides are read from plugin preferences"""
    assert plugin.repo_overrides == {"com.example.a": "fork/a"}


def test_no_saved_overrides(plugin):
    """A new install has no overrides"""
    assert plugin.repo_overrides == {}


@pytest.mark.indigo_plugin_prefs({"githubRepos": OVERRIDES})
def test_selecting_a_plugin_shows_its_override(plugin, indigo: IndigoMock):
    """Choosing a plugin in the dialog fills in its saved repository, so the user edits what's there"""
    values = plugin.repo_plugin_selected(
        indigo.Dict({"pluginId": "com.example.a", "repo": ""})
    )

    assert values["repo"] == "fork/a"


def test_selecting_a_plugin_without_repo_clears_the_field(plugin, indigo: IndigoMock):
    """Choosing a plugin with no repository empties the field left over from the last choice"""
    values = plugin.repo_plugin_selected(
        indigo.Dict({"pluginId": "com.example.b", "repo": "fork/a"})
    )

    assert values["repo"] == ""


@pytest.mark.parametrize(
    "repo", ["", "owner/repo", "https://github.com/owner/repo/releases"]
)
def test_valid_repo_dialog(plugin, indigo: IndigoMock, repo):
    """An empty field, owner/repo or a GitHub link can be saved"""
    values = indigo.Dict({"pluginId": "com.example.a", "repo": repo})

    assert not plugin.repo_dialog_errors(values)


def test_repo_dialog_needs_a_plugin(plugin, indigo: IndigoMock):
    """Saving without choosing a plugin shows an error on the plugin menu"""
    values = indigo.Dict({"pluginId": "", "repo": "owner/repo"})

    assert list(plugin.repo_dialog_errors(values)) == ["pluginId"]


@pytest.mark.parametrize(
    "repo", ["not a repo", "owner/repo/extra", "https://example.com/owner/repo"]
)
def test_repo_dialog_rejects_non_github_text(plugin, indigo: IndigoMock, repo):
    """Text that doesn't name a GitHub repository is an error on the repository field"""
    values = indigo.Dict({"pluginId": "com.example.a", "repo": repo})

    assert list(plugin.repo_dialog_errors(values)) == ["repo"]


@pytest.mark.indigo_plugin_prefs({"githubRepos": OVERRIDES})
def test_saving_bad_text_keeps_the_override(plugin, indigo: IndigoMock):
    """Saving text that isn't a repository changes nothing, so a typo can't remove an override"""
    values = indigo.Dict({"pluginId": "com.example.a", "repo": "not a repo"})

    ok, returned, errors = plugin.set_github_repo(values, "setGithubRepo")

    assert not ok
    assert returned is values
    assert "repo" in errors
    assert plugin.repo_overrides == {"com.example.a": "fork/a"}
