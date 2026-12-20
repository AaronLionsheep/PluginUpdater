"""A release offered by an update source, so releases from the Plugin Store and GitHub can be compared."""

from dataclasses import dataclass

from packaging.version import Version

PLUGIN_STORE = "Plugin Store"
GITHUB = "GitHub"


@dataclass(frozen=True)
class Release:
    # PLUGIN_STORE or GITHUB, shown to the user when the sources disagree
    source: str
    # The version as the source writes it, for display
    version_text: str
    version: Version
    download_url: str
    notes: str = ""
