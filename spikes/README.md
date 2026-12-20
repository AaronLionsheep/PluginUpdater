# Phase 0 spikes

Throwaway code that tests the Indigo assumptions in [the roadmap](../docs/plans/0001-ROADMAP.md) before the real plugin is written. Nothing here ships.

| File | What it is |
| --- | --- |
| `PluginUpdaterSpike.indigoPlugin` | Test plugin (`com.lionsheeptechnology.PluginUpdaterSpike`) with one menu item per spike, and an HTML config dialog (spike 10) |
| `csrf-test.html` | Page that sends cross-site requests to the plugin's HTTP handler (spike 7) |
| `check_sources.py` | Script that calls the Plugin Store and GitHub APIs and saves the responses (spike 9) |

The plugin writes every result to the Indigo event log, on lines that start with `SPIKE <n> |`. Look for `PASS`, `PARTIAL` or `FAIL`. Spikes that wait on Indigo run in a background thread, so the menu returns at once.

Spikes 1–3 use a second, generated plugin called **PU Spike Target** (`com.lionsheeptechnology.PluginUpdaterSpikeTarget`). It has no UI. It logs its version at startup and has a hidden `reportVersion` action, which the spike plugin calls to confirm which version is running.

The spike plugin keeps its files in `<Indigo>/Preferences/Plugins/com.lionsheeptechnology.PluginUpdaterSpike/`: `downloads/`, `staging/` and `backups/`.

## Setup

1. Copy `PluginUpdaterSpike.indigoPlugin` to the server Mac and double-click it, then enable it.
2. In any Indigo client: **Plugins → Plugin Updater Spikes**.

## Run order

Run the spikes in this order, because spikes 1 and 3 need what spike 2 installs.

1. **Spike 4: Report install paths.** Logs the Indigo version, `getInstallFolderPath()`, every `Plugin*` folder and its bundle count, and the folder each plugin lives in by enabled state. That last list names the disabled-plugins folder. It also lists the `PluginInfo` and `indigo.server` methods, to look for an enable call.
2. **Spike 2: Install with `open`.** Builds Target 1.0.0 in `downloads/` and runs `/usr/bin/open` on it. It then polls `getPlugin()` for 180 seconds and logs each change: installed, enabled, running. Watch the server Mac's screen while it runs, through Screen Sharing if you can. A dialog waiting for a click is itself the answer.
   - The log also shows `launchctl managername`. `Aqua` means the plugin can reach a logged-in GUI session; `Background` means `open` has no GUI to talk to.
   - To run it again: disable PU Spike Target, then delete its bundle from the plugins folders.
3. **Spike 1: Swap and restart.** Builds the next patch version in `staging/` and moves the live bundle to `backups/`. It renames the new bundle into `Plugins/` and calls `getPlugin(id).restart(waitUntilDone=True)`, then asks the target which version is running. You can run it more than once: each run adds a patch version and a backup.
4. **Spike 3: Backups ignored.** Lists the backup bundles and checks that Indigo resolves the target to the copy in `Plugins/`. It also looks for duplicate IDs in `getPluginList()` and scans the last two event-log files for "duplicate" or target warnings. **Restart the Indigo server, then run it again.** The restart is when Indigo rescans its folders.
5. **Spike 5: Restart self.** Writes a marker file and restarts the spike plugin from inside itself. When the plugin comes back, it logs `SPIKE 5 | PASS: came back N s after...`. The handler page in spike 6 also has a button that sends the HTTP reply first and restarts a second later. That checks the self-update ordering risk.
6. **Spike 6: HTTP handler.** Run **Log HTTP test URLs**, then open `https://<reflector>/message/com.lionsheeptechnology.PluginUpdaterSpike/http/` in a browser. The page shows the headers that arrived and has buttons for a same-origin form POST and a JSON `fetch` POST. These links test the reply formats:
   - `log` shows the last 50 requests.
   - `json` returns a plain dict.
   - `text` returns a plain string.
   - `status/418` returns an `indigo.Dict` with a custom status.
7. **Spike 7: CSRF.** Log in to the reflector in a browser. In the same browser, serve the test page from another origin:

   ```sh
   cd spikes && python3 -m http.server 8000
   ```

   Open `http://localhost:8000/csrf-test.html`, enter the reflector base URL and fire tests 1–5. Then open the request log. A `csrf_test` variant in the log means the browser attached credentials and Indigo let the request through. A variant missing from the log means the request was refused before it reached the plugin. Repeat in Safari and in Chrome, because their rules differ.
