# Indigo Plugin Updater — Roadmap

## Goal and principles

Plugin Updater lets Indigo users check, approve, install and roll back plugin updates from any remote client, without sitting at the server Mac. The roadmap ships read-only value first and adds install powers only once each safety layer is in place.

- **Updates and rollbacks only.** The plugin never installs a plugin for the first time. Indigo asks for a click at the server Mac to install a new plugin, so first installs stay a manual step there.
- **Manual approval by default.** Automatic updates are opt-in, per plugin, and limited to patch releases.
- **Opening a link never installs.** Every install is a POST with a CSRF token, an `Origin` check and, optionally, a TOTP code.
- **Every install is reversible.** The previous version is kept outside the Plugins folder, so rollback is one action.
- **One install path.** Email links, the web UI, Indigo actions and schedules all feed the same job queue.
- **Allowlisted sources only.** The Plugin Store, as Indigo reports it, and GitHub Releases over HTTPS, with checksums where available.

## Phase 0 — Foundations and spikes

Phase 0 proves the Indigo assumptions the whole design rests on, with throwaway scripts on a test server. Each spike either confirms the plan or changes it before real code exists. The spikes ran on Indigo 2026.1.0b2; code and full results are in [`spikes/`](../../spikes/README.md).

- [x] Swap an enabled plugin's bundle on disk, then call `indigo.server.getPlugin(id).restart()`, and confirm the new version loads. **Works:** the new version loads in about 3 seconds, with no server restart.
- [x] Install a brand-new plugin by running `open <bundle>.indigoPlugin` in a subprocess from a plugin. **Doesn't work remotely:** Indigo shows an install dialog that needs a click at the server Mac, so first installs are out of scope.
- [x] Confirm backups stored outside the Plugins folder are ignored, and no duplicate-ID warnings appear. **Confirmed** for `Preferences/Plugins/<id>/backups/`, including across a server restart.
- [x] Confirm `getInstallFolderPath()` and the disabled-plugins folder name on your Indigo version. **Confirmed:** the disabled folder is `Plugins (Disabled)`. `getPluginList()` lists only enabled plugins. `PluginInfo` also carries Plugin Store update data.
- [x] Restart the updater plugin from inside itself and confirm it comes back cleanly. **Works** from a menu item and after an HTTP reply. A marker file survives the restart.
- [x] Serve a GET and a POST through `/message/<plugin id>/<action>/` via the reflector, and note the reply format. **Works.** POSTs carry no path, replies must be an `indigo.Dict` with `content`, and Indigo passes the user's `Authorization` header to plugins (reported to Indigo).
- [x] Run the CSRF test page against the handler to learn whether the browser attaches Indigo credentials cross-site. **Yes:** Safari attaches the Digest login to form POSTs and image GETs from other sites. The `session` cookie is `SameSite=Strict`, which doesn't help because the Digest login is enough.
- [x] Check whether `indigo.schedule` can be created or only duplicated, and which timing fields a plugin can change. **Both work, but timing fields are read-only,** so the plugin won't manage schedules.
- [x] Check the Plugin Store as a source. **No API call needed:** Indigo 2026.1 fills in `latestCompatibleVers`, `latestCompatibleDownloadURL` and related fields on `PluginInfo`.
- [x] Call the GitHub Releases API for a few real plugins and save sample responses (`spikes/check_sources.py`). **Works, and GitHub is often ahead of the store:** Domio and HomeKitLink had newer stable releases on GitHub. Recent release assets carry `sha256` digests.

## Phase 1 — Inventory and update checks (MVP)

Phase 1 ships a read-only plugin that knows what is installed and what is newer. It cannot change anything, so it is safe to release early and get feedback.

