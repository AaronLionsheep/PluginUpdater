"""Work out which updates to offer for a plugin, from its installed version and the releases both sources offer."""

from dataclasses import dataclass

from packaging.version import Version

from updater.releases import Release
from updater.versions import is_stable, parse_version

PATCH = "patch"
MINOR = "minor"
MAJOR = "major"


@dataclass(frozen=True)
class UpdateOptions:
    installed: Version
    # The newest release with the installed major and minor version
    patch: Release | None
    # The newest release with the installed major version
    minor: Release | None
    # The newest release
    major: Release | None
    # Each source's newest release, when it's newer than the installed one. They can differ, and the user picks.
    store_latest: Release | None
    github_latest: Release | None

    @property
    def has_updates(self) -> bool:
        return self.major is not None

    def targets(self) -> list[tuple[str, Release]]:
        """
        The distinct targets, smallest first, each labelled by how far it moves.

        When there's no newer minor or major version, the minor and major targets are the patch target; each
        release is listed once, under the smallest label that reaches it.
        """
        targets = []
        for label, release in (
            (PATCH, self.patch),
            (MINOR, self.minor),
            (MAJOR, self.major),
        ):
            if release is not None and all(release is not r for _, r in targets):
                targets.append((label, release))
        return targets

    @property
    def sources_differ(self) -> bool:
        """Whether the Plugin Store and GitHub offer different newest versions, so both should be shown."""
        if self.store_latest is None or self.github_latest is None:
            return False
        return self.store_latest.version != self.github_latest.version


def update_options(
    installed_text, store: Release | None, github: list[Release]
) -> UpdateOptions | None:
    """
    The updates to offer for a plugin.

    Only stable releases newer than the installed version are offered: the store can lag behind what's installed,
    as when MQTT Connector 2025.0.1 is installed and the store's latest is 2023.2.1. A plugin without a GitHub
    repository has only the store's latest release to offer, so all its targets are that release.

    :param installed_text: the installed version, as the plugin reports it
    :param store: the Plugin Store's latest release, if the plugin is in the store
    :param github: the plugin's stable GitHub releases, if it has a repository
    :return: the options, or None if the installed version can't be parsed and so can't be compared
    """
    installed = parse_version(installed_text)
    if installed is None:
        return None

    # GitHub's release wins when both sources have a version: it has the asset digest and the notes
    candidates: dict[Version, Release] = {}
    for release in [*github, *([store] if store else [])]:
        if is_stable(release.version) and release.version not in candidates:
            candidates[release.version] = release
    newer = [r for r in candidates.values() if r.version > installed]

    def newest(releases):
        return max(releases, key=lambda r: r.version, default=None)

    def same(release, *parts):
        return all(getattr(release.version, p) == getattr(installed, p) for p in parts)

    store_newer = (
        store is not None and store.version > installed and is_stable(store.version)
    )
    return UpdateOptions(
        installed=installed,
        patch=newest(r for r in newer if same(r, "major", "minor")),
        minor=newest(r for r in newer if same(r, "major")),
        major=newest(newer),
        store_latest=store if store_newer else None,
        github_latest=newest(r for r in newer if r in github),
    )