8. **Spike 8: Schedules.** First create a throwaway schedule called *PU Spike Test*. Leave it **disabled** and give it a harmless action, such as writing to the log. Then run the menu item and pick that schedule.

   The spike logs what `indigo.schedule` offers and whether `create()` works. It duplicates the schedule, disables the copy straight away and lists its fields as writable or read-only. It then tries `replaceOnServer()` and deletes the copy. It refuses enabled schedules and never executes one.
9. **Spike 9: Source APIs.** This runs on any Mac:

   ```sh
   python3 spikes/check_sources.py
   ```

   It saves the responses to `spikes/results/sources/`. The Plugin Store URL is a guess; try others with `--store-url`.
10. **Spike 10: HTML config dialogs.** Indigo lets a plugin replace its config dialog with a web page: `PluginConfig.xml` holds a `<URL>` element instead of `<Field>`s, and the page is served by the plugin's own `/message/` handler. The SDK's *Example HTTP Responder* does this for its plugin config and for a menu item, and saves with `self.pluginPrefs[...] = ...` plus `indigo.server.savePluginPrefs()`. Its form has no CSRF protection. Spike plugin 0.0.4 does the same, with a hidden `config` action. Each request logs one `SPIKE 10 |` line with the method, prop keys, header names, the values of a few safe headers (`Origin`, `Sec-Fetch-*`, `User-Agent`, `Referer` without its query), and the auth scheme only. On load, the page posts a JSON probe describing where it is running: inside a frame, with an opener, its viewport size. Run each step and note what the client shows:
    1. **Plugins → Plugin Updater Spikes → Configure…** in the Indigo client on the server Mac. Does it open a sheet, a window or the default browser? Do OK, Cancel or Save buttons appear? Save a value with each button on the page, try `window.close()`, then close the dialog however the client allows.
    2. Run **Spike 10: Log saved preferences**. Did the value reach `pluginPrefs` and the `.indiPref` file? Did closing the dialog overwrite it? Do the `getPrefsConfigUiValues`, `validatePrefsConfigUi` and `closedPrefsConfigUi` log lines appear?
    3. **Spike 10: Menu item with a URL…** Same questions as step 1, for a menu item.
    4. **Spike 10: Menu item with a URL in its ConfigUI…** The SDK doesn't show this form, a `<URL>` inside a menu item's `<ConfigUI>`, but the real plugin's *Set GitHub repository* dialog would need it. Does the page appear in the dialog, or an empty dialog, or nothing? Does the **Done** button appear, and does pressing it log `menu ConfigUI callback called`? Is `getMenuActionConfigUiValues` logged when it opens? If Indigo refuses to load the plugin because of this item, that is the answer: note the error, delete the item from `MenuItems.xml` and carry on.
    5. Repeat steps 1, 3 and 4 from the Indigo client on another Mac, on the LAN and, if you use it, through the reflector. Does the page load, and does it ask for a login?
    6. Look for the plugin's config in Indigo Touch on a phone, if it shows plugin config at all.
    7. Restart the spike plugin, then run **Log saved preferences** again to confirm the value survives.

## Found from source before running

Indigo's bundled Web Server (`blueprints/plugins.py`) shows how `/message/<plugin id>/<action>/<path>` works:

- **Only GET requests get `file_path`.** POST props carry no path, so the roadmap's plan to route on the first path segment fails for POSTs. Route POSTs with one hidden action per endpoint (`/message/<id>/api/`, `/message/<id>/page/`) or with a field in the body.
- **Props passed:** `incoming_request_method`, `headers`, `file_path` (GET only, as a list), `body_params` (form posts), `url_query_args`, and `request_body` (raw body, when the request is not a form post). The code tries to remove `Authorization` from `headers`, but spike 6 showed this doesn't work (see below).
- **Replies:** return an `indigo.Dict` with `status`, `headers` and `content` to set them. Every reply gets `Cache-Control: no-store`. The code suggests other values are sent as JSON, but spike 6 showed a plain dict fails (see below).
- **Errors:** a missing action returns 501, a disabled plugin 503, and an exception in the callback 500 with the traceback in the body.
- **Redirect:** a URL without a trailing slash redirects, which turns a POST into a GET. Always post to `.../<action>/`.
- **Auth:** every `/message/` route sits behind `login_required`, so a request the plugin sees has passed Indigo's auth. Spike 7 relies on this.

## Found while running

