"""Report theme validation.

Power BI rejects a theme file wholesale with a single unhelpful message:

    "The JSON syntax was invalid, missing required property 'name', used
     invalid colors, or provided invalid top-level properties."

It does not say which of those four it was. The first version of this theme
failed on the last one, because it carried `_comment_*` keys — JSON has no
comment syntax, and the `_comment` convention that most parsers tolerate is
rejected here. The rationale now lives in reports/theme/README.md instead.

These tests catch all four failure modes before Power BI does.
"""
import json
import re
from pathlib import Path

import pytest

THEME = Path(__file__).resolve().parents[1] / "reports" / "theme" / "urbanflow-theme.json"

# Documented top-level properties. Anything else fails the import.
ALLOWED_TOP_LEVEL = {
    "name", "dataColors", "good", "neutral", "bad", "maximum", "center",
    "minimum", "null", "background", "secondaryBackground", "foreground",
    "tableAccent", "textClasses", "visualStyles", "$schema",
    "firstLevelElements", "secondLevelElements", "thirdLevelElements",
    "fourthLevelElements", "hyperlink", "visitedHyperlink",
}

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

needs_theme = pytest.mark.skipif(not THEME.exists(), reason="theme file absent")


@pytest.fixture(scope="module")
def theme():
    return json.loads(THEME.read_text(encoding="utf-8"))


@needs_theme
def test_theme_is_valid_json():
    json.loads(THEME.read_text(encoding="utf-8"))


@needs_theme
def test_name_is_present(theme):
    """Power BI's only genuinely required property."""
    assert theme.get("name"), "a theme without a name is rejected"


@needs_theme
def test_no_unknown_top_level_properties(theme):
    """The failure mode that broke the first version.

    `_comment_*` keys are valid JSON and rejected by Power BI. Explanatory
    notes belong in reports/theme/README.md, not in the artefact.
    """
    unknown = set(theme) - ALLOWED_TOP_LEVEL
    assert not unknown, f"Power BI will reject these top-level keys: {sorted(unknown)}"


@needs_theme
def test_no_comment_keys_anywhere(theme):
    """Also checked inside visualStyles, where a `_comment` key would be read
    as a visual type name."""
    found = []

    def walk(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                if key.startswith("_"):
                    found.append(f"{path}/{key}")
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]")

    walk(theme)
    assert not found, f"comment-style keys present: {found}"


@needs_theme
def test_every_colour_is_a_six_digit_hex(theme):
    """Three-digit hex and named colours are both rejected."""
    bad = []

    def walk(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]")
        elif isinstance(node, str) and node.startswith("#"):
            if not HEX.match(node):
                bad.append(f"{path} = {node}")

    walk(theme)
    assert not bad, f"invalid colours: {bad}"


@needs_theme
def test_data_colours_are_distinct(theme):
    colours = theme["dataColors"]
    assert len(colours) == len(set(colours)), "duplicate colours in the palette"
    assert len(colours) >= 8, "fewer than 8 categorical colours"


@needs_theme
def test_sentiment_colours_are_distinguishable(theme):
    """good/bad must not be the same hue — colour is the only signal on a KPI
    indicator, and roughly 8% of men cannot separate red from green."""
    assert theme["good"] != theme["bad"]
    assert theme["good"] != theme["neutral"]


def relative_luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    channels = [(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
                for c in (r, g, b)]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float:
    a, b = relative_luminance(fg), relative_luminance(bg)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


@needs_theme
def test_text_meets_wcag_aa(theme):
    """4.5:1 for body text. The palette was chosen for this, not for looks."""
    background = theme["background"]
    for name, spec in theme["textClasses"].items():
        ratio = contrast_ratio(spec["color"], background)
        assert ratio >= 4.5, f"textClasses.{name} is {ratio:.1f}:1 on {background}"


@needs_theme
def test_first_data_colour_meets_wcag_aa(theme):
    """dataColors[0] carries every single-series chart, so it is the one that
    most often ends up behind a data label."""
    ratio = contrast_ratio(theme["dataColors"][0], theme["background"])
    assert ratio >= 4.5, f"dataColors[0] is {ratio:.1f}:1 — too light for labels"
