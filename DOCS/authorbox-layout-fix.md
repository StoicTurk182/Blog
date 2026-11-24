# Author Box Layout Fix

## Problem
---

- Below 620px the Mainroad theme centred the author box and stacked the avatar above the text.
- At all widths the bio text wrapped underneath the floated avatar.

## Cause
---

| Rule | Location |
|------|----------|
| `.authorbox { text-align: center }` and un-floated avatar below 620px | [themes/mainroad/assets/css/style.css:1397-1418](../themes/mainroad/assets/css/style.css#L1397-L1418) (submodule, not edited) |
| Content block flows around the float | Default block layout of `.authorbox__content` |

## Changes
---

All in [static/css/custom.css](../static/css/custom.css) (`AUTHOR BOX` section, end of file). It loads after the theme stylesheet, so it overrides it.

| Selector | Rule | Effect |
|----------|------|--------|
| `.authorbox__content` | `overflow: hidden` | Bio stays in a column beside the avatar (all widths) |
| `.authorbox__bio` | `text-align: justify; hyphens: auto` | Square text edges on the bio paragraph only (all widths) |
| `.authorbox` (≤620px) | `text-align: left` | Cancels theme centring |
| `.authorbox__avatar` (≤620px) | `float: left; display: block; margin: 0 15px 10px 0` | Avatar stays left on mobile |

## Scope
---

The author box markup is in [layouts/_default/single.html](../layouts/_default/single.html) (posts) and [layouts/index.html](../layouts/index.html) (homepage). It also appears in [layouts/_default/professional.html](../layouts/_default/professional.html), whose own `!important` rule still centres the avatar below 768px. Justify is scoped to `.authorbox__bio` only. Body text is unaffected.