- [ ] Inventory: scan `Plugins/` and `Plugins (Disabled)/`, read each `Info.plist`, and tag running plugins with `getPluginList()`. That call lists enabled plugins only, so the disk scan is what finds disabled ones.
- [ ] Skip plugins bundled with Indigo, by ID prefix (`com.indigodomo.`, `com.perceptiveautomation.`). Their store matches can be wrong, and `includedWithServer` doesn't mark them all.
- [ ] Plugin Store source: read `storeName`, `latestCompatibleVers`, `latestCompatibleDownloadURL`, `latestRequiresIndigoVers` and the what's-new text from `indigo.server.getPlugin(id)`.
- [ ] GitHub source: take the repo from a GitHub download URL where there is one, with a user-editable override list. Use it for the full release list, which the store doesn't give. Check it for every plugin with a known repo, because stable releases often reach GitHub before the store. Accept tags with or without a `v` prefix.
- [ ] Version parsing: normalize tags into tuples, skip unparseable tags, and exclude drafts and prereleases by default.
- [ ] When the store's latest and GitHub's latest stable differ, keep both and label each by source ("Plugin Store" and "GitHub"). The event log summary, digest and web UI show both, and the user picks.
- [ ] Never offer a version older than the installed one. The store can lag behind what is installed.
- [ ] Classify each update as latest patch, latest minor or latest major. This needs the GitHub release list, because the store reports only its latest version.
- [ ] Cache GitHub release lists and respect the rate limit of 60 requests per hour unauthenticated.
- [ ] Check timer in `runConcurrentThread`, with the interval set in plugin preferences.
- [ ] "Check for updates" action, so native Indigo schedules can drive checks too.
- [ ] Expose a pending-update count as a device state for control pages.
- [ ] Log a summary of pending updates to the Indigo event log after each check.

## Phase 2 — Notifications

Phase 2 makes the plugin tell you about updates instead of waiting to be asked. It still installs nothing.

- [ ] "Updates available" event in `Events.xml`, fired once per check as a digest, not once per plugin.
- [ ] Event data on Indigo 2025.1+: a rendered `subject` and `body`, plus a structured `updates` list for scripts and Pushover.
- [ ] Fallback for older Indigo: write the subject and body to variables before firing the trigger.
- [ ] Plain-text email template using `string.Template`, overridable in plugin preferences.
- [ ] Only notify when something changed since the last digest, so the same updates don't repeat daily.
- [ ] Document a sample trigger that sends the digest with Indigo's Send Email action.

## Phase 3 — Installer, backups and rollback

Phase 3 adds the ability to change plugins, driven only from Indigo actions so it can be tested before anything is exposed remotely.

- [ ] Job queue with a worker thread, so action callbacks return immediately.
- [ ] Download to a temp folder over HTTPS and verify the asset's GitHub `sha256` digest where there is one. Store download URLs usually point at the same GitHub asset, so the digest covers store downloads too.
- [ ] Unzip with `zipfile`, find the bundle even inside a wrapper folder (GitHub source zipballs have one), then validate the bundle ID, `ServerApiVersion` and minimum Indigo version from `Info.plist`.
- [ ] Strip `com.apple.quarantine` with `xattr -dr`, and flag bundles that contain native code (Mach-O files).
- [ ] Atomic swap: stage on the same volume, move the old bundle to `Preferences/Plugins/<our id>/backups/`, rename the new one in, and call `getPlugin(id).restart()`.
- [ ] Keep N previous versions per plugin, with N set in preferences (default 1).
- [ ] Actions: update to latest patch, minor or major; update to a specific version (cascading menus fed from the cache); roll back.
- [ ] Warn on major releases and downgrades in action dialogs.
- [ ] "Update completed" and "Update failed" events with event data.
- [ ] Self-update last: swap its own bundle and write a marker file. Then restart itself from a thread without waiting, and report the result from the marker at startup.

## Phase 4 — Remote web UI and email confirmation

Phase 4 brings install powers to remote clients through the Indigo reflector, with the CSRF defences in place from the first release.

