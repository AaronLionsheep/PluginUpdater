#!/usr/bin/env python3
"""Spike 9: call the Plugin Store and GitHub Releases APIs and save sample responses.

Runs anywhere with Python 3 (no Indigo needed). Standard library only.

    python3 spikes/check_sources.py
    python3 spikes/check_sources.py --plugin com.example.plugin=owner/repo ...

Responses are written to spikes/results/sources/. Set GITHUB_TOKEN to test the
authenticated rate limit; without it GitHub allows 60 requests per hour.
"""

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

# The Plugin Store endpoint is a guess to confirm. Pass --store-url to try others;
# "{id}" is replaced with the URL-encoded plugin ID.
DEFAULT_STORE_URL = "https://api.indigodomo.com/api/v2/pluginstore/plugin-version-info.json?pluginId={id}"

DEFAULT_PLUGINS = {
    "com.flyingdiver.indigoplugin.mqtt": "FlyingDiver/Indigo-MQTT",
    "com.lionsheeptechnology.ShellyNGMQTT": "AaronLionsheep/ShellyNGMQTT",
    "com.lionsheeptechnology.Frigate": "AaronLionsheep/Frigate",
    "com.lionsheeptechnology.SmartRent": "AaronLionsheep/SmartRent",
}

OUT = pathlib.Path(__file__).resolve().parent / "results" / "sources"


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "plugin-updater-spike", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except urllib.error.URLError as e:
        return None, {}, str(e.reason).encode()


def save(name, status, headers, body):
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        payload = json.loads(body)
    except ValueError:
        payload = body.decode("utf-8", "replace")
    keep = {k: v for k, v in headers.items() if k.lower().startswith(("x-ratelimit", "content-type", "etag", "link"))}
    (OUT / f"{name}.json").write_text(json.dumps({"status": status, "headers": keep, "body": payload}, indent=2))
    return payload


def check_store(plugin_id, url_template):
    url = url_template.format(id=urllib.parse.quote(plugin_id))
    status, headers, body = fetch(url)
    payload = save(f"store-{plugin_id}", status, headers, body)
    summary = payload if isinstance(payload, str) else json.dumps(payload)
    print(f"  store   HTTP {status}  {summary[:200]}")


def check_github(plugin_id, repo):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    status, resp_headers, body = fetch(f"https://api.github.com/repos/{repo}/releases?per_page=10", headers)
    payload = save(f"github-{plugin_id}", status, resp_headers, body)
    remaining = resp_headers.get("X-RateLimit-Remaining") or resp_headers.get("x-ratelimit-remaining")
    if status != 200 or not isinstance(payload, list):
        print(f"  github  HTTP {status}  {str(payload)[:200]}")
        return
    print(f"  github  HTTP {status}  {len(payload)} releases, rate limit remaining {remaining}")
    for rel in payload[:5]:
        assets = [a["name"] for a in rel.get("assets", [])]
        digests = [a.get("digest") for a in rel.get("assets", []) if a.get("digest")]
        print(f"    {rel['tag_name']:<14} draft={rel['draft']} pre={rel['prerelease']} "
              f"assets={assets} zipball={'yes' if rel.get('zipball_url') else 'no'} digests={len(digests)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", action="append", metavar="ID=OWNER/REPO",
                    help="plugin to check; repeat for more (default: a built-in list)")
    ap.add_argument("--store-url", nargs="?", const=DEFAULT_STORE_URL, default=None,
                    help="also try a Plugin Store URL template with {id} (off by default; Indigo 2026.1 "
                         "provides store data on PluginInfo, see spike 4)")
    args = ap.parse_args()

    plugins = dict(p.split("=", 1) for p in args.plugin) if args.plugin else DEFAULT_PLUGINS
    for plugin_id, repo in plugins.items():
        print(f"{plugin_id}  ({repo})")
        if args.store_url:
            check_store(plugin_id, args.store_url)
        check_github(plugin_id, repo)
    print(f"\nSaved responses to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
