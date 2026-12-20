# Plugin Updater

An [Indigo](https://www.indigodomo.com) plugin that tells you which of your plugins have updates, from the Indigo Plugin Store and from GitHub.

It checks on a timer or whenever you ask, and writes a summary to the event log. Each update is labelled as a patch, minor or major release. When the Plugin Store and GitHub disagree about the newest version, which happens because releases often reach GitHub first, you see both.

This version only checks. It never installs, changes or removes a plugin. Installing updates and rolling them back from any Indigo client is planned; see the [roadmap](docs/plans/0001-ROADMAP.md).

## Features

- Checks every third-party plugin, enabled or disabled, for updates
- Uses the Plugin Store data Indigo already has, and each plugin's GitHub releases
- Lists the newest patch, minor and major update for each plugin, so you can choose how far to go
- Offers only stable releases newer than what you have installed: never a prerelease, and never an older version
- Checks on a timer you set, or from your own Indigo schedules with the **Check for Updates** action
- Stays within GitHub's limits, with an optional GitHub token for people with many plugins

## Requirements

- Indigo 2023.2 or later. Tested on Indigo 2026.1.
- Plugin Store results need an Indigo version that reports Plugin Store data to plugins, as 2026.1 does. Where Indigo doesn't, plugins are checked on GitHub only.
- Internet access from the Indigo server to `api.github.com`.

## Quick Start

1. Download `PluginUpdater.indigoPlugin.zip` from the [latest release](https://github.com/AaronLionsheep/PluginUpdater/releases/latest), unzip it, and double-click `PluginUpdater.indigoPlugin` on the Indigo server Mac.
2. Choose **Plugins → Plugin Updater → Check for Updates**. The event log shows something like:

   ```
   Updates for 4 of 13 plugins:
     Domio 2026.4.14 → 2026.5.3 (minor)
     HomeKitLink Siri 0.8.05 → 0.8.53 (patch); GitHub has 0.8.53, the Plugin Store 0.8.45
     MQTT Shims 2023.2.2 → 2025.0.3 (major)
     SmartRent 1.1.1 → 1.1.2 (patch)
   ```

3. Choose **Plugins → Plugin Updater → Configure…** to set how often it checks.

## Settings

| Setting | What it does |
| --- | --- |
| **Check automatically** | On by default. Turn it off to check only from your own schedules or the menu. |
| **Check every** | Hour, 6 hours, 12 hours, day (the default) or week. The time counts from the last check of any kind, so restarting the plugin doesn't trigger an extra check. |
| **GitHub token** | Optional. Without one, GitHub allows 60 requests an hour, and each check uses one per plugin with a GitHub repository. A token raises that to 5,000. A fine-grained token with no permissions is enough for public repositories. |

## Menu Items

- **Check for Updates:** checks now and logs the summary.
- **Log Installed Plugins:** lists your third-party plugins with their versions, Plugin Store versions and GitHub repositories. Plugins bundled with Indigo are left out.
- **Log GitHub Releases:** shows what each plugin's GitHub repository offers, and how many GitHub requests are left this hour.
- **Set GitHub Repository…:** sets the repository to check for a plugin, as `owner/repo` or a link. Use it for a plugin that isn't in the Plugin Store, or whose store link doesn't point to GitHub. Leave it empty to go back to the repository in the plugin's store link.

## Actions

**Check for Updates** checks now and logs the summary, like the menu item. Add it to an Indigo schedule to check at times you choose, and turn off **Check automatically** if you want only your schedules to check.

## How Updates Are Found

- **Plugin Store:** Indigo already knows each store plugin's newest version that runs on your Indigo version, so the plugin reads it from Indigo rather than contacting the store.
- **GitHub:** the repository comes from the plugin's Plugin Store download link when that points to GitHub, or from **Set GitHub Repository…**. The plugin reads the repository's releases and skips drafts and prereleases.
- **Comparing versions:** versions are compared as numbers, with or without a leading `v`, so `v1.10.0` is newer than `1.9.0`. A plugin whose installed version can't be read is reported in the event log and not checked.
- **Plugins bundled with Indigo** are skipped. Their updates come with Indigo.

## Privacy

The plugin contacts only `api.github.com`. Each request names the plugin (`Indigo-PluginUpdater/<version>`) and the repository it asks about, and carries your GitHub token if you set one. GitHub sees your server's IP address, as with any web request, but nothing else about you, your server or your other plugins is sent.

The token is stored in the plugin's Indigo preferences and is never written to the event log. The plugin keeps two files in Indigo's `Preferences/Plugins/com.lionsheeptechnology.PluginUpdater/` folder: `github-releases.json`, the last release list from each repository, and `last-check.json`, the last check's results.

## Support

Bugs and questions: [GitHub issues](https://github.com/AaronLionsheep/PluginUpdater/issues).

## Development

The plugin's code is in `PluginUpdater.indigoPlugin/Contents/Server Plugin/`. Set up the conda environment and run the checks from the repository root:

```sh
conda env create -f environment.yml
conda run -n pluginupdater-dev pytest
conda run -n pluginupdater-dev ruff check
conda run -n pluginupdater-dev ruff format
```

Tests use [pytest-indigo](https://github.com/AaronLionsheep/pytest-indigo), which stands in for Indigo, so no Indigo server is needed. Pull request titles must be [Conventional Commits](https://www.conventionalcommits.org/), which release-please uses to build each release. [AGENTS.md](AGENTS.md) has the full details.

## License

GNU Affero General Public License v3.0. See [LICENSE](LICENSE).