- **Indigo 2026.1 fills in Plugin Store data on `PluginInfo`, so Phase 1 needs no Plugin Store API call.** Every store plugin on the test server had `storeName`, `latestVers`, `latestCompatibleVers`, `latestRequiresIndigoVers`, release dates, `latestCompatibleDownloadURL` and `storePluginURL`. `compatibleUpdateAvailable` was `True` for two of them: MQTT Shims 2023.2.2 → 2025.0.3, and Domio 2026.4.14 → 2026.5.0. Text fields that weren't logged also exist: `latestCompatibleSummaryDesc`, `latestCompatibleWhatsNewDesc` and `storeSummary`. Points to handle:
  - **Only the latest version.** The store gives one version per plugin, not a list. "Latest patch / minor / major" and "update to a specific version" still need GitHub Releases.
  - **The store can lag.** MQTT Connector is installed at 2025.0.1 but the store's latest is 2023.2.1. `compatibleUpdateAvailable` is correctly `False`, but a store version can be older than the installed one, so never offer it as an update.
  - **IDs can map to the wrong entry.** The built-in `com.indigodomo.indigoserver` 2026.1.0 maps to "Global Property Manager" 1.0.2 from 2015. Exclude built-in plugins by ID prefix (`com.indigodomo.`, `com.perceptiveautomation.`).
  - **`includedWithServer` has three states, and it is unreliable.** `True` with `None` fields marks some built-ins (NOAA, SQL Logger, Timers). `False` with empty strings means not in the store, which some built-ins also report (Email, Web Server, Action Collection). `False` with fields filled in means a store plugin.
  - **Download URLs come in three forms:** a GitHub release asset `.zip` (most), a GitHub API `zipball` of the source (HomeKitLink, where the bundle sits inside a wrapper folder), and `downloads.indigodomo.com`. GitHub URLs give the `owner/repo` for free, so mapping sources becomes mostly automatic.
  - **No checksum field.**
  - **Unknown:** when Indigo refreshes this data, and which Indigo version added it.
- **`indigo.server` has more plugin calls:** `restartPlugin`, `stopPlugin`, `restartAndDebug` (on `PluginInfo`), `getReflectorURL`, `getWebServerURL` and `getLogsFolderPath`. None of them enables a plugin.
- **Plugins receive the user's `Authorization` header.** Web Server 2026.1.0 (`blueprints/plugins.py`, lines 109–110) does `sanitized_headers = dict(request.headers)` and then `sanitized_headers.pop("Authorization", None)`. On a plain `dict` that removal is case-sensitive. The header still reached the plugin, so its key was not exactly `Authorization`, probably lower-case `authorization`, as HTTP/2 sends it. The removal therefore does nothing. A fix is a case-insensitive filter: `{k: v for k, v in request.headers.items() if k.lower() != "authorization"}`. Every request reached the handler with `authorization` set, and with a cookie as well. This is worth reporting to Indigo. Our plugin must never log or store request headers wholesale. Spike plugin 0.0.3 logs only the auth scheme and the cookie names.
- **HTTP reply rules, from spike 6 through the reflector:**
  - **An `indigo.Dict` with `status`, `headers` and `content` works**, and custom statuses pass through (418 tested).
  - **The Web Server logs a warning for every 4xx reply** ("HTTP 418 error for request …"). Returning 410 Gone for used tokens will add event-log noise, so consider a 200 page that explains the link has expired.
  - **A plain `dict` reply fails with a 500.** It arrives as an `indigo.Dict` with no `content`, and the Web Server rejects that. Always return an `indigo.Dict` with `content` set.
  - **A plain `str` reply works**, sent as `application/json`.
  - **Props differ by request type:**

    | Request | Props |
    | --- | --- |
    | GET | `file_path`, `headers`, `incoming_request_method` |
    | Form POST | `body_params` instead of `file_path` |
    | JSON POST | `request_body` instead of `file_path` |

    `url_query_args` appears only when there is a query string. POSTs carry no `file_path`, as the source suggested.
  - **The browser sends `Origin` and `Sec-Fetch-Site` on POSTs through the reflector**, and the reflector adds `X-Forwarded-For` with the client IP. An `Origin` check is therefore possible.
- **CSRF defences that spike 7 shows will work:**
  - **Every request from another site arrived with `Sec-Fetch-Site: cross-site`,** and every cross-site POST carried `Origin: http://localhost:8000`. Same-site requests had `same-origin` and the reflector origin. Reject any state-changing request unless `Sec-Fetch-Site` is `same-origin`, or `Origin` equals the reflector or server origin.
  - **Require `Content-Type: application/json` on API POSTs.** Browsers can't send that from another site without a preflight, and the Web Server already refuses the preflight with a 405.
  - **Keep the CSRF token on forms**, as planned.
  - **Never change anything on a GET.** The `<img>` GET from another site arrived logged in.
