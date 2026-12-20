import pytest

from updater.versions import display_version, is_stable, parse_version


def v(text):
    """Parse a version that the test expects to be valid."""
    version = parse_version(text)
    assert version is not None, text
    return version


@pytest.mark.parametrize("text", ["1.6.2", "v1.6.2", "V1.6.2", "  1.6.2\n"])
def test_v_prefix_and_whitespace_are_ignored(text):
    """Tags with and without a v prefix parse the same, as real repos mix both"""
    assert v(text) == v("1.6.2")


@pytest.mark.parametrize(
    ("text", "major", "minor", "micro"),
    [
        ("v2026.5.3", 2026, 5, 3),
        ("0.8.05", 0, 8, 5),
        ("1.6", 1, 6, 0),
        ("1", 1, 0, 0),
        ("1.6.2.4", 1, 6, 2),
    ],
)
def test_major_minor_micro(text, major, minor, micro):
    """Major, minor and patch are numbers, with missing parts as zero, for classifying updates"""
    version = v(text)
    assert (version.major, version.minor, version.micro) == (major, minor, micro)


def test_short_and_long_forms_compare_equal():
    """1.6, 1.6.0 and 1.6.0.0 are the same release"""
    assert v("1.6") == v("1.6.0") == v("1.6.0.0")


def test_leading_zeros_compare_as_numbers():
    """HomeKitLink's 0.8.05 and 0.8.08 sort before 0.8.26, as their release order says"""
    tags = ["0.8.26", "0.8.08", "0.8.45", "0.8.05"]
    assert sorted(tags, key=v) == ["0.8.05", "0.8.08", "0.8.26", "0.8.45"]


def test_compares_numerically_not_as_text():
    """1.10.0 is newer than 1.9.0, which a string comparison gets wrong"""
    assert v("1.10.0") > v("1.9.0")
    assert v("2026.4.14") > v("v2026.4.9")


def test_four_part_version_is_newer_than_its_three_part_base():
    """1.6.2.1 is a release after 1.6.2"""
    assert v("1.6.2.1") > v("1.6.2")


@pytest.mark.parametrize(
    "text", ["1.7.0b1", "1.7.0-beta.1", "1.7.0rc1", "1.7.0a0", "1.7.0.dev3"]
)
def test_installed_prerelease_is_older_than_its_release(text):
    """An installed prerelease compares older than the stable release, so that release can be offered"""
    assert v(text) < v("1.7.0")
    assert v(text) > v("1.6.9")


@pytest.mark.parametrize(
    "text", ["1.6.2", "v2026.5.3", "0.8.05", "1.6.2.post1", "1.6.2-1"]
)
def test_stable_versions(text):
    """Plain releases and post-releases can be offered"""
    assert is_stable(v(text))


@pytest.mark.parametrize(
    "text",
    [
        "2026.1.0b2",
        "1.7.0-beta.1",
        "1.7.0rc1",
        "v1.7.0-alpha",
        "1.7.0.dev3",
        "1.7.0+build5",
    ],
)
def test_unstable_versions(text):
    """Prereleases, dev releases and local builds aren't offered by default"""
    assert not is_stable(v(text))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "v",
        "latest",
        "release-1.6.2",
        "Release 1.6.2",
        "1.",
        ".1",
        "1..2",
        "1.6.2.",
        "vv1.6.2",
        "1,6,2",
        "1 6 2",
        "١.٢.٣",
    ],
)
def test_malformed_versions_are_unparseable(text):
    """Tags that aren't versions give None instead of raising, so callers can skip them"""
    assert parse_version(text) is None


@pytest.mark.parametrize("value", [None, 1.6, 2, b"1.6.2", ["1", "6"]])
def test_non_strings_are_unparseable(value):
    """A missing or wrongly typed version, such as a <real> in Info.plist, gives None instead of raising"""
    assert parse_version(value) is None


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("v2026.5.3", "2026.5.3"),
        ("V1.0", "1.0"),
        ("1.6.2", "1.6.2"),
        (" v1.0 ", "1.0"),
        ("v", "v"),
        ("vNext", "vNext"),
    ],
)
def test_display_version(text, shown):
    """Versions are shown without a v prefix, so both sources' versions read the same"""
    assert display_version(text) == shown
