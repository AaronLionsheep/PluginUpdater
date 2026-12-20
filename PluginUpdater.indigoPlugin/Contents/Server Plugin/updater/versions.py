"""Parse plugin versions and release tags with packaging's PEP 440 rules."""

from packaging.version import InvalidVersion, Version


def parse_version(text) -> Version | None:
    """
    Parse a plugin version or release tag, or return None if it can't be parsed.

    A leading "v" and surrounding whitespace are ignored, so "1.6.2" and "v1.6.2" are equal. Parts compare as
    numbers ("0.8.05" is 0.8.5, older than 0.8.26), and missing parts count as zero ("1.6" equals "1.6.0").
    Prereleases parse too ("2026.1.0b2", "1.7.0-beta.1"), so an installed prerelease still compares with the
    stable release that follows it. Use is_stable() to decide what to offer.

    :param text: the version string; anything that isn't a str gives None
    :return: the parsed version, or None
    """
    if not isinstance(text, str):
        return None
    try:
        return Version(text)
    except InvalidVersion:
        return None


def display_version(text: str) -> str:
    """A version as written by its source, without a leading "v", so "v2026.5.3" and "2026.5.3" read the same."""
    text = text.strip()
    return text[1:] if text[:1] in ("v", "V") and text[1:2].isdigit() else text


def is_stable(version: Version) -> bool:
    """
    Whether a version can be offered as an update by default.

    Prereleases and dev releases aren't stable. Neither are local builds ("1.7.0+build5"), which aren't public
    releases. Post-releases ("1.6.2.post1") are stable fixes.
    """
    return not version.is_prerelease and version.local is None
