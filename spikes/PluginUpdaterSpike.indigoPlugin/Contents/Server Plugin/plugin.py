"""Plugin Updater, Phase 0 spikes.

Throwaway code. Each menu item runs one spike from docs/plans/0001-ROADMAP.md and
logs lines starting with "SPIKE <n> |" to the Indigo event log. See spikes/README.md.
"""

import collections
import datetime
import glob
import html
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import traceback

import indigo

TARGET_ID = "com.lionsheeptechnology.PluginUpdaterSpikeTarget"
TARGET_NAME = "PU Spike Target"
TARGET_BUNDLE = f"{TARGET_NAME}.indigoPlugin"

# Indigo's plugin host does not define __file__ in plugin.py, so use the working directory.
TARGET_PLUGIN_PY = '''\
import os
import indigo


class Plugin(indigo.PluginBase):
    def startup(self):
        self.logger.info(f"PU Spike Target {self.pluginVersion} started, cwd {os.getcwd()}")

    def report_version(self, action, dev=None, caller_waiting_for_result=None):
        reply = indigo.Dict()
        reply["version"] = self.pluginVersion
        reply["cwd"] = os.getcwd()
        return reply
'''

# PluginInfo fields found by spike 4 on Indigo 2026.1 that look like Plugin Store data.
STORE_FIELDS = (
    "includedWithServer", "storeName", "latestVers", "latestReleaseDate", "latestRequiresIndigoVers",
    "compatibleUpdateAvailable", "incompatibleUpdateAvailable", "latestCompatibleVers",
    "latestCompatibleReleaseDate", "latestCompatibleDownloadURL", "latestCompatibleDownloadCount",
    "storePluginURL",
)

TARGET_ACTIONS_XML = '''\
<?xml version="1.0"?>
<Actions>
    <Action id="reportVersion" uiPath="hidden">
        <Name>Report version</Name>
        <CallbackMethod>report_version</CallbackMethod>
    </Action>
</Actions>
'''


# Spike 10 logs these header values. Every other header is logged by name only, and never
# Authorization or Cookie values.
SAFE_HEADERS = (
    "host", "origin", "referer", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest",
    "user-agent", "content-type", "x-forwarded-for",
)
SPIKE10_PREF = "spike10TestValue"


def public_names(obj):
    return sorted(n for n in dir(obj) if not n.startswith("_"))


