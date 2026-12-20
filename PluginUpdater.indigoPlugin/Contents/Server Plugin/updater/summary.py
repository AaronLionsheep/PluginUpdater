"""The event log summary of a check."""

from updater.check import PluginCheck
from updater.releases import GITHUB, PLUGIN_STORE
from updater.versions import display_version


def plugin_line(result: PluginCheck) -> str:
    """
    One plugin's updates: its installed version, each target labelled by how far it moves, and both sources'
    latest versions when they disagree.
    """
    options = result.options
    targets = ", ".join(
        f"{display_version(release.version_text)} ({label})"
        for label, release in options.targets()
    )
    state = " (disabled)" if not result.enabled else ""
    line = f"  {result.name}{state} {display_version(result.installed)} → {targets}"
    if options.sources_differ:
        github = display_version(options.github_latest.version_text)
        store = display_version(options.store_latest.version_text)
        line += f"; {GITHUB} has {github}, the {PLUGIN_STORE} {store}"
    return line


def summary_lines(results: list[PluginCheck]) -> list[str]:
    """
    A check's summary for the event log: a count, then one line per plugin with updates.

    Plugins that couldn't be compared or reached are warned about when the check runs, so they aren't repeated.
    """
    pending = [r for r in results if r.has_updates]
    if not pending:
        return [f"No updates: all {len(results)} plugins are up to date"]
    return [f"Updates for {len(pending)} of {len(results)} plugins:"] + [
        plugin_line(r) for r in pending
    ]
