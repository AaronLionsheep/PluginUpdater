# Agent guide: Indigo Plugin Updater

An Indigo plugin that checks, approves, installs and rolls back plugin updates from remote clients. The plan is in [docs/plans/0001-ROADMAP.md](docs/plans/0001-ROADMAP.md). Phase 0 spike code and results are in [spikes/](spikes/README.md).

Plugin code lives in `PluginUpdater.indigoPlugin/Contents/Server Plugin/`. The path has a space, so quote it in shell commands. Tests sit in `tests/` folders next to the code they cover. `Contents/Packages/` is installed by Indigo from `requirements.txt` at runtime. It is git-ignored; never commit or edit it.

## Commands

Run these from the repo root. The tools live in the `pluginupdater-dev` conda environment (`conda env create -f environment.yml`); bare `pytest` and `ruff` are not on the PATH.

```sh
conda run -n pluginupdater-dev pytest          # full suite with coverage
conda run -n pluginupdater-dev ruff check
conda run -n pluginupdater-dev ruff format
```

CI runs `ruff check`, `ruff format --check` and the tests on Linux with Python 3.11 and 3.13. It also fails if `requirements.txt` is out of date.

## Dependencies

- **`requirements.in`** lists the runtime packages the plugin imports directly, with only the version limits it needs. Indigo installs them on users' servers. The plugin installs its own `requests`, even though Indigo ships one, so it never depends on Indigo's version.
- **`requirements.txt`** is a lockfile generated from `requirements.in`. Never edit it by hand. Regenerate it with `conda run -n pluginupdater-dev scripts/compile-requirements.sh`.
- **`environment.yml`** is the dev environment: Python, ruff, pytest, pytest-cov, pytest-indigo, responses, uv, gh, gh-stack, plus everything in `requirements.txt`. Dev-only tools go here, never in `requirements.in`. After changing any of these files, run `conda env update -f environment.yml --prune`.

## Releases