def to_plain(value):
    """Turn indigo.Dict / indigo.List (possibly nested) into plain Python types."""
    if hasattr(value, "to_dict"):
        return {k: to_plain(v) for k, v in value.to_dict().items()}
    if hasattr(value, "to_list"):
        return [to_plain(v) for v in value.to_list()]
    if hasattr(indigo, "List") and isinstance(value, indigo.List):
        return [to_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    return value


class Plugin(indigo.PluginBase):
    def __init__(self, plugin_id, display_name, version, prefs, **kwargs):
        super().__init__(plugin_id, display_name, version, prefs, **kwargs)
        self.http_log = collections.deque(maxlen=50)

    # ------------------------------------------------------------------ helpers

    @property
    def install_dir(self):
        return indigo.server.getInstallFolderPath()

    @property
    def plugins_dir(self):
        return os.path.join(self.install_dir, "Plugins")

    @property
    def data_dir(self):
        path = os.path.join(self.install_dir, "Preferences", "Plugins", self.pluginId)
        os.makedirs(path, exist_ok=True)
        return path

    @property
    def restart_marker(self):
        return os.path.join(self.data_dir, "spike5-restart.json")

    def log(self, spike, message):
        self.logger.info(f"SPIKE {spike} | {message}")

    def warn(self, spike, message):
        self.logger.warning(f"SPIKE {spike} | {message}")

    def in_thread(self, spike, func, *args):
        def runner():
            try:
                func(*args)
            except Exception:
                self.logger.error(f"SPIKE {spike} | crashed:\n{traceback.format_exc()}")
        threading.Thread(target=runner, name=f"spike{spike}", daemon=True).start()

    def build_target(self, parent_dir, version):
        """Write a minimal target plugin bundle at parent_dir/TARGET_BUNDLE."""
        bundle = os.path.join(parent_dir, TARGET_BUNDLE)
        if os.path.exists(bundle):
            shutil.rmtree(bundle)
        server = os.path.join(bundle, "Contents", "Server Plugin")
        os.makedirs(server)
        info = {
            "PluginVersion": version,
            "ServerApiVersion": "3.0",
            "CFBundleDisplayName": TARGET_NAME,
            "CFBundleIdentifier": TARGET_ID,
            "CFBundleVersion": version,
        }
        with open(os.path.join(bundle, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump(info, f)
        with open(os.path.join(server, "plugin.py"), "w") as f:
            f.write(TARGET_PLUGIN_PY)
        with open(os.path.join(server, "Actions.xml"), "w") as f:
            f.write(TARGET_ACTIONS_XML)
        return bundle

    def target_state(self):
        info = indigo.server.getPlugin(TARGET_ID)
        folder = info.pluginFolderPath or ""
        return {
            "folder": folder,
            "installed": bool(folder),
            "enabled": bool(folder) and info.isEnabled(),
            "running": bool(folder) and info.isRunning(),
            "version": getattr(info, "pluginVersion", None),
        }

    def ask_target_version(self, timeout=30):
        """Ask the running target which version it is. Retries while it starts up."""
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                reply = indigo.server.getPlugin(TARGET_ID).executeAction("reportVersion", waitUntilDone=True)
                return to_plain(reply)
            except Exception as exc:
                last_error = exc
                time.sleep(1)
        return {"error": repr(last_error)}

    @staticmethod
    def restart_plugin(info, wait):
        try:
            info.restart(waitUntilDone=wait)
        except TypeError:
            info.restart()

    @staticmethod
    def shell(*cmd):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return f"rc={p.returncode} out={p.stdout.strip()!r} err={p.stderr.strip()!r}"
        except Exception as exc:
            return f"failed: {exc!r}"

    # ------------------------------------------------------------------ lifecycle

    def startup(self):
        self.logger.info(f"Plugin Updater Spikes {self.pluginVersion} started. Data folder: {self.data_dir}")
        if os.path.exists(self.restart_marker):
            try:
                with open(self.restart_marker) as f:
                    marker = json.load(f)
                elapsed = time.time() - marker["requested_at"]
                self.log(5, f"PASS: came back {elapsed:.1f}s after a self-restart requested via {marker['source']}")
            except Exception as exc:
                self.warn(5, f"restart marker unreadable: {exc!r}")
            os.remove(self.restart_marker)

    def shutdown(self):
        if os.path.exists(self.restart_marker):
            self.log(5, "shutdown() called during self-restart")

    # ------------------------------------------------------------------ spike 4

    def spike4_paths(self, *args):
        s = 4
        self.log(s, f"Indigo version={indigo.server.version} apiVersion={indigo.server.apiVersion}")
        self.log(s, f"Python {sys.version.split()[0]} at {sys.executable}")
        self.log(s, f"getInstallFolderPath() = {self.install_dir!r}")
        self.log(s, f"uid={os.getuid()} launchctl managername: {self.shell('/bin/launchctl', 'managername')}")

        for entry in sorted(os.listdir(self.install_dir)):
            full = os.path.join(self.install_dir, entry)
            if entry.lower().startswith("plugin") and os.path.isdir(full):
                bundles = sorted(e for e in os.listdir(full) if e.endswith(".indigoPlugin"))
                self.log(s, f"folder {entry!r}: {len(bundles)} bundles")

        if hasattr(indigo.server, "getPluginList"):
            folders = collections.Counter()
            for info in indigo.server.getPluginList():
                parent = os.path.basename(os.path.dirname(info.pluginFolderPath or ""))
                folders[(parent, info.isEnabled())] += 1
                self.log(s, f"plugin {info.pluginId} v{info.pluginVersion} enabled={info.isEnabled()} in {parent!r}")
            for (parent, enabled), n in sorted(folders.items()):
                self.log(s, f"summary: {n} plugins with enabled={enabled} live in {parent!r}")
            for info in indigo.server.getPluginList():
                fields = {}
                for name in STORE_FIELDS:
                    try:
                        fields[name] = getattr(info, name)
                    except Exception as exc:
                        fields[name] = f"<{exc!r}>"
                self.log(s, f"store {info.pluginId} v{info.pluginVersion}: {fields}")
        else:
            self.warn(s, "indigo.server.getPluginList() does not exist on this version")

        self.log(s, f"PluginInfo API: {public_names(indigo.server.getPlugin(self.pluginId))}")
        names = [n for n in public_names(indigo.server) if any(k in n.lower() for k in ("plugin", "install", "folder", "reflector", "url"))]
        self.log(s, f"indigo.server plugin/path API: {names}")

    # ------------------------------------------------------------------ spike 2

    def spike2_open_install(self, *args):
        self.in_thread(2, self._spike2)

    def _spike2(self):
        s = 2
        state = self.target_state()
        if state["installed"]:
            self.warn(s, f"target already installed at {state['folder']!r}; delete it (see README) to rerun")
            return
        downloads = os.path.join(self.data_dir, "downloads")
        os.makedirs(downloads, exist_ok=True)
        bundle = self.build_target(downloads, "1.0.0")
        self.log(s, f"built target 1.0.0 at {bundle!r}")
        self.log(s, f"launchctl managername: {self.shell('/bin/launchctl', 'managername')}")
        self.log(s, f"open: {self.shell('/usr/bin/open', bundle)}")

        last = None
        deadline = time.time() + 180
        while time.time() < deadline:
            state = self.target_state()
            if state != last:
                self.log(s, f"t+{180 - (deadline - time.time()):.0f}s target state: {state}")
                last = state
            if state["running"]:
                break
            time.sleep(2)

        self.log(s, f"downloaded bundle still present after install: {os.path.exists(bundle)}")
        if state["running"]:
            self.log(s, f"PASS: installed, enabled and running. Target says: {self.ask_target_version()}")
        elif state["installed"]:
            self.warn(s, "PARTIAL: installed but not running. Check the server Mac's screen for a dialog.")
        else:
            self.warn(s, "FAIL: not installed after 180s. Check the server Mac's screen for a dialog.")

    # ------------------------------------------------------------------ spike 1

    def spike1_swap_and_restart(self, *args):
        self.in_thread(1, self._spike1)

    def _spike1(self):
        s = 1
        state = self.target_state()
        if not state["running"]:
            self.warn(s, f"target must be installed and running first (run spike 2). State: {state}")
            return
        old_version = indigo.server.getPlugin(TARGET_ID).pluginVersion
        self.log(s, f"target answers before the swap: {self.ask_target_version(timeout=5)}")
        major, minor, patch = (int(x) for x in old_version.split("."))
        new_version = f"{major}.{minor}.{patch + 1}"
        live = state["folder"]
        self.log(s, f"target {old_version} running from {live!r}")

        staging = os.path.join(self.data_dir, "staging")
        os.makedirs(staging, exist_ok=True)
        staged = self.build_target(staging, new_version)
        same_volume = os.stat(staging).st_dev == os.stat(os.path.dirname(live)).st_dev
        self.log(s, f"staged {new_version} at {staged!r}; same volume as Plugins: {same_volume}")

        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = os.path.join(self.data_dir, "backups", TARGET_ID, f"{old_version}-{stamp}")
        os.makedirs(backup_dir)
        backup = os.path.join(backup_dir, os.path.basename(live))
        t0 = time.time()
        os.rename(live, backup)
        os.rename(staged, live)
        self.log(s, f"swapped in {(time.time() - t0) * 1000:.1f} ms; old bundle backed up to {backup!r}")

        t0 = time.time()
        self.restart_plugin(indigo.server.getPlugin(TARGET_ID), wait=True)
        self.log(s, f"restart(waitUntilDone=True) returned after {time.time() - t0:.1f}s")
        after = self.ask_target_version()
        info_version = indigo.server.getPlugin(TARGET_ID).pluginVersion
        self.log(s, f"target now says {after}; getPlugin().pluginVersion = {info_version!r}")
        if after.get("version") == new_version:
            self.log(s, f"PASS: {old_version} -> {new_version} loaded without a server restart")
        else:
            self.warn(s, f"FAIL: expected {new_version}")

    # ------------------------------------------------------------------ spike 3

    def spike3_backups(self, *args):
        s = 3
        backups = os.path.join(self.data_dir, "backups")
        found = sorted(glob.glob(os.path.join(backups, "*", "*", "*.indigoPlugin")))
        self.log(s, f"{len(found)} backup bundles under {backups!r}")
        for path in found:
            self.log(s, f"  {os.path.relpath(path, backups)}")
        if not found:
            self.warn(s, "no backups yet; run spike 1 first")

        state = self.target_state()
        under_plugins = state["folder"].startswith(self.plugins_dir + os.sep)
        self.log(s, f"Indigo resolves the target to {state['folder']!r} (inside Plugins/: {under_plugins})")

        if hasattr(indigo.server, "getPluginList"):
            counts = collections.Counter(p.pluginId for p in indigo.server.getPluginList())
            dupes = {k: v for k, v in counts.items() if v > 1}
            self.log(s, f"getPluginList() duplicate IDs: {dupes or 'none'}")

        logs = sorted(glob.glob(os.path.join(self.install_dir, "Logs", "*Events.txt")))[-2:]
        hits = []
        for path in logs:
            with open(path, errors="replace") as f:
                for line in f:
                    if "SPIKE " in line:
                        continue  # our own log lines
                    low = line.lower()
                    if "duplicate" in low or (TARGET_ID.lower() in low and ("error" in low or "warning" in low)):
                        hits.append(f"{os.path.basename(path)}: {line.strip()}")
        self.log(s, f"scanned {[os.path.basename(p) for p in logs]} for duplicate/target warnings: {len(hits)} hits")
        for hit in hits[-20:]:
            self.warn(s, hit)
        if found and under_plugins and not hits:
            self.log(s, "PASS so far. Restart the Indigo server, then run spike 3 again to confirm.")

    # ------------------------------------------------------------------ spike 5

    def request_self_restart(self, source, delay):
        with open(self.restart_marker, "w") as f:
            json.dump({"requested_at": time.time(), "source": source}, f)
        self.log(5, f"restarting self in {delay}s (requested via {source})")

        def later():
            time.sleep(delay)
            self.restart_plugin(indigo.server.getPlugin(self.pluginId), wait=False)

        threading.Thread(target=later, daemon=True).start()

    def spike5_restart_self(self, *args):
        self.request_self_restart("menu", delay=0)

    # ------------------------------------------------------------------ spike 8

    def spike8_schedules(self, values_dict, *args):
        s = 8
        self.log(s, f"indigo.schedule offers: {public_names(indigo.schedule)}")

        if hasattr(indigo.schedule, "create"):
            try:
                created = indigo.schedule.create(name="PU Spike create test")
            except Exception as exc:
                self.log(s, f"create(name=...) failed: {exc!r}")
            else:
                self.log(s, f"create(name=...) WORKED: id={created.id}. Deleting it.")
                indigo.schedule.delete(created)

        sched_id = values_dict.get("scheduleId")
        if not sched_id:
            self.log(s, "no schedule picked; skipping the duplicate test")
            return True
        original = indigo.schedules[int(sched_id)]
        if original.enabled:
            self.warn(s, f"{original.name!r} is enabled. Pick a disabled throwaway schedule (see README).")
            return True

        fields = {n: getattr(original, n) for n in public_names(original) if not callable(getattr(original, n))}
        for name, value in fields.items():
            self.log(s, f"original.{name} = {value!r}")

        dup = indigo.schedule.duplicate(original, duplicateName=f"{original.name} (PU spike copy)")
        try:
            indigo.schedule.enable(dup, value=False)
            self.log(s, f"duplicate WORKED: id={dup.id}, disabled straight away")
            writable, read_only = [], []
            for name in fields:
                try:
                    setattr(dup, name, getattr(dup, name))
                    writable.append(name)
                except Exception:
                    read_only.append(name)
            self.log(s, f"writable fields: {writable}")
            self.log(s, f"read-only fields: {read_only}")
            try:
                dup.replaceOnServer()
                self.log(s, "replaceOnServer() accepted the copy")
            except Exception as exc:
                self.log(s, f"replaceOnServer() failed: {exc!r}")
        finally:
            indigo.schedule.delete(dup)
            self.log(s, "copy deleted")
        return True

    # ------------------------------------------------------------------ spikes 6 and 7

    def log_http_urls(self, *args):
        path = f"/message/{self.pluginId}/http/"
        self.log(6, f"handler path: {path}  (prefix with your reflector URL, e.g. https://NAME.indigodomo.net)")
        self.log(6, f"request log:  {path}log")
        self.log(7, "open spikes/csrf-test.html from another origin; see README")

    def http_reply(self, status, content, content_type):
        reply = indigo.Dict()
        reply["status"] = status
        headers = indigo.Dict()
        headers["Content-Type"] = content_type
        reply["headers"] = headers
        reply["content"] = content
        return reply

    def handle_http(self, action, dev=None, caller_waiting_for_result=None):
        props = to_plain(action.props)
        method = props.get("incoming_request_method", "?")
        headers = {str(k).lower(): v for k, v in (props.get("headers") or {}).items()}
        path = props.get("file_path") or []
        query = props.get("url_query_args") or {}
        form = props.get("body_params") or {}
        body = props.get("request_body")
        variant = form.get("csrf_test") or query.get("csrf_test")
        if not variant and body:
            try:
                variant = json.loads(body).get("csrf_test")
            except Exception:
                variant = "raw-body" if "csrf_test" in body else None

        entry = {
            "time": datetime.datetime.now().isoformat(timespec="seconds"),
            "method": method,
            "file_path": path,
            "csrf_test": variant,
            "origin": headers.get("origin"),
            "referer": headers.get("referer"),
            "sec-fetch-site": headers.get("sec-fetch-site"),
            "sec-fetch-mode": headers.get("sec-fetch-mode"),
            "content-type": headers.get("content-type"),
            "cookie_present": "cookie" in headers,
            "authorization_present": "authorization" in headers,
            # Scheme only (Basic, Digest, Bearer...). Never log the credential itself.
            "authorization_scheme": str(headers.get("authorization", "")).split(" ", 1)[0] or None,
            "cookie_names": sorted(c.split("=", 1)[0].strip() for c in str(headers.get("cookie", "")).split(";") if "=" in c),
            "x-forwarded-for": headers.get("x-forwarded-for"),
            "query": query,
            "form": form,
            "body": body,
            "prop_keys": sorted(props),
        }
        self.http_log.append(entry)
        self.log("6/7", json.dumps(entry))

        if method == "POST":
            if form.get("action") == "restart":
                self.request_self_restart("http POST", delay=1)
            return self.http_reply(200, json.dumps({"received": entry}, indent=2), "application/json")

        route = path[0] if path else ""
        if route == "log":
            return self.http_reply(200, json.dumps(list(self.http_log), indent=2), "application/json")
        if route == "json":
            return {"note": "plain dict returned from the action", "ok": True}
        if route == "text":
            return "plain string returned from the action"
        if route == "status":
            return self.http_reply(int(path[1]) if len(path) > 1 else 418, "custom status", "text/plain")
        return self.http_reply(200, self.index_page(entry, headers, props), "text/html; charset=utf-8")

    # ------------------------------------------------------------------ spike 10

    # Indigo's own prefs callbacks. With a <URL> in PluginConfig.xml, are they still called?
    def getPrefsConfigUiValues(self):
        self.log(10, "getPrefsConfigUiValues() called")
        return super().getPrefsConfigUiValues()

    def validatePrefsConfigUi(self, values_dict):
        self.log(10, f"validatePrefsConfigUi() called with keys {sorted(values_dict.keys())}")
        return True, values_dict

    def closedPrefsConfigUi(self, values_dict, user_cancelled):
        self.log(10, f"closedPrefsConfigUi() called, user_cancelled={user_cancelled}, keys {sorted(values_dict.keys())}")

    # The menu item with a <URL> inside its ConfigUI. Are these called?
    def getMenuActionConfigUiValues(self, menu_id):
        self.log(10, f"getMenuActionConfigUiValues({menu_id!r}) called")
        return super().getMenuActionConfigUiValues(menu_id)

    def spike10_menu_callback(self, values_dict=None, menu_id=None):
        keys = sorted(values_dict.keys()) if values_dict is not None else None
        self.log(10, f"menu ConfigUI callback called: menu_id={menu_id!r}, keys {keys}")
        return True

    def spike10_log_prefs(self, *args):
        s = 10
        self.log(s, f"pluginPrefs[{SPIKE10_PREF!r}] = {self.pluginPrefs.get(SPIKE10_PREF)!r}; keys {sorted(self.pluginPrefs.keys())}")
        path = os.path.join(self.install_dir, "Preferences", "Plugins", f"{self.pluginId}.indiPref")
        if not os.path.exists(path):
            self.warn(s, f"prefs file not found at {path!r}")
            return
        with open(path, errors="replace") as f:
            text = f.read()
        value = self.pluginPrefs.get(SPIKE10_PREF)
        on_disk = bool(value) and html.escape(str(value)) in text
        modified = datetime.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
        self.log(s, f"prefs file {path!r} modified {modified}; current value on disk: {on_disk}")

    def config_page(self, action, dev=None, caller_waiting_for_result=None):
        s = 10
        props = to_plain(action.props)
        headers = {str(k).lower(): v for k, v in (props.get("headers") or {}).items()}
        method = props.get("incoming_request_method", "?")
        form = props.get("body_params") or {}
        body = props.get("request_body")
        data = dict(form)
        if body and "json" in str(headers.get("content-type", "")):
            try:
                data = json.loads(body)
            except ValueError:
                data = {"unparseable_body": True}

        info = {
            "method": method,
            "file_path": props.get("file_path"),
            "query": props.get("url_query_args"),
            "data": data,
            "prop_keys": sorted(props),
            "header_names": sorted(headers),
            # Scheme only (Basic, Digest, Bearer...). Never log the credential itself.
            "authorization_scheme": str(headers.get("authorization", "")).split(" ", 1)[0] or None,
            "cookie_names": sorted(c.split("=", 1)[0].strip() for c in str(headers.get("cookie", "")).split(";") if "=" in c),
        }
        for name in SAFE_HEADERS:
            value = headers.get(name)
            # The referer could carry an api-key query argument, so drop its query string
            info[name] = value.split("?", 1)[0] if name == "referer" and value else value
        self.log(s, json.dumps(info))

        message = ""
        if method == "POST":
            if data.get("via") == "probe":
                return self.http_reply(200, json.dumps({"ok": True}), "application/json")
            value = str(data.get("testValue", ""))[:100]
            self.pluginPrefs[SPIKE10_PREF] = value
            indigo.server.savePluginPrefs()
            message = f"Saved {value!r} via {data.get('via')} at {datetime.datetime.now():%H:%M:%S}"
            self.log(s, f"{message} (opened from {data.get('source')})")
            if data.get("via") == "fetch-json":
                return self.http_reply(200, json.dumps({"saved": value}), "application/json")

        source = (props.get("file_path") or ["plugin-config"])[0] if method == "GET" else data.get("source", "?")
        page = self.config_page_html(source, str(self.pluginPrefs.get(SPIKE10_PREF, "")), message)
        return self.http_reply(200, page, "text/html; charset=utf-8")

    @staticmethod
    def config_page_html(source, value, message):
        esc = html.escape
        return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PU spike 10 config</title>
<style>body{{font:14px -apple-system,sans-serif;margin:1rem;max-width:40rem}}
button{{margin:4px 4px 4px 0}}pre{{background:#f4f4f4;padding:8px;white-space:pre-wrap}}</style></head>
<body>
<h1>Spike 10: HTML config dialog</h1>
<p>Opened from: <b>{esc(source)}</b>. Loaded {datetime.datetime.now():%H:%M:%S}.</p>
<p>Saved value: <b>{esc(value) or "(none)"}</b></p>
<p><b>{esc(message)}</b></p>
<form method="post" action="">
<input type="hidden" name="via" value="form"><input type="hidden" name="source" value="{esc(source)}">
<input name="testValue" value="{esc(value)}"> <button>Save (form POST)</button></form>
<button onclick="saveJson()">Save (fetch JSON POST)</button>
<button onclick="window.close()">window.close()</button>
<pre id="out"></pre>
<script>
const env = {{via: "probe", source: {json.dumps(source)}, href: location.href, userAgent: navigator.userAgent,
  inFrame: window.parent !== window, hasOpener: !!window.opener, viewport: innerWidth + "x" + innerHeight,
  historyLength: history.length}};
document.getElementById("out").textContent = JSON.stringify(env, null, 2);
fetch(location.pathname, {{method: "POST", headers: {{"Content-Type": "application/json"}}, body: JSON.stringify(env)}})
  .then(r => document.getElementById("out").textContent += "\\nprobe POST: " + r.status)
  .catch(e => document.getElementById("out").textContent += "\\nprobe POST failed: " + e);
async function saveJson() {{
  const testValue = document.querySelector("input[name=testValue]").value;
  const r = await fetch(location.pathname, {{method: "POST", headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{via: "fetch-json", source: {json.dumps(source)}, testValue}})}});
  document.getElementById("out").textContent += "\\nfetch JSON POST: " + r.status + " " + await r.text();
}}
</script>
</body></html>"""

    @staticmethod
    def index_page(entry, headers, props):
        esc = html.escape
        rows = "".join(f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td></tr>" for k, v in sorted(headers.items()))
        return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PU spike handler</title>
<style>body{{font:14px -apple-system,sans-serif;margin:1rem;max-width:60rem}}
td{{border-bottom:1px solid #ddd;padding:2px 6px;vertical-align:top;word-break:break-all}}
button{{margin:4px 4px 4px 0}}pre{{background:#f4f4f4;padding:8px;white-space:pre-wrap}}</style></head>
<body>
<h1>Plugin Updater spike handler</h1>
<p>Props keys the web server passed: <code>{esc(', '.join(entry['prop_keys']))}</code></p>
<h2>Same-origin tests (spike 6)</h2>
<form method="post" action=""><input type="hidden" name="csrf_test" value="same-origin-form">
<button>Form POST</button></form>
<button onclick="jsonPost()">fetch POST (JSON)</button>
<form method="post" action="" onsubmit="return confirm('Restart the spike plugin?')">
<input type="hidden" name="action" value="restart"><button>POST: reply, then restart self (spike 5)</button></form>
<p><a href="log">Request log</a> · <a href="json">plain dict reply</a> · <a href="text">plain string reply</a> · <a href="status/418">status 418</a></p>
<pre id="out"></pre>
<h2>Headers this request arrived with</h2><table>{rows}</table>
<script>
async function jsonPost() {{
  const r = await fetch(location.pathname, {{method: "POST", headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{csrf_test: "same-origin-fetch-json"}})}});
  document.getElementById("out").textContent = r.status + " " + r.headers.get("content-type") + "\\n" + await r.text();
}}
</script>
</body></html>"""
