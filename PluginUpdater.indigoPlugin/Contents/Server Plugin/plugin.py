import indigo  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
import requests

from updater.github import GitHubError, fetch_releases, parse_releases
from updater.inventory import inventory_lines, plugin_repo, third_party
from updater.repos import (
    dump_overrides,
    load_overrides,
    parse_repo,
    repo_from_url,
    updated_overrides,
)
from updater.store import store_release

# Plugin preference holding the user's GitHub repository overrides, as JSON keyed by plugin ID
REPOS_PREF = "githubRepos"


class Plugin(indigo.PluginBase):
    def __init__(self, pluginId, pluginDisplayName, pluginVersion, pluginPrefs):
        super().__init__(pluginId, pluginDisplayName, pluginVersion, pluginPrefs)

    def installed_plugins(self) -> list:
        """PluginInfos for every installed plugin, enabled or not, built-in ones included."""
        try:
            return list(indigo.server.getPluginList(includeDisabled=True))
        except TypeError:
            # Which Indigo version added includeDisabled is unknown, so older ones get enabled plugins only
            self.logger.warning(
                "This Indigo version only lists enabled plugins, so disabled ones are left out"
            )
            return list(indigo.server.getPluginList())

    @property
    def repo_overrides(self) -> dict[str, str]:
        """The user's GitHub repository overrides, by plugin ID."""
        return load_overrides(self.pluginPrefs.get(REPOS_PREF, ""))

    def detected_repo(self, plugin_id: str) -> str | None:
        """The GitHub repository in a plugin's Plugin Store download link, if there is one."""
        store = store_release(indigo.server.getPlugin(plugin_id))
        return repo_from_url(store.download_url) if store else None

    def log_inventory(self, values_dict=None, menu_id=None):
        """Menu item: write the installed plugins to the event log."""
        for line in inventory_lines(self.installed_plugins(), self.repo_overrides):
            self.logger.info(line)

    def log_github_releases(self, values_dict=None, menu_id=None):
        """Menu item: fetch each plugin's GitHub releases and log what was found."""
        overrides = self.repo_overrides
        user_agent = f"Indigo-PluginUpdater/{self.pluginVersion}"
        with requests.Session() as session:
            for info in third_party(self.installed_plugins()):
                repo = plugin_repo(info, overrides)
                if not repo:
                    continue
                try:
                    data = fetch_releases(repo, user_agent, session)
                except GitHubError as exc:
                    self.logger.warning(f"{info.pluginDisplayName}: {exc}")
                    continue
                releases = parse_releases(data)
                if releases:
                    newest = releases[0]
                    file_name = newest.download_url.rsplit("/", 1)[-1]
                    found = f"newest {newest.version_text} ({file_name})"
                else:
                    found = "no stable releases"
                self.logger.info(
                    f"{info.pluginDisplayName} ({repo}): {len(releases)} of {len(data)} releases usable, {found}"
                )

    # ---- Set GitHub Repository... menu item ----

    def plugin_menu_items(self, filter="", values_dict=None, type_id="", target_id=0):
        """The third-party plugins, for the dialog's plugin menu."""
        return [
            (info.pluginId, info.pluginDisplayName)
            for info in third_party(self.installed_plugins())
        ]

    def repo_plugin_selected(self, values_dict, type_id=""):
        """Show the chosen plugin's current repository: the user's override, or the one in its download link."""
        plugin_id = values_dict.get("pluginId", "")
        values_dict["repo"] = (
            self.repo_overrides.get(plugin_id) or self.detected_repo(plugin_id) or ""
        )
        return values_dict

    @staticmethod
    def repo_dialog_errors(values_dict):
        """Errors in the Set GitHub Repository dialog, by field ID; empty when it can be saved."""
        errors = indigo.Dict()
        if not values_dict.get("pluginId"):
            errors["pluginId"] = "Choose a plugin."
        text = values_dict.get("repo", "").strip()
        if text and parse_repo(text) is None:
            errors["repo"] = "Enter owner/repo, or a link to the repository on GitHub."
        return errors

    def set_github_repo(self, values_dict, menu_id=""):
        """
        Save the repository for the chosen plugin.

        Indigo 2026.1 doesn't call validateMenuActionConfigUi for this dialog, so the callback checks the values
        itself and saves nothing when they're wrong.
        """
        errors = self.repo_dialog_errors(values_dict)
        if errors:
            self.logger.warning(
                f"GitHub repository not saved: {' '.join(errors.values())}"
            )
            return False, values_dict, errors
        plugin_id = values_dict["pluginId"]
        repo = parse_repo(values_dict.get("repo", ""))
        detected = self.detected_repo(plugin_id)
        overrides = updated_overrides(self.repo_overrides, plugin_id, repo, detected)
        self.pluginPrefs[REPOS_PREF] = dump_overrides(overrides)
        indigo.server.savePluginPrefs()
        if plugin_id in overrides:
            self.logger.info(
                f"{plugin_id} is now checked on GitHub at {overrides[plugin_id]}"
            )
        elif detected:
            self.logger.info(
                f"{plugin_id} is checked on GitHub at {detected}, from its Plugin Store link"
            )
        else:
            self.logger.info(
                f"{plugin_id} has no GitHub repository, so only the Plugin Store is checked"
            )
        return True