- **release-please** reads [Conventional Commits](https://www.conventionalcommits.org/) on `main` (`feat:`, `fix:`, `docs:`, …) and keeps a release PR open. Merging it updates `CHANGELOG.md` and both version strings in `Info.plist`, tags the release, and attaches `PluginUpdater.indigoPlugin.zip`. Commits before `bootstrap-sha` in `release-please-config.json` are ignored.
- **Pull request titles** must be Conventional Commits; the Lint PR workflow checks them, and squash merges make the title the commit message.
- **Don't change the version by hand.** release-please owns `PluginVersion`, `CFBundleVersion` and `.release-please-manifest.json`.
- **Renovate** updates GitHub Actions digests and the pinned packages in `requirements.txt`.

## Code and tests

- **Python 3.11 compatible.** Indigo 2023.2 runs 3.11; 2026.1 runs 3.13.
- **Keep core logic free of `import indigo`.** Modules in `updater/` take plain data, or Indigo objects such as `PluginInfo` passed in by `plugin.py`. Don't copy Indigo objects into new data structures just to test them. Where pytest-indigo can't build the object yet, leave that code untested and extend pytest-indigo.
- **pytest-indigo is the only `indigo` mock.** Don't use `MagicMock` or monkeypatching on `indigo`. Network calls, files and subprocesses are outside its scope; use ordinary test tools for those: `responses` for GitHub calls made with `requests`, and `tmp_path` for files. When adding a test-only package, add it to the CI install line in `.github/workflows/test.yaml` too.
- **Every test has a one-line docstring** saying what it checks and why.
- **`spikes/`** is Phase 0 code kept as a record. ruff skips it, and `pytest.toml` names the bundle under test because pytest-indigo would otherwise find two plugins.

## Working preferences

- **Commits:** one line only, a [Conventional Commit](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `ci:`, `build:`, `chore:`), with no body and no `Co-Authored-By` or other attribution trailer. Commit only when asked.
- **`main` is protected.** Work on a branch and open a pull request; its title is a Conventional Commit, because squash merging makes it the commit on `main`.
- **The Indigo server is remote.** No Indigo server runs on this Mac, so don't try to start, inspect or query one locally. Write code or a plugin the user installs on the server, tell them exactly what to run, and work from the event-log lines they paste back.
- **Record what you learn.** Put test results and Indigo behaviour in `spikes/README.md`, and decisions in the roadmap. Say what is confirmed by a test and what is only inferred from source.
- **Bundle IDs** use the `com.lionsheeptechnology.` prefix.

## Decisions already made

- **Updates and rollbacks only.** Never install a plugin for the first time: Indigo asks for a click at the server Mac.
- **No schedule management.** The plugin keeps its own check timer. Users put the *Check for updates* action in their own schedules.
- **Plugin Store data comes from `indigo.server.getPlugin(id)`,** not a store API. GitHub Releases supplies version lists and checksums. When the store's latest and GitHub's latest stable differ, show both, labelled by source.
- **HTTP handlers:**
  - Never log, store or echo request headers, because Indigo passes the user's `Authorization` header to plugins.
  - Reject state-changing requests unless `Sec-Fetch-Site` is `same-origin` or `Origin` matches.
  - Make API POSTs JSON-only, and never change state on a GET.

## Indigo facts (2026.1, tested)

- **Install folder:** `indigo.server.getInstallFolderPath()`, with `Plugins/` and `Plugins (Disabled)/` inside it. `getPluginList()` returns enabled plugins only; `getPluginList(includeDisabled=True)` adds disabled ones, whose `pluginFolderPath` is in `Plugins (Disabled)/`. Built-in plugins live in the same folders, some as hidden bundles such as `.Web Server.indigoPlugin`.
- **Plugin data:** keep each plugin's own files in `<install>/Preferences/Plugins/<plugin id>/`. Indigo ignores plugin bundles stored there.
- **`plugin.py`:** `__file__` is not defined. The working directory is the bundle's `Contents/Server Plugin`.
- **`/message/<id>/<action>/` handlers:**
  - Only GETs get `file_path`.
  - Replies must be an `indigo.Dict` with `status`, `headers` and `content`; a plain dict gives a 500.
  - Indigo logs a warning for every 4xx reply.
- **`<URL>` config dialogs:** a `<URL>` in `PluginConfig.xml`, or on a bare `<MenuItem>`, opens the client's default browser at the reflector URL. The browser asks for the Digest login. Indigo shows no buttons and calls only `getPrefsConfigUiValues()`, so the page validates and saves values itself with `indigo.server.savePluginPrefs()`. A `<URL>` inside a menu item's `<ConfigUI>` shows nothing at all. Phase 1 uses native fields.
- **Secret fields:** `secure="true"` on a `textfield` masks what's typed. Whether Indigo stores such values differently in the plugin's `.indiPref` file is untested; ordinary values are plain text there (spike 10).
- **Menu item dialogs:** Indigo doesn't call `validateMenuActionConfigUi`. Check the values in the menu item's `CallbackMethod`: returning `(False, valuesDict, errorsDict)` keeps the dialog open and shows the errors, and returning `True` closes it.
- **`requirements.txt`:** on the first start of a new plugin version, Indigo runs `pip install -r requirements.txt -t Contents/Packages` with its Python 3.13 and logs it under "<plugin> Requirements". Later starts log "Requirements previously processed".
- **Restarting plugins:** `getPlugin(id).restart()` loads a swapped bundle. A plugin can restart itself from a background thread.

## Local references

- **`../Web Server.indigoPlugin`:** Indigo's web server source, version 2022.2.0, older than the server's.
- **`../indigo-stubs`:** type stubs, incomplete.
- **`../Plugin Examples`:** Indigo SDK examples.
- **GitHub CLI:** `gh` and `gh-stack` are installed in the `pluginupdater-dev` environment only.
