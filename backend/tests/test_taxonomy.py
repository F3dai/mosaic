import pytest

from mosaic.taxonomy import CATEGORIES, TAXONOMY_VERSION, categorize


@pytest.mark.parametrize(
    "app,title,expected",
    [
        ("Opera", "Claude", "AI"),
        ("Opera", "esbenkc/mosaic: Pull Request #1 - GitHub", "Coding"),
        ("Opera", "Google Meet - standup", "Comms"),
        ("Opera", "Some news site", "Browsing"),
        ("Opera GX", "", "Browsing"),
        ("Beeper", "Inbox", "Comms"),
        ("WhatsApp", "", "Comms"),
        ("Cursor", "main.py", "Coding"),
    ],
)
def test_common_macos_apps_are_categorized(app, title, expected):
    assert categorize(app, title) == expected


@pytest.mark.parametrize(
    "app,title,expected",
    [
        ("Google Chrome", "Claude", "AI"),
        ("Slack", "", "Comms"),
        ("Code", "x.py", "Coding"),
        ("Figma", "", "Design"),
        ("Finder", "", "Other"),
    ],
)
def test_existing_rules_unchanged(app, title, expected):
    assert categorize(app, title) == expected


def test_result_is_always_a_known_category():
    for app in ("Opera", "Beeper", "WhatsApp", "Cursor", "Unknown.app"):
        assert categorize(app, "anything") in CATEGORIES


def test_taxonomy_version_bumped_for_new_rules():
    # Finalized day summaries are only recomputed when the version changes.
    assert TAXONOMY_VERSION >= 4
