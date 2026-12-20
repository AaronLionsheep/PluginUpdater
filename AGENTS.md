# Agent guide: Indigo Plugin Updater

An Indigo plugin that checks, approves, installs and rolls back plugin updates from remote clients. The plan is in [docs/plans/0001-ROADMAP.md](docs/plans/0001-ROADMAP.md). Phase 0 spike code and results are in [spikes/](spikes/README.md).

## Working preferences

- **Commits:** one line only, with no body and no `Co-Authored-By` or other attribution trailer. Commit only when asked.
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

- **Install folder:** `indigo.server.getInstallFolderPath()`, with `Plugins/` and `Plugins (Disabled)/` inside it. `getPluginList()` returns enabled plugins only.
- **Plugin data:** keep each plugin's own files in `<install>/Preferences/Plugins/<plugin id>/`. Indigo ignores plugin bundles stored there.
- **`plugin.py`:** `__file__` is not defined. The working directory is the bundle's `Contents/Server Plugin`.
- **`/message/<id>/<action>/` handlers:**
  - Only GETs get `file_path`.
  - Replies must be an `indigo.Dict` with `status`, `headers` and `content`; a plain dict gives a 500.
  - Indigo logs a warning for every 4xx reply.
- **Restarting plugins:** `getPlugin(id).restart()` loads a swapped bundle. A plugin can restart itself from a background thread.

## Local references

- **`../Web Server.indigoPlugin`:** Indigo's web server source, version 2022.2.0, older than the server's.
- **`../indigo-stubs`:** type stubs, incomplete.
- **`../Plugin Examples`:** Indigo SDK examples.
- **GitHub CLI:** `gh` is not installed.
