# Report theme

`urbanflow-theme.json` — applied in Power BI Desktop via
*View → Themes → Browse for themes*.

Validated by `tests/test_theme.py` before it reaches Power BI, because the
import either succeeds or fails with one message covering four different
causes and naming none of them:

> *"The JSON syntax was invalid, missing required property `name`, used invalid
> colors, or provided invalid top-level properties."*

The first version of this file failed on the last cause. It carried `_comment_*`
keys to explain the palette — valid JSON, tolerated by most parsers, and
rejected outright here. **JSON has no comment syntax; the rationale belongs in
this file instead.** That is why the theme is now plain and this README exists.

## Palette

Categorical colours are ordered by contrast against the page background rather
than by hue family. `dataColors[0]` carries every single-series chart, so it is
the one most often sitting behind a data label — `#1B5E8C` on `#FFFFFF` is
**6.1:1**, comfortably past the WCAG AA threshold of 4.5:1.

| Slot | Colour | Use |
|---|---|---|
| `dataColors[0..7]` | 8 hues | categorical series |
| `good` / `bad` | `#2E7D5B` / `#A32C4B` | only where a value has a genuine direction |
| `minimum` → `maximum` | `#D8E6EF` → `#0D3D5C` | sequential ramp, zone choropleth |
| `bad` → `center` → `good` | | diverging ramp, `Net Zone Flow` |

Two deliberate restrictions:

**Sentiment colour is not applied to volume.** Trip counts and revenue are not
red-or-green coded. More trips is not inherently good; it depends on capacity.
`good`/`bad` appear only on quality flags and, if the cost model is ever built,
on margin.

**Diverging, not sequential, for `Net Zone Flow`.** That measure has a
meaningful zero — a zone that neither gains nor loses vehicles — so the ramp has
to show direction from a midpoint. A sequential ramp on a signed measure hides
the sign.

## Accessibility

`tests/test_theme.py` computes WCAG relative luminance and asserts:

- every `textClasses` colour is ≥ 4.5:1 against the page background
- `dataColors[0]` is ≥ 4.5:1
- `good`, `bad` and `neutral` are mutually distinct

Colour is never the only signal. The diverging flow chart carries the sign in
the data label as well as the hue, because roughly 8% of men cannot separate red
from green.

## Chart defaults

Horizontal gridlines only, at `#EDEFF2`. Vertical gridlines on a categorical
axis imply an ordering that categories do not have — borough is not a sequence.

Drop shadows are off and borders are a single hairline. Chart chrome competes
with the data for attention and loses on every metric that matters.

## What is not set here

Single-select on a slicer is a per-visual property, not a theme property. The
`Metric` field parameter needs it — two measures on one axis makes a chart
unreadable — and `View By` does not.