- **The leaked `Authorization` header is Digest,** not Basic. It is a hashed response tied to a server nonce, not the password itself, but a plugin could still replay it while the nonce is valid.
- **Exceptions in another plugin's action reach the caller only as `RuntimeError('unable to convert python exception')`.** The details are in the event log only.
- **`__file__` is not defined in `plugin.py`** under Indigo's plugin host. The working directory is the bundle's `Contents/Server Plugin` folder.

## Results

Fill this in as you go. Record the Indigo version you tested on.

Tested on: Indigo 2026.1.0b2, API 3.9, Python 3.13.9. The plugin host runs in the logged-in GUI session (`Aqua`).

| # | Spike | Result | Notes |
| --- | --- | --- | --- |
| 1 | Swap bundle and `restart()` loads the new version | **Pass** | 1.0.1 → 1.0.2 with no server restart. The swap took 0.3 ms (staging is on the same volume). `restart(waitUntilDone=True)` returned after 2.8 s, and the target answered `reportVersion` 1.1 s later. `getPlugin().pluginVersion` showed the new version straight away. Indigo logs the new version even on the "Stopping" line. The plugin's working directory is its `Contents/Server Plugin` folder. The spike plugin's own update from 0.0.1 to 0.0.2 was done the same way by hand: the bundle was overwritten in `Plugins/` and the plugin restarted from the Indigo menu. Indigo loaded 0.0.2 with no prompt. |
| 2 | `open <bundle>.indigoPlugin` installs and enables without anyone at the server | **Fail for remote use** | `open` returned rc=0, but Indigo showed a dialog asking to install and enable the plugin, and it needs a click at the server Mac. After that click, Indigo moved the bundle out of `downloads/` (not copied) and enabled it. Installing a new plugin also restarted the Web Server plugin, which dropped the reflector connection. |
| 3 | Backups outside `Plugins/` are ignored, with no duplicate-ID warnings | **Pass** | Three backup bundles sat in `Preferences/Plugins/<spike id>/backups/<target id>/<version>-<time>/`. Runs passed at 12:28:54 and again at 12:30:17, after a full server restart at 12:29:20. Indigo still resolved the target to `Plugins/`. `getPluginList()` showed no duplicate IDs, and the event logs had no duplicate or target warnings. Restarting only the target did not restart the Web Server plugin. |
| 4 | `getInstallFolderPath()` and the disabled-plugins folder name | **Pass** | `getInstallFolderPath()` returns `/Library/Application Support/Perceptive Automation/Indigo 2026.1`. The disabled folder is `Plugins (Disabled)`. `getPluginList()` returned only the 18 enabled plugins, none of the 6 disabled ones. **Follow-up:** `getPluginList(includeDisabled=True)`, run from an Execute Script action, returned 26: the 18 enabled plus 8 disabled, each with `isEnabled()` False and `pluginFolderPath` in `Plugins (Disabled)/`. So the inventory needs no disk scan. Built-in plugins live in the same two folders, some as hidden bundles (`.Web Server.indigoPlugin`, `.Z-Wave.indigoPlugin`), and all have `com.indigodomo.` or `com.perceptiveautomation.` IDs. No disabled third-party plugin was in the store, so whether disabled plugins carry store data is untested. Which Indigo version added `includeDisabled` is unknown. |
| 5 | Self-restart comes back cleanly | **Pass** | From a menu callback, a background thread called `getPlugin(self.pluginId).restart(waitUntilDone=False)`. Indigo ran `shutdown()` normally, and the plugin was back 3.1 s later with a new pid. A marker file written before the restart was still there at `startup()`, so state can be handed across a self-restart. **The HTTP version also passed:** the handler sent its reply first and restarted 1 s later from a thread. The browser got the response, and the plugin was back after 4.4 s. |
| 6 | GET and POST through the reflector; reply format | **Pass** | GET, form POST and JSON `fetch` POST all reached the handler through `https://<name>.indigodomo.net`. See "Found while running" for the reply rules and headers. |
| 7 | Browser attaches credentials cross-site | **Yes, CSRF is possible** | The reflector uses HTTP **Digest** auth, and the browser attaches the saved Digest login to requests from another site. From `http://localhost:8000`, these reached the plugin authenticated with no prompt: a top-level form POST and an `<img>` GET. A no-cors `text/plain` `fetch` POST also reached it, but that ran after the iframe sign-in, so it may have used credentials entered there. The iframe form POST showed a sign-in prompt first (logins inside third-party frames are kept separate), then went through. The JSON `fetch` was blocked: its preflight `OPTIONS` got a 405 from the Web Server. The `session` cookie is `SameSite=Strict` and was never sent from another site, but Digest alone is enough. Tested in Safari; Chrome not tested. |
| 8 | Schedules: create, or only duplicate; which fields are writable | **Both work; timing is read-only** | `indigo.schedule` offers `create`, `duplicate`, `enable`, `execute`, `delete`, `moveToFolder`, `removeDelayedActions`, `displayInRemoteUI`, `getDependencies`, `add_tag` and `remove_tag`. `create(name=...)` returned a schedule but logged "Error: uninitialized absolute time", so it needs timing arguments whose names we don't know. `duplicate()` worked cleanly. On a schedule object only `name`, `description`, `enabled`, `configured`, `remoteDisplay`, `suppressLogging` and `upload` can be set. All timing fields are read-only: `timeType`, `dateType`, `absoluteTime`, `absoluteDate`, `absoluteDateTime`, `sunDelta`, `randomizeBy`. `replaceOnServer()` accepted the copy, but we didn't check that a changed field was saved. So a plugin can't retime an existing schedule; it can only enable, disable, run, rename or delete it. **Decision:** the plugin won't create or manage schedules. It keeps its own check timer, and users who want Indigo to control timing put the *Check for updates* action in their own schedule. |
| 9 | Plugin Store and GitHub Releases APIs | **Pass; GitHub is often ahead of the store** | The Plugin Store API isn't needed (spike 4). For GitHub, `/repos/{owner}/{repo}/releases` returned 200 for MQTT Connector, ShellyNGMQTT, HomeKitLink and Domio, one request each (rate limit 59 → 56). Responses are in `results/sources/`, which is gitignored. What they showed:<br>• **The store lags GitHub.** Domio's store version is 2026.5.0, but GitHub has stable v2026.5.2 and v2026.5.3 (December). HomeKitLink's store version is 0.8.05 (April), but GitHub has stable 0.8.45 and 0.8.53 (November).<br>• **Installed prereleases explain the MQTT mismatch.** The installed MQTT Connector 2025.0.1 is a GitHub prerelease; the newest stable is 2023.2.1, which is what the store shows.<br>• **GitHub gives `sha256` digests on release assets** uploaded since mid-2025: all recent ShellyNGMQTT and Domio assets, and MQTT 2025.0.1. Older assets and source zipballs have none.<br>• **Tags come with and without a `v` prefix.**<br>• **HomeKitLink publishes no assets**, only source zipballs. |
| 10 | HTML config dialogs (`<URL>` instead of fields) | **Works, but it is a browser tab, not a dialog** | Spike plugin 0.0.4, Indigo 2026.1, from a remote Indigo client. **Plugin config with a `<URL>`, and a menu item with a bare `<URL>`,** both open the client's **default browser** at the reflector URL (`https://<name>.indigodomo.net/message/<id>/config`). Indigo adds no buttons, and no dialog is involved. Requests reach the plugin from the reflector (`host: localhost:15950`, the client's public IP in `x-forwarded-for`).<br>• **Callbacks:** Indigo calls `getPrefsConfigUiValues()` when the page opens, but never `validatePrefsConfigUi` or `closedPrefsConfigUi`. The page must validate and save values itself.<br>• **Saving works:** form POST and JSON `fetch` POST both saved, and `indigo.server.savePluginPrefs()` wrote the `.indiPref` file at once.<br>• **Auth:** the Indigo client passes no credentials. Safari asks for the Digest login. It keeps that login in memory until it quits, so clearing cookies doesn't sign you out. Every request carries the Digest `authorization` header and the `session` cookie, as in spike 6.<br>• **Headers:** the first GET has `Sec-Fetch-Site: none` and no `Origin`, because an app opened it. Every POST has `Origin: https://<name>.indigodomo.net` and `Sec-Fetch-Site: same-origin`, in Safari 17.6 and 27.3. The planned CSRF check fits.<br>• **`window.close()`** works in Safari 27.3 but not 17.6, so pages should end with "you can close this tab" instead.<br>• **A `<URL>` inside a menu item's `<ConfigUI>`:** the plugin loaded, and opening the item logged `getMenuActionConfigUiValues('spike10configui')`, but the page was never requested and the client showed no dialog at all. So a menu item can either open a browser page (a bare `<URL>`) or show a native dialog, not both.<br>• **Not tested:** a LAN client that isn't connected through the reflector, Indigo Touch, and whether the value survives a plugin restart.<br>**Decision:** Phase 1 keeps native `PluginConfig.xml` fields, which give a real dialog with validation and no browser login. A web settings page belongs with the Phase 4 web UI and its CSRF protection. A bare `<MenuItem><URL>` is a good way to open that web UI from the Indigo client. |