- [ ] One hidden HTTP-handler action per endpoint: pages, JSON API and job status. POSTs carry no path, so path segments can route GETs only.
- [ ] Always reply with an `indigo.Dict` holding `status`, `headers` and `content`. A plain dict gives a 500.
- [ ] Never log, store or echo request headers. Indigo passes the user's `Authorization` header to plugins. Read only `Origin`, `Sec-Fetch-Site`, `Content-Type` and `X-Forwarded-For`.
- [ ] Self-contained, mobile-first page: phone layout by default, centered column from about 768px, card layout from about 1024px.
- [ ] Screens: plugin list, plugin detail with version picker and rollback, confirm and progress.
- [ ] Reject any state-changing request unless `Sec-Fetch-Site` is `same-origin` or `Origin` matches the reflector or server. The browser attaches the Digest login to requests from other sites.
- [ ] CSRF token on every form POST, and API POSTs only as `application/json`. Indigo refuses the preflight that a cross-site JSON request needs.
- [ ] GETs never change state.
- [ ] One-time confirmation tokens: `secrets.token_urlsafe(32)`, bound to plugin, version and checksum, expiring in 48–72 hours.
- [ ] Review links in the digest email, opening a confirm page (GET) that installs only on POST.
- [ ] Show a "link expired" page for used, expired or superseded tokens. Indigo logs a warning for every 4xx reply, so prefer a 200 page to 410 Gone.
- [ ] Progress polling from `/job/<id>`, and a result email when the job finishes.
- [ ] Pick the visual direction from the canvas sketches (currently the one-mode grey industrial style).

## Phase 5 — Hardening and optional extras

Phase 5 adds features that are useful but not needed for a safe first release.

- [ ] Optional TOTP: enrollment shown only in the server-side config dialog, ±1 time step, no code reuse, lockout after failures, recovery codes.
- [ ] Enforce TOTP on every install path when enabled, including the setting that turns it off.
- [ ] Opt-in automatic updates, per plugin, limited to patch releases.
- [ ] Show `codesign` status for bundles with native code.
- [ ] Activity screen: history of checks, installs and rollbacks.
- [ ] Optional dimmed palette when the phone is in dark mode.

## Open questions and risks

| Question or risk | Why it matters | Settled by |
| --- | --- | --- |
| Which Indigo version added the store fields on `PluginInfo`, and how often does Indigo refresh them? | Sets the minimum Indigo version, or whether older versions need another Plugin Store source | Test on Indigo 2025.x; ask Indigo |
| Older releases and source zipballs lack checksums, and the store gives none | Verification falls back to HTTPS and the allowlist only. GitHub assets uploaded since mid-2025 have `sha256` digests. | Phase 3 design |
| A compromised source could ship malicious code | The plugin runs arbitrary code as the Indigo user | Allowlist, manual approval, native-code warnings |
| Native code blocked by Gatekeeper on a headless server | A plugin fails to start with no visible prompt | Phase 3 quarantine handling and test |
| Self-update interrupts its own HTTP reply or job | Update could fail halfway | Phase 0 showed reply-then-restart works; Phase 3 self-update ordering |
| Indigo passes the user's Digest `Authorization` header to every plugin's HTTP handler | Any plugin, ours included, could leak or replay it | Reported to Indigo; we never log or store headers |

Settled in Phase 0:

- **First installs:** `open` needs a click at the server Mac, so the plugin handles updates and rollbacks only.
- **Cross-site credentials:** Safari attaches the Digest login to requests from other sites, so the CSRF defences are required.
- **Plugin Store:** Indigo 2026.1 provides the store data itself, so the plugin calls no store API.
- **Store and GitHub disagree:** GitHub often has newer stable releases than the store. When their latest versions differ, the plugin shows both, labelled by source, and the user picks.
- **Schedules:** timing fields are read-only, so the plugin won't manage schedules. Users put the *Check for updates* action in their own.

## Milestones

&#91;embedded content: roadmap · 6 phases, each ending in a gate or release\]

Each phase ends in a release you can use on its own; the version numbers are suggestions.
