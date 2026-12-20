import os
import threading
from datetime import UTC, datetime

import indigo  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
import requests

from updater.check import PluginCheck, check_dict, check_plugins
from updater.files import save_json
from updater.github import (
    GitHubClient,
    GitHubError,
    fetch_all,
    load_cache,
    parse_releases,
    save_cache,
)
from updater.inventory import inventory_lines, plugin_repo, third_party
from updater.repos import (
    dump_overrides,
    load_overrides,
    parse_repo,
    repo_from_url,
    updated_overrides,
)
from updater.store import store_release
from updater.timer import check_due, interval_hours, last_checked_at

# Plugin preference holding the user's GitHub repository overrides, as JSON keyed by plugin ID
REPOS_PREF = "githubRepos"
# Plugin preference holding the optional GitHub token. Never log it.
TOKEN_PREF = "githubToken"
# Saved GitHub release lists, in the plugin's data folder
RELEASES_CACHE = "github-releases.json"
# The last check's results, in the plugin's data folder
LAST_CHECK = "last-check.json"
# Plugin preferences for the timer: whether it runs, and how often in hours
AUTO_CHECK_PREF = "autoCheck"
INTERVAL_PREF = "checkIntervalHours"
STARTUP_DELAY_SECONDS = 60
TIMER_TICK_SECONDS = 60


class Plugin(indigo.PluginBase):
    def __init__(self, pluginId, pluginDisplayName, pluginVersion, pluginPrefs):
        super().__init__(pluginId, pluginDisplayName, pluginVersion, pluginPrefs)
        self.check_lock = threading.Lock()
        # When the last check ran, in UTC; None until startup() reads the saved check
        self.last_checked: datetime | None = None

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

    @property
    def data_folder(self) -> str:
        """The plugin's own folder for saved files, which Indigo ignores."""
        install = indigo.server.getInstallFolderPath()
        return os.path.join(install, "Preferences", "Plugins", self.pluginId)

    def github_client(self, session) -> GitHubClient:
        """A GitHub client with the saved release lists and the user's token."""
        return GitHubClient(
            f"Indigo-PluginUpdater/{self.pluginVersion}",
            token=self.pluginPrefs.get(TOKEN_PREF, ""),
            cache=load_cache(os.path.join(self.data_folder, RELEASES_CACHE)),
            session=session,
        )

    def finish_github(self, github: GitHubClient):
        """Save the release lists, and log any rate limiting and the requests left."""
        save_cache(os.path.join(self.data_folder, RELEASES_CACHE), github.cache)
        if github.stale:
            self.logger.warning(
                f"GitHub's rate limit is used up until {github.limited_until_text()}, so these used their last "
                f"saved release lists: {', '.join(github.stale)}. A GitHub token in the plugin's preferences "
                "raises the limit."
            )
        if github.remaining is not None:
            self.logger.info(f"GitHub requests left this hour: {github.remaining}")

    def run_check(self) -> list[PluginCheck] | None:
        """
        Check every third-party plugin for updates, and save the result in the data folder.

        The timer, the action and the menu item can ask at the same time, so only one check runs at once.

        :return: the results, or None if another check was already running
        """
        if not self.check_lock.acquire(blocking=False):
            self.logger.info("A check for updates is already running")
            return None
        try:
            results = self._check()
        finally:
            self.check_lock.release()
        pending = sum(1 for r in results if r.has_updates)
        self.logger.info(f"Checked {len(results)} plugins: {pending} with updates")
        return results

    def _check(self) -> list[PluginCheck]:
        with requests.Session() as session:
            github = self.github_client(session)
            results = check_plugins(
                self.installed_plugins(), self.repo_overrides, github
            )
        self.finish_github(github)
        self.last_checked = datetime.now(UTC)
        checked_at = self.last_checked.isoformat(timespec="seconds")
        save_json(
            os.path.join(self.data_folder, LAST_CHECK), check_dict(checked_at, results)
        )
        for result in results:
            if result.github_error:
                self.logger.warning(f"{result.name}: {result.github_error}")
            if result.options is None:
                self.logger.warning(
                    f"{result.name}: version {result.installed!r} can't be compared, so it isn't checked"
                )
        return results

    def check_for_updates_menu(self, values_dict=None, menu_id=None):
        """Menu item: check for updates now."""
        self.run_check()

    def check_for_updates_action(
        self, action, dev=None, caller_waiting_for_result=None
    ):
        """Action, for Indigo schedules and triggers: check for updates now."""
        self.run_check()

    # ---- Timer ----

    def startup(self):
        self.last_checked = last_checked_at(os.path.join(self.data_folder, LAST_CHECK))

    def runConcurrentThread(self):
        """Check on the timer while automatic checks are on. Settings changes apply within a minute."""
        try:
            # Let a server that's starting up get its network going before the first check
            self.sleep(STARTUP_DELAY_SECONDS)
            while True:
                if self.auto_check_due():
                    try:
                        self.run_check()
                    except Exception:
                        self.logger.exception("The automatic check for updates failed")
                self.sleep(TIMER_TICK_SECONDS)
        except self.StopThread:
            pass

    def auto_check_due(self) -> bool:
        """Whether automatic checks are on and the interval has passed since the last check."""
        if not self.pluginPrefs.get(AUTO_CHECK_PREF, True):
            return False
        hours = interval_hours(self.pluginPrefs.get(INTERVAL_PREF))
        return check_due(self.last_checked, hours, datetime.now(UTC))

    def log_github_releases(self, values_dict=None, menu_id=None):
        """Menu item: fetch each plugin's GitHub releases and log what was found."""
        overrides = self.repo_overrides
        plugins = [
            (info, plugin_repo(info, overrides))
            for info in third_party(self.installed_plugins())
        ]
        plugins = [(info, repo) for info, repo in plugins if repo]
        with requests.Session() as session:
            github = self.github_client(session)
            fetched = fetch_all(github, [repo for _, repo in plugins])
        for info, repo in plugins:
            data = fetched[repo]
            if isinstance(data, GitHubError):
                self.logger.warning(f"{info.pluginDisplayName}: {data}")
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
        self.finish_github(github)

    def validatePrefsConfigUi(self, values_dict):
        """Tidy the plugin preferences before Indigo saves them."""
        values_dict[TOKEN_PREF] = values_dict.get(TOKEN_PREF, "").strip()
        return True, values_dict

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
