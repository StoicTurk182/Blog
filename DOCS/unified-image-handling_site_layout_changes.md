# Unified Image Handling

How images are sized and centred across the site, why it was changed, and how to manage it: resizing everything at once, adding new layouts, handling odd images, and testing.

Also covers the matching fix for **links inside post text** (section 9), a map of **where every setting lives** (section 10), the **site background** framework, currently plain black (section 11), the **resume page frame** (section 12), and the **terminal-style prompt controls**: back button, Previous/Next, Send Message, Download Tool (section 13), plus the **sidebar widgets and category filter** (section 14) and **site fonts**: what loads, from where, and how to change them (section 15), the **project front-matter standard** (section 16), the **project layout migration** that makes project pages match posts (section 17), and the **font audit and body text alignment** across tool pages and the build post (section 18).

| | |
|---|---|
| Changed | 2026-11-25 |
| Problem | Featured images, project thumbnails and in-post images were all different sizes, and some were left-aligned |
| Root cause | No CSS for `.featured-image` on the main post layout; separate, conflicting rules copied into individual templates |
| Fix | One mobile-first rule set driven by CSS variables, at the end of `static/css/custom.css` |
| Status | Tested at 375px (phone emulation) and 1280px on posts, projects and the build page |

## Contents
---

1. What was wrong
2. What changed
3. How it works
4. Managing it: common tasks
5. Rules to follow
6. Testing a change
7. Rolling back
8. Reference: selectors and variables
9. In-content links
10. Where the controls are
11. Site background
12. Resume page frame
13. Prompt controls (buttons and navigation)
14. Sidebar widgets and category filter
15. Site fonts
16. Project front matter
17. Project layout migration (projects match posts)
18. Font audit and body text alignment

## 1. What Was Wrong
---

Images reached the page through several templates, each with its own idea of sizing:

| Where | Front matter | Before |
|---|---|---|
| Post pages (`layouts/_default/single.html`) | `featuredImage` | **No CSS at all.** Images showed at their real size, up to the column width. Small logos were tiny and big photos filled the page |
| Project pages (`layouts/projects/single.html`) | `thumbnail` | `max-width: 600px`, **left-aligned** |
| Professional layout (`layouts/_default/professional.html`) | `featuredImage` | Own `<style>` copy: 100% width, centred, 12px radius |
| Build page (`layouts/build.html`) | hard-coded | Own `<style>` copy: 100% width, centred |
| Images inside post text | markdown / `<img>` | Theme default only (`max-width: 100%`) |

The template `<style>` blocks sit inside `<body>`, so they load **after** `custom.css` and win any tie. Rules added to `custom.css` alone would have been silently overridden on those pages.

## 2. What Changed
---

| File | Change |
|---|---|
| `static/css/custom.css` | Added the **UNIFIED IMAGE HANDLING** section at the end of the file. Removed the old left-aligned `.post__thumbnail` rule (a comment now points to the new section) |
| `layouts/_default/professional.html` | Removed `.featured-image`, `.featured-image img` and `.post-content img` rules from the `<style>` block |
| `layouts/build.html` | Removed `.build-image` and `.build-image img` rules. Kept `.build-image figcaption` (caption styling, not sizing) |

No content files or front matter were changed.

## 3. How It Works
---

There are two kinds of image, each with its own rule.

### Main images (hero)
---

`featuredImage` on posts, `thumbnail` on projects, and the build page photo.

- Every main image is drawn in the **same 16:9 box**, so a logo, a wide banner and an upright photo take up the same space on the page.
- `object-fit: scale-down` fits the whole image inside the box **without cropping**, and **never enlarges** an image past its real size, so small logos stay sharp.
- The box is centred. Empty space around an image that isn't 16:9 is transparent, so it blends into the page background.

### Images inside post text (body)
---

Anything written in the markdown of a post, project or tool page.

- Keeps its own shape (no forced box), so screenshots stay readable.
- Capped in width and height, centred, with rounded corners.
- `width: auto` overrides `width="600"`-style attributes written into raw `<img>` tags.

### Mobile first
---

The base values are for phones. One media query raises the limits for tablet and desktop:

| | Phone (< 768px) | Tablet/desktop (≥ 768px) |
|---|---|---|
| Main image width | full column | max **560px** |
| Body image width | full column | max **680px** |
| Body image height | max **60%** of screen height | max **520px** |

### What it does not touch
---

These are fixed-size card layouts and are styled where they are defined:

| Element | Defined in |
|---|---|
| Home page thumbnails `.post-thumb` | `layouts/index.html` |
| Tool cards `.card-thumb` | `layouts/_default/tools.html` |
| Tool logo `.tool-image` (250px high) | `layouts/_default/tools-single.html` |
| Projects grid tiles `.project-wrap img` | `static/css/custom.css` |
| Author avatar `.avatar` | theme |

## 4. Managing It: Common Tasks
---

All sizing lives in the variables at the top of the UNIFIED IMAGE HANDLING section in `static/css/custom.css`.

### Make all images smaller or larger
---

Change the desktop values inside the media query:

```css
@media (min-width: 48em) {
    :root {
        --img-hero-max: 560px;    /* main images */
        --img-body-max: 680px;    /* images in post text */
        --img-body-max-h: 520px;  /* tallest an in-text image can be */
    }
}
```

Leave the phone values (the first `:root` block) at `100%` unless you want images narrower than the column on phones.

### Change the main image shape
---

Change `aspect-ratio: 16 / 9;` in the `.featured-image img, ...` rule. For example `4 / 3` gives a taller box, `21 / 9` a shorter, wider one.

### Fill the box instead of fitting inside it
---

In the same rule, change `object-fit: scale-down;` to `object-fit: cover;`.

- **Upside:** no empty bands; photos fill the box edge to edge.
- **Downside:** edges are cropped. Logos (Caddy, RClone, QT) will lose parts of their text. Check them before keeping this.

### Change corner rounding or spacing
---

| Variable | Controls | Default |
|---|---|---|
| `--img-radius` | Corner rounding on in-text images | `8px` |
| `--img-gap` | Space above and below images | `1.5rem` |

### Add a new layout that shows a featured image
---

Wrap the image in a `featured-image` div. It picks up the unified rules automatically:

```html
{{ with .Params.featuredImage }}
<div class="featured-image">
    <img src="{{ . }}" alt="{{ $.Title }}">
</div>
{{ end }}
```

For in-text images, wrap `{{ .Content }}` in an element with class `post-content` (or `post__content`).

### Add a new wrapper class to the unified rules
---

If a new template must use its own class name, add it to the matching selector list in `custom.css` instead of writing new sizing rules:

```css
.featured-image img,
.post__thumbnail img,
.build-image img,
.my-new-hero img {      /* added */
    ...
}
```

Remember to add it to the wrapper list (`.featured-image, .post__thumbnail, .build-image`) as well.

### One image needs to be an exception
---

There is no exception class yet. If one is needed, add a rule **after** the unified section in `custom.css`, for example:

```css
/* Full-width diagrams: no size cap */
.post-content img.img-wide {
    max-width: 100%;
    max-height: none;
}
```

Then use a raw `<img>` tag in the markdown so the class can be set:

```html
<img src="/images/posts/diagram.png" alt="Network diagram" class="img-wide">
```

### Best image sizes to upload
---

The CSS makes any image fit, but files load faster and look better when they are close to the size shown:

| Use | Suggested size |
|---|---|
| `featuredImage` / `thumbnail` | 1120×630 px (16:9, sharp on high-DPI screens at 560px) |
| In-text screenshots | Up to 1360px wide |
| Logos | Transparent PNG or SVG, any size up to 1120×630 |

## 5. Rules to Follow
---

1. **Don't add image sizing inside a template's `<style>` block.** Those load after `custom.css` and will override the unified rules on that page only, which is exactly what caused the original inconsistency. Put image rules in `custom.css`.
2. **Change sizes through the variables**, not by editing the selectors' properties.
3. **Keep base styles for phones** and put larger-screen values inside the `@media (min-width: 48em)` block.
4. **Leave card thumbnails alone.** The home page, tools and projects grid images are meant to be fixed-size cards, not unified hero images.

## 6. Testing a Change
---

1. Start the dev server from the Blog folder:

   ```powershell
   hugo server
   ```

2. Open these pages. Between them they cover every image type:

   | Page | Checks |
   |---|---|
   | http://localhost:1313/posts/secure-hardware-telemetry-with-caddy-reverse-proxy/ | Small logo as a main image |
   | http://localhost:1313/posts/veeam/ | Wide banner as a main image |
   | http://localhost:1313/projects/graylog/ | Project thumbnail, centred |
   | http://localhost:1313/posts/current-workstation-custom-built/ | Upright photo on the build layout |
   | http://localhost:1313/posts/my-professional-journey/ | Images inside the post text |

3. Check the phone layout: press `F12`, then `Ctrl+Shift+M`, and pick a phone (e.g. iPhone 12). Images should be full column width with no sideways scrolling.

4. Run a full build to catch template errors before committing:

   ```powershell
   hugo --gc --minify
   ```

**Note:** a normal browser window can't be made narrower than about 500px, so resizing the window is not a reliable phone test. Use device mode (step 3).

## 7. Rolling Back
---

Changes to images, links, background and the resume frame are in the four files below (for the prompt controls, see section 13). To undo them before committing:

```powershell
git checkout -- static/css/custom.css layouts/_default/professional.html layouts/build.html layouts/_default/resume.html
```

After committing, revert the commit:

```powershell
git log --oneline -- static/css/custom.css   # find the commit
git revert <commit-hash>
```

To switch the unified rules off without losing them, comment out the UNIFIED IMAGE HANDLING section in `custom.css`. Note that post featured images will then go back to having no styling at all.

## 8. Reference: Selectors and Variables
---

### Selectors
---

| Rule | Selectors | Applies to |
|---|---|---|
| Hero wrapper | `.featured-image`, `.post__thumbnail`, `.build-image` | Centring and spacing |
| Hero image | `.featured-image img`, `.post__thumbnail img`, `.build-image img` | 16:9 box, `scale-down`, max width |
| Body image | `.post-content img`, `.post__content img`, `.tool-article img` | Width/height caps, centring, radius |

### Variables
---

| Variable | Phone | ≥ 768px | Used by |
|---|---|---|---|
| `--img-hero-max` | `100%` | `560px` | Main images |
| `--img-body-max` | `100%` | `680px` | In-text images |
| `--img-body-max-h` | `60vh` | `520px` | In-text images |
| `--img-radius` | `8px` | `8px` | In-text images |
| `--img-gap` | `1.5rem` | `1.5rem` | Both |

## 9. In-Content Links
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Problem | Links written inside post text (markdown links, bare URLs, raw `<a href>`) looked exactly like normal text: black, no underline |
| Root cause | Mainroad resets every link to `a { color:#000; text-decoration:none }` and only restores a highlight under `.content a`. The custom post layouts wrap the body in `.post-content`, not `.content`, so post links never got it |
| Fix | **IN-CONTENT LINKS** section at the end of `static/css/custom.css`, built on the site's existing **TEXT LINKS - shared standard** |
| Status | Checked on all 53 pages: 426 of 428 plain links styled. The other 2 are on the Contact page, which keeps its own red on purpose |

### What it looks like
---

The style deliberately matches the existing post-list and search-result title links, but understated:

| State | Post-list titles (shared standard) | In-content links |
|---|---|---|
| Rest | black, dotted underline **hidden** | black, dotted underline **faintly visible** (red at 45% opacity) |
| Hover / keyboard focus | red `#ff0000` + red dotted underline | same |
| Pressed | `#b91c1c` | same |
| Weight | bold (because titles are bold) | normal, same as surrounding text |

The faint underline at rest is the **only** intended difference. A title is obviously clickable from where it sits; a link inside a sentence has nothing else to show it is a link.

Long bare URLs also get `overflow-wrap: anywhere`, so they wrap instead of running off the screen on phones.

### What it applies to
---

A link is styled when **all** of these are true:

1. It sits inside one of: `.post-content` (posts), `.post__content` (projects, theme pages), `.tool-article` (tool pages), `.project-links` (the **Links** list built from a project's `links:` front matter).
2. It has **no `class` attribute**. Buttons and cards always have a class, so they keep their own styling.
3. It does **not** wrap an image.

Not affected: nav menu, table of contents, sidebar widgets, footer, CVE banner, author box, home page cards, and the Contact page (styled in `layouts/_default/contact.html`).

### Common tasks
---

**Make the resting underline subtler or stronger:** change the last number (opacity) of `--content-link-rest-underline`. Below about `0.3` the dots get hard to see on white.

```css
--content-link-rest-underline: rgba(255, 0, 0, 0.45);
```

**Change link colours site-wide (titles and in-content links together):** edit `--link-color`, `--link-hover` and `--link-active` in the **TEXT LINKS - shared standard** block. Both styles read from them.

**Hide the underline at rest (exactly like titles):** set `--content-link-rest-underline: transparent;`. Not recommended: in-text links then look like plain text again until hovered.

**Cover a new wrapper area** (e.g. a new layout wraps `{{ .Content }}` in `.my-article`): add `.my-article a:not([class]):not(:has(img))` to **all three** selector lists in the IN-CONTENT LINKS section (rest, hover/focus, active). Missing it from one list causes odd states, e.g. a link stuck in the hover colour.

**Exclude a specific link:** give it any class, e.g. `<a href="..." class="plain">`. It will then skip these rules.

### Rules to follow
---

1. **Never redefine `--link-color`, `--link-hover` or `--link-active` in a later `:root` block.** Variables are global: a later definition silently changes every link that uses them, including post-list titles. This happened once during this change and turned all list titles red.
2. New link variables get their own name (e.g. `--content-link-...`), never reuse a `--link-*` name.
3. Keep the three selector lists in step: same wrappers in rest, hover/focus and active.

### Testing
---

With `hugo server` running:

| Page | Check |
|---|---|
| http://localhost:1313/posts/auto-lab/ | AutomatedLab link: black + faint dotted underline; red on hover |
| http://localhost:1313/posts/ | Post titles still **black**, red only on hover (confirms the shared variables were not overridden) |
| http://localhost:1313/projects/nfty/ | **Links** list at the bottom is styled |
| http://localhost:1313/tools/everytihng/ | Tool page links styled, not stuck red |

## 10. Where the Controls Are
---

Everything is in **`static/css/custom.css`**. Line numbers drift as the file changes, so search for the section heading (`Ctrl+F` in VS Code).

| To change | Search for | Setting | Current value | Approx. line |
|---|---|---|---|---|
| Link colour at rest (all text links) | `TEXT LINKS - shared standard` | `--link-color` | `#000000` | 155 |
| Link hover colour (all text links) | `TEXT LINKS - shared standard` | `--link-hover` | `#ff0000` | 156 |
| Link pressed colour (all text links) | `TEXT LINKS - shared standard` | `--link-active` | `#b91c1c` | 157 |
| In-content resting underline | `IN-CONTENT LINKS` | `--content-link-rest-underline` | `rgba(255, 0, 0, 0.45)` | 1205 |
| Which areas get in-content link styling | `IN-CONTENT LINKS` | the three selector lists | posts, projects, tools, project Links | 1208+ |
| Main image width, phone | `UNIFIED IMAGE HANDLING` | `--img-hero-max` (first `:root`) | `100%` | 1136 |
| Main image width, tablet/desktop | `UNIFIED IMAGE HANDLING` | `--img-hero-max` (inside `@media`) | `560px` | 1145 |
| In-text image width, tablet/desktop | `UNIFIED IMAGE HANDLING` | `--img-body-max` | `680px` | 1146 |
| In-text image max height | `UNIFIED IMAGE HANDLING` | `--img-body-max-h` | `60vh` phone / `520px` desktop | 1138 / 1147 |
| Image corner rounding | `UNIFIED IMAGE HANDLING` | `--img-radius` | `8px` | 1139 |
| Space above/below images | `UNIFIED IMAGE HANDLING` | `--img-gap` | `1.5rem` | 1140 |
| Main image box shape | `UNIFIED IMAGE HANDLING` | `aspect-ratio` in the hero `img` rule | `16 / 9` | — |
| Fit vs. fill main images | `UNIFIED IMAGE HANDLING` | `object-fit` in the hero `img` rule | `scale-down` | — |
| Phone/desktop breakpoint | `UNIFIED IMAGE HANDLING` | `@media (min-width: 48em)` | `768px` | 1143 |

Styled elsewhere, **not** controlled from these sections:

| Element | File |
|---|---|
| Contact page links (`#ff0000`) | `layouts/_default/contact.html` |
| Table of contents links | `layouts/_default/single.html`, `layouts/_default/professional.html` (`.toc a`) |
| Home page post titles and thumbnails | `layouts/index.html` |
| Tool cards and tool logo | `layouts/_default/tools.html`, `layouts/_default/tools-single.html` |
| Projects grid tiles | `static/css/custom.css` (`.project-wrap`) |
| Resume page frame (`--cv-frame`) | `layouts/_default/resume.html`, see section 12 |

## 11. Site Background
---

| | |
|---|---|
| Changed | 2026-11-25 |
| **Current setting** | **Plain jet black (`#000000`)**: dots, grain, vignette and drift all switched off |
| Before this change | Flat black with a slowly drifting `#2b2b2b` dot grid |
| Framework | A textured backdrop (film grain + vignette + dot grid) is built in and controlled by `--bg-*` variables. It's switched off, not deleted, so it can be turned back on by changing values only |
| Chosen from | 4 textures were rendered on the live site: dots with depth, blueprint grid, grain + dots, CRT scanlines. Grain + dots was built in; red dots were also tested and rejected (they dilute the red accents) |
| Where | **SITE BACKDROP** section in `static/css/custom.css` (around line 193) |
| Status | Verified jet black on the home page at 1600px; drift paused, grain opacity 0 |

### How it works
---

The backdrop is drawn on two layers pinned to the screen, behind everything else (`z-index: -1`). They don't scroll with the page, and they only show in the margins beside the content container. On phones the content fills the screen, so the backdrop is mostly hidden there.

| Layer | Contains | Moves? |
|---|---|---|
| `html::before` | base colour, vignette, dot grid | Drifts one dot spacing every 60s when `--bg-drift: running`; currently `paused` |
| `html::after` | film grain | Never. Drifting grain looks like TV static |

- **No image files.** The grain is an SVG noise filter (`feTurbulence`) written into the CSS as a data URL, about 400 bytes, so there's nothing extra to download.
- **Drift is paused while off,** so the browser isn't animating an invisible layer.
- **Reduced motion:** visitors with *reduce motion* turned on in their OS never get drift (existing `prefers-reduced-motion` rule).
- `body.body` has a transparent background so the layers show through. Don't give the body a background colour or the backdrop disappears.

### Presets
---

Change only these variables at the top of the SITE BACKDROP section. Each line in the CSS also has its *textured* value in a comment.

| Variable | **Jet black (current)** | Textured (grain + dots) | Old look (drifting grey dots) |
|---|---|---|---|
| `--bg-base` | `#000000` | `#070707` | `#000000` |
| `--bg-dot` | `transparent` | `#2b2b2b` | `#2b2b2b` |
| `--bg-vignette` | `transparent` | `rgba(0, 0, 0, 0.85)` | `transparent` |
| `--bg-grain-opacity` | `0` | `1` | `0` |
| `--bg-drift` | `paused` | `running` | `running` |

The layers can be mixed freely, e.g. grain only (`--bg-grain-opacity: 1`, everything else as jet black) for a subtle textured black with no pattern.

### Fine-tuning (once texture is on)
---

| To | Change | Notes |
|---|---|---|
| Make the grain subtler / stronger | `--bg-grain-opacity` (line 210) | `0.5` = half strength. Above `1` has no effect; for stronger grain raise the `0.09` alpha inside `--bg-grain` (line 213), e.g. `0.14` |
| Make the grain finer / coarser | `baseFrequency='0.85'` inside `--bg-grain` | Higher = finer, lower = blotchier. Keep between `0.6` and `1.2` |
| Lighten or darken the backdrop | `--bg-base` (line 206) | Keep it darker than the `#181a1b` panels or the content stops standing out |
| Make the dots more / less visible | `--bg-dot` (line 207) | `#1f1f1f` subtler, `#3a3a3a` stronger. Red needs about `#7a1a1c` to be noticeable; dimmer reds look grey |
| Add a hint of red without red dots | `--bg-vignette` (line 209) | e.g. `rgba(40, 0, 0, 0.85)` tints the far edges |
| Change dot spacing | `--bg-dot-gap` (line 208) **and** the `translate` distance in `@keyframes backdrop-drift` (line 245) | **Both must match**, or the drift jumps visibly at the end of each 60s loop |
| Change drift speed | `60s` in `animation: backdrop-drift` (line 225) | Higher = slower |

### Rules to follow
---

1. **Turn things off with the variables, don't delete the rules.** That keeps the framework intact for later.
2. **Keep `--bg-dot-gap` and the keyframe distance equal.** The drift only loops seamlessly if it moves exactly one pattern repeat.
3. **Never animate the grain layer.** Moving noise flickers.
4. **Set `--bg-drift: paused` whenever dots are off** so nothing animates invisibly.
5. **Don't add backgrounds to `html` or `body`** in templates or other CSS. They would cover both layers.
6. **Test on a wide screen.** At 1280px the margins are under 100px. Use 1600px or wider to judge a texture properly.

### Controls quick map
---

| To change | Variable | Current value | Approx. line |
|---|---|---|---|
| Backdrop colour | `--bg-base` | `#000000` | 208 |
| Dot colour | `--bg-dot` | `transparent` (off) | 209 |
| Dot spacing (keep in step with keyframes) | `--bg-dot-gap` | `22px` | 210 |
| Edge vignette | `--bg-vignette` | `transparent` (off) | 211 |
| Grain strength | `--bg-grain-opacity` | `0` (off) | 212 |
| Dot drift on/off | `--bg-drift` | `paused` | 213 |
| Grain texture (alpha `0.09`, frequency `0.85`) | `--bg-grain` | SVG data URL | 215 |
| Drift distance | `@keyframes backdrop-drift` | `22px` | 247 |
| Drift speed | `animation: backdrop-drift` | `60s` | 227 |

Search for `SITE BACKDROP` in `static/css/custom.css` if the line numbers have moved.

## 12. Resume Page Frame
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Problem | The black CV sat inside the theme's white `.wrapper`. The frame was uneven (about 57px on top vs 25px at the sides on desktop) and on phones the 20px sides plus the CV's own padding wasted width |
| Root cause | Two kinds of spacing added together: the wrapper's padding (all sides) plus the CV's `margin: 2rem auto` (top and bottom only) |
| Fix | CV margin removed; all spacing now comes from the wrapper's padding, set by one variable, `--cv-frame` |
| Where | `<style>` block at the top of `layouts/_default/resume.html`, comment **Page frame: thin, even white border** (around line 14) |
| Status | Measured in the browser: 12px on all sides at 1400px, 6px on all sides at 375px |

### How it works
---

- The white frame is the theme's own white `.wrapper` showing around the black `.cv`. Its thickness is just the wrapper's padding.
- `.wrapper:has(> .primary > .cv)` targets "the wrapper that contains the CV". The theme gives the wrapper no page-specific class, so this avoids editing the theme's base template.
- The rules live in the resume template's own `<style>` block, which only loads on the resume page. **No other page is affected.** This is the one deliberate exception to rule 1 in section 5: the image rule is about *shared* styling, while this is resume-only.
- Mobile first in reverse: the base value is for tablet/desktop and the `@media (max-width: 580px)` block makes it thinner on phones. 580px matches the CV's existing phone breakpoint.

### Controls
---

| To change | Setting | Current value | Approx. line |
|---|---|---|---|
| Frame thickness, tablet/desktop | `--cv-frame` (first rule) | `12px` | 23 |
| Frame thickness, phones | `--cv-frame` inside `@media (max-width: 580px)` | `6px` | 32 |

Reference values: `0` = no frame (CV edge to edge, black against the white page edge disappears), `4px` = hairline, `20px` / `25px` = the theme's original phone / desktop padding.

### Common tasks
---

| To | Do |
|---|---|
| Thicker or thinner frame | Change the `--cv-frame` values. One value sets all four sides, so the frame stays even |
| Black on black (no visible frame) | Add `background: #000000;` to the first `.wrapper:has(> .primary > .cv)` rule |
| Different frame colour | Add `background: <colour>;` to the same rule (e.g. the site's `#181a1b` panel grey) |
| Restore the theme's original look | Delete the whole **Page frame** block from the `<style>` section |

### Rules to follow
---

1. **Put spacing on the wrapper's padding only.** Don't add a margin back to `.cv`, or the top and bottom gaps will be thicker than the sides again.
2. **Keep the `.cv` margin rule scoped** as `.wrapper:has(...) .cv`. That makes it outrank the base `.cv { margin: 2rem auto }` rule wherever it sits in the file.
3. **Check both widths** after a change: open http://localhost:1313/resume/ normally, then in device mode (`F12`, then `Ctrl+Shift+M`).

## 13. Prompt Controls (Buttons and Navigation)
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Before | Each button had its own style in its own template: an outlined chevron square (back), grey outlined boxes (Send Message, Download Tool), plain text with triangle icons (Previous/Next) |
| After | One terminal-style look for all site controls, defined once in `custom.css` |
| Chosen from | 4 back-button options rendered on the live site: solid block, outline-to-fill, **terminal** (chosen), breadcrumb. The other controls were then adapted to match |
| Also fixed | Tap targets raised to 44px everywhere (back button was 28px); invalid `position: ;` in `.post-back-nav` replaced with `position: relative` |
| Where | **PROMPT CONTROLS** section in `static/css/custom.css` (around line 604) |
| Status | Checked on posts (both back buttons), projects, tools, contact and the post list, at 1280px and 375px; every control 44px tall |

### The two kinds of control
---

| Kind | Used for | Looks like | Hover / keyboard focus |
|---|---|---|---|
| **Prompt link** | Navigation | text only: red prompt + black lowercase label | dotted red underline + blinking red `_` |
| **Prompt button** | Actions (do something) | black box, white monospace text, red `$` | background lifts slightly (`#141414`) + blinking red `_`; **no red border**. Keyboard focus: thin white line inside the box |

### Where each control appears
---

| Control | Kind | Shows | Template (markup) |
|---|---|---|---|
| Back button `.project-back` | link | `$ cd ../posts` / `projects` / `tools` | `layouts/partials/post-navigation.html` (top **and** bottom of every post), `layouts/projects/single.html`, `layouts/_default/tools-single.html` |
| Previous / Next `.pagination-prev`, `.pagination-next` | link | `$ previous`, `$ next` | `layouts/_default/list.html` |
| Page counter `.pagination-info` | text | `// page 2 of 4` (grey, like a code comment) | `layouts/_default/list.html` |
| Send Message `.submit-btn` | button | `$ send message` | `layouts/_default/contact.html` |
| Download Tool `.tool-footer-actions .download-link` | button | `$ download tool` | `layouts/_default/tools-single.html` |

### How it works
---

- **Labels come from the templates** ("Send Message", "Next", "Posts") and CSS lowercases them. **Prompts and the cursor are added by CSS** (`::before` / `::after`), so screen readers still read the plain label, not "dollar send message".
- **Old icons stay in the markup but are hidden**: the chevron, the Previous/Next triangles and the Send Message paper plane. A future redesign needs CSS only.
- **The old rules were removed from the templates.** `contact.html`, `list.html` and `tools-single.html` now hold a comment pointing here instead. Their `<style>` blocks load after `custom.css`, so any rule left there would override the prompt style (Send Message also used `!important`).
- **Font:** JetBrains Mono, the same monospace font the site already uses for code blocks. It is loaded for every visitor by the `@import` on line 1 of `custom.css` (together with Inter for body text), so every visitor sees the same font. Consolas / Menlo are only fallbacks if Google Fonts can't be reached. See *Site fonts* below.
- **Accessibility:** 44px minimum tap height; a visible focus indicator when reached by keyboard (red outline on prompt links, thin white inner line on prompt buttons and the category filter); the cursor doesn't blink for visitors with *reduce motion* turned on.

### Controls
---

All in the `:root` block at the top of the PROMPT CONTROLS section.

| To change | Variable | Current value | Approx. line |
|---|---|---|---|
| Cursor character (all) | `--prompt-cursor` | `'_'` | 628 |
| Link label colour | `--prompt-text` | `#000000` | 629 |
| Prompt, cursor, underline, focus colour (all) | `--prompt-accent` | `#ff0000` | 630 |
| Font (all) | `--prompt-font` | JetBrains Mono, then system monospace | 631 |
| Text size (all) | `--prompt-size` | `14px` (was 13px) | 632 |
| Text weight (all) | `--prompt-weight` | `500` | 632 |
| Small mono text: counts, `// page 2 of 4`, `// 33 articles` | `--prompt-meta-size` | `13px` (was 12px) | 633 |
| Minimum tap height (all) | `--prompt-tap` | `44px` | 635 |
| Back button prompt | `--back-prompt` | `'$ cd ../'` | 638 |
| Previous/Next prompt | `--pager-prompt` | `'$ '` | 639 |
| Page counter prefix | `--pager-info-prefix` | `'// '` | 640 |
| Send Message / Download prompt | `--action-prompt` | `'$ '` | 641 |
| Button background | `--action-bg` | `#000000` | 644 |
| Button text | `--action-text` | `#ffffff` | 645 |
| Button background when pressed | `--action-bg-active` | `#1a1a1a` | 647 |
| Button / filter background on hover | `--action-bg-hover` | `#141414` | 646 |
| Button / filter keyboard-focus line | `--action-focus` | `rgba(255, 255, 255, 0.6)` | 648 |
| Cursor blink speed | `animation: prompt-cursor-blink 1s` | `1s` | 799 |
| Spacing around the back button (posts) | `.post-back-nav` margin/padding | `0 0 1.5rem` / `0 1rem` | 1081 |

Search for `PROMPT CONTROLS` in `static/css/custom.css` if the line numbers have moved.

### Common tasks
---

| To | Do |
|---|---|
| PowerShell-style prompts | `--back-prompt: 'PS> cd ..\\';` and `--action-prompt: 'PS> ';` (a backslash must be doubled inside CSS strings) |
| No cursor | `--prompt-cursor: '';` |
| Keep the labels' original capitals | Remove `text-transform: lowercase;` from the shared base rule |
| Light buttons instead of black | `--action-bg: #ffffff; --action-text: #000000; --action-bg-hover: #f2f2f2; --action-focus: rgba(0, 0, 0, 0.5);` |
| Use a prompt link on a dark background | Set `--prompt-text: #ffffff;` on that area's wrapper, e.g. `.my-dark-area { --prompt-text: #fff; }` |
| **Add another button or link to the style** | Add its selector to the matching lists in the PROMPT CONTROLS section: the shared base, `::before` (with its prompt), `::after`, hover/focus cursor, focus outline, reduced-motion, and then either the PROMPT LINKS or PROMPT BUTTONS group. Then delete any old rules for it in its template |
| Add a new back button to a page type | Copy the `<a class="project-back">...</a>` markup from `layouts/projects/single.html`, change `href` and the label |

### Not yet converted
---

These buttons still use their own styles and could be added the same way:

| Button | Template |
|---|---|
| CV download buttons (`.download-btn`: PDF, DOCX, TXT) | `layouts/shortcodes/cv-downloads.html` |
| "View Project" on project tiles (`.project-btn`) | `layouts/projects/list.html` |
| "Browse All Articles" (`.btn-primary`) | `layouts/_default/list.html` |
| Tool page top actions (`.btn-primary`, `.btn-secondary`) | `layouts/_default/tools-single.html` |
| Mobile menu button (`.menu__btn`) | `layouts/partials/menu.html` (theme); probably best left as is |

### Rules to follow
---

1. **Style controls in `custom.css`, never in a template's `<style>` block.** Template rules load later and win, which is why the old styles had to be removed.
2. **Keep every selector list in step.** A control missing from one list (e.g. the hover-cursor list) gets odd states. This caught a bug once already in the links work (section 9).
3. **Keep `--prompt-tap` at 44px or more.**
4. **Don't remove the `:focus-visible` outline.** It's how keyboard users see where they are.

### Testing
---

| Page | Check |
|---|---|
| http://localhost:1313/posts/veeam/ | `$ cd ../posts` at the top **and** bottom |
| http://localhost:1313/posts/page/2/ | `$ previous` · `// page 2 of 4` · `$ next`; stacks vertically on phones |
| http://localhost:1313/contact/ | Black `$ send message` button; on hover a slight lift + cursor, **no red border** |
| http://localhost:1313/tools/dark-reader/ | Black `$ download tool`, full width on phones; `$ cd ../tools` |
| http://localhost:1313/projects/graylog/ | `$ cd ../projects` |
| Any page, pressing `Tab` | Focus indicator and cursor on each control: red outline on links, thin white inner line on buttons and the filter |

## 14. Sidebar Widgets and Category Filter
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Before | Theme widgets: rounded cards, bold uppercase titles, a sliding grey hover on items, counts in red brackets. Post-list filter: white box with a grey border, rounded on phones |
| After | Same terminal look as the prompt controls (section 13), using the same `--prompt-*` colours and font |
| Where | **PROMPT WIDGETS & FILTER** section in `static/css/custom.css` (around line 816), directly after PROMPT CONTROLS |
| Status | Checked on the home page and post list at 1280–1400px and 375px; filter 44px tall; no sideways scrolling |

### What changed
---

| Element | Where it appears | Now shows |
|---|---|---|
| Widget titles `.widget__title` | Home page sidebar: Recent Posts, Categories, **and Service Status** (shared class) | `$ recent posts`, `$ categories`, `$ service status` in monospace, red `$` |
| Widget links `.widget__link` | Recent Posts, Categories | red `›` marker; dotted red underline + blinking `_` on hover/focus. **Titles keep their capitals** (PowerShell, RClone) |
| Widget counts `.widget__counter--bubble` | Categories | grey monospace `[9]` instead of red `(9)` |
| Widget box `.widget` | All widgets | square corners, no shadow |
| Article count `.results-count` | Post list | `// 33 articles` (grey, like a code comment) |
| Category filter `.category-filter` | Post list and category pages | `$ cd [all categories ▾]`: black terminal box, red arrow, full width on phones |

The filter uses `cd` because choosing a category opens that category's page.

### How it works
---

- **Widgets:** the markup and base styles come from the Mainroad theme (`themes/mainroad`, a git submodule of your fork). **The theme was not edited.** Its stylesheet loads before `custom.css`, so the rules here win without `!important`.
- **Filter:** its old rules were **removed** from `layouts/_default/list.html` (a comment points here), because that template's `<style>` block loads after `custom.css` and would win.
- **Long titles:** the `›` marker hangs in a left gutter, so wrapped lines line up under the text and the cursor follows the last word.
- **Filter arrow:** drawn with two CSS gradients, so there's no image file. The opened list stays white with a red highlight for the selected item, because dropdown menus are drawn by the operating system and can't be fully styled.

### Controls
---

All in the `:root` block at the top of the PROMPT WIDGETS & FILTER section. Colours and font come from `--prompt-*` and `--action-*` in section 13.

| To change | Variable | Current value | Approx. line |
|---|---|---|---|
| Widget title prompt | `--widget-title-prompt` | `'$ '` | 839 |
| Widget title size | `--widget-title-size` | `15px` (was 14px) | 839 |
| Widget title weight | `--widget-title-weight` | `600` (was 500) | 840 |
| Item marker | `--widget-marker` | `'\203A'` (›); `''` = none | 842 |
| Count brackets | `--widget-count-open` / `--widget-count-close` | `'['` / `']'` | 843 / 844 |
| Line between items | `--widget-rule` | `#e5e5e5` | 845 |
| Filter prompt | `--filter-prompt` | `'$ cd '` | 846 |
| Article count prefix | `--filter-count-prefix` | `'// '` | 847 |
| Filter width (desktop) | `--filter-width` | `240px` | 848 |

Search for `PROMPT WIDGETS & FILTER` in `static/css/custom.css` if the line numbers have moved.

### Common tasks
---

| To | Do |
|---|---|
| Different marker, e.g. `>` or `-` | `--widget-marker: '>';` |
| Per-widget title commands, e.g. `$ ls -t posts` | Override per widget: `.widget-recent .widget__title::before { content: '$ ls -t '; }` (the label text still comes from the theme) |
| Light filter box instead of black | Change `--action-bg` / `--action-text` (also changes Send Message and Download Tool), or set them only on `.category-filter` |
| Restore round bubbles | Delete the `/* counts: [9] */` rules |
| Style a new sidebar widget | Use the theme's `widget`, `widget__title`, `widget__list`, `widget__item`, `widget__link` classes; it picks up this style automatically |

### Rules to follow
---

1. **Don't edit the theme** (`themes/mainroad`). Override it in `custom.css`, so the changes stay in this repo and survive theme updates.
2. **Don't add filter styles back into `list.html`.**
3. **Don't lowercase widget link text.** Post and category names contain product names whose capitals matter.

### Testing
---

| Page | Check |
|---|---|
| http://localhost:1313/ | `$ recent posts`, `$ categories`, `$ service status`; hover a long post title: cursor after the last word |
| http://localhost:1313/posts/ | `// 33 articles` and `$ cd [all categories ▾]`; choosing a category opens its page |
| http://localhost:1313/categories/security/ | Filter shows the current category |
| Device mode (`F12`, `Ctrl+Shift+M`) | Filter full width under the count; no sideways scrolling |

## 15. Site Fonts
---

The site uses one matched pair of fonts everywhere, so the prompt style blends in without extra setup:

| Font | Used for |
|---|---|
| **Inter** | Body text, headings, menu, post titles, widget links, CV text |
| **JetBrains Mono** | Code blocks, inline code, all prompt links/buttons, widget titles, filter, CV labels and tags |

**How they're loaded (changed 2026-11-25):** one `<link>` in the page `<head>`, written by `layouts/_default/baseof.html` from the `googleFontsLink` setting in `hugo.toml`:

```toml
[params]
  googleFontsLink = "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
```

| | Before | After |
|---|---|---|
| Fonts downloaded | Open Sans (unused) + Inter + JetBrains Mono | Inter + JetBrains Mono only |
| How | theme's default `<link>` for Open Sans, plus an `@import` at the top of `custom.css`, plus a second `@import` in `resume.html` | one `<link>` in `<head>` |
| Google Fonts stylesheet requests per page | 2 (3 on the resume) | 1 |

A `<link>` in the head starts downloading as soon as the page starts loading. An `@import` inside a stylesheet only starts once that stylesheet has downloaded, so text appeared later.

Rules near the top of `custom.css` apply them: `body, p, li, td, th, blockquote` use Inter, `code, pre, kbd, samp, .highlight` use JetBrains Mono. The prompt controls use JetBrains Mono through `--prompt-font`.

### Matching the two fonts (changed 2026-11-25)
---

Inter and JetBrains Mono are built to the same proportions (measured at 100px: x-height 55 for both, cap height 73 for both). JetBrains Mono letters are about 11% wider because every character is the same width. So when the prompt elements looked "different", the cause was how they were set, not the font: they were **smaller, lighter and lowercase** next to 14px bold uppercase Inter.

Four directions were previewed on the live site:

| Option | Idea | Result |
|---|---|---|
| A. Current | 13px mono, weight 400 | Too faint next to the header |
| **B. Tuned mono** (chosen) | Same fonts; mono raised to the size and weight of the Inter around it | Same terminal look, sits level with the text |
| C. Inter labels | Labels in Inter, only `$`, `›`, `//`, `[n]` in mono | Blends most, but loses the terminal character |
| D. Mono chrome | Menu, post meta line and TOC heading also in mono | Strongest identity, but changes the whole header |

What B changed (all are settings, so they can be tuned from one place):

| Element | Before | Now | Setting |
|---|---|---|---|
| Prompt links and buttons (back, previous/next, send, download, filter) | 13px, weight 400 | **14px, weight 500** | `--prompt-size`, `--prompt-weight` (section 13) |
| Widget titles (`$ recent posts`) | 14px, weight 500 | **15px, weight 600** | `--widget-title-size`, `--widget-title-weight` (section 14) |
| Counts `[9]`, `// page 2 of 4`, `// 33 articles` | 12px | **13px** | `--prompt-meta-size` (section 13) |

The size steps match the Inter text beside them: the 14px meta line and menu, the 14px widget links (title one step above, counts one step below).

**Rule:** when adding a new mono element next to Inter, use these settings rather than a fixed size, and keep mono at least weight 500 next to bold Inter.

### Managing fonts
---

| To | Do |
|---|---|
| Add a weight (e.g. JetBrains Mono 700) | Edit the URL in `googleFontsLink`: `JetBrains+Mono:wght@400;500;700` |
| Change the text font | Change `Inter` in `googleFontsLink` **and** in the `body, p, li, ...` rule in `custom.css` |
| Change the code / prompt font | Change `JetBrains+Mono` in `googleFontsLink` **and** the `code, pre, ...` rule **and** `--prompt-font` |
| Build a URL | Pick the fonts and weights at fonts.google.com; copy the `https://fonts.googleapis.com/css2?...` part |

**Rules:**
1. **Load fonts only through `googleFontsLink`.** Don't add `@import` of Google Fonts to `custom.css` or a template; it downloads the same file twice and slows the page.
2. **Keep the URL starting with `https://fonts.googleapis.com/`.** `baseof.html` only writes the link if it does.
3. **After changing fonts, check one page of each type** (home, post, resume, contact): in DevTools *Network*, filter by `fonts`; there should be one `css2?...` request.

## 16. Project Front Matter
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Problem | The 6 projects used three different front-matter patterns. Three had no `description` (empty search-engine description), Intune had no `weight` (sorted last), and two set `categories:`, which listed them on post category pages and in the home-page category counts |
| Fix | One standard for all projects, plus a Hugo archetype (`archetypes/projects.md`) so new projects start in that format |
| Status | Checked on localhost: order 10–60 on `/projects/`, every project page has a description, `/categories/tools/` lists posts only, and a fresh build's category counts dropped by one each (Tools, Infrastructure, Security 9 → 8; System Administration 7 → 6) |

### The standard
---

```yaml
---
title: "Graylog Log Management"
date: 2026-01-01
lastmod: 2026-05-05            # optional, when updated
draft: false
author: "Andrew Jones"
description: "One or two sentences: shown to search engines and in site search."
category: "SysOps"             # card label: SysOps / DevOps / Endpoint / Automation
status: "Active"               # Active / Paused / Archived
weight: 10                     # order on /projects/, lower = first
thumbnail: "/images/posts/Graylogs_Project.png"
tags: ["Graylog", "Elasticsearch", "MongoDB"]
toc: false                     # true = automatic table of contents (long projects)
warning: "..."                 # optional: red security-warning box
links:                         # optional: Links list at the bottom
  - label: "GitHub - IT-Scripts Repository"
    url: "https://github.com/StoicTurk182/IT-Scripts"
---
```

The first five fields match posts (`title`, `date`, `draft`, `author`, `description`); the rest are project-only.

### Field reference
---

| Field | Required | Used by | Notes |
|---|---|---|---|
| `title` | yes | page heading, card | |
| `date` | yes | page header ("January 2026") | No quotes |
| `lastmod` | optional | search engines | |
| `draft` | yes | Hugo | `true` hides the project from the built site |
| `author` | yes | consistency with posts | |
| `description` | **yes** | `<meta name="description">`, site search | Without it the search-engine description is empty |
| `category` | yes | card label and page header | One of: `SysOps`, `DevOps`, `Endpoint`, `Automation` |
| `status` | yes | page header ("Status: Active") | `Active`, `Paused` or `Archived` |
| `weight` | **yes** | order on `/projects/` | Lower first. Missing = sorted last |
| `thumbnail` | yes | project page image and card | Projects use `thumbnail`, **not** `featuredImage` |
| `tags` | optional | `/tags/` pages | Not shown on the project page |
| `toc` | optional | automatic **Table of Contents** box from the `##` headings | Use on long projects (ntfy, Backup, Intune have it). Works since the layout migration (section 17); never hand-write a TOC in the text |
| `warning` | optional | red warning box under the header | e.g. Webmin |
| `links` | optional | **Links** list at the bottom | |

**Never add to a project:**

| Field | Why |
|---|---|
| `categories` (plural) | It's a Hugo taxonomy: the project would appear on post category pages and be counted in the home-page Categories widget |
| `featuredImage`, `readingTime`, `socialShare`, `authorBio` | Post-only; the project layout doesn't use them |
| A `# Title` heading in the text | The page header already shows the title, so it would appear twice |

### Current projects
---

| Weight | Project | Category | Folder |
|---|---|---|---|
| 10 | Graylog Log Management | SysOps | `content/projects/graylog/` |
| 20 | Backup-UserData To External Drive | Automation | `content/projects/Power External Drive Backup Automation/` |
| 30 | Webmin - Server Dashboard MGMT | SysOps | `content/projects/webmin/` |
| 40 | ntfy - Server Alerts | SysOps | `content/projects/nfty/` |
| 50 | Vault Watch - Obsidian Database MGMT | DevOps | `content/projects/Vault Watch - Obsidian Database MGMT/` |
| 60 | Intune Win32 Bulk Packaging Tool | Endpoint | `content/projects/Intune Win32 Package Management/` |

**Known leftovers, not changed:**
- Graylog, Webmin and Vault Watch still have the placeholder date `2026-01-01`. Replace with the real start date when known.
- Folder names mix styles, and `nfty` is a typo for ntfy. Renaming changes the URL; if done, add the old path as an alias so existing links keep working, e.g. `aliases: ["/projects/nfty/"]`.

### Adding a new project
---

```powershell
cd C:\Users\Administrator\Dev\Blog
hugo new content projects/my-project/index.md
```

This uses `archetypes/projects.md`: all fields are filled in with placeholders, `draft: true`, and a comment in the file lists the allowed values. Then:

1. Write the `description` and pick `category`, `status` and `weight`.
2. Put the image in `static/images/posts/` and set `thumbnail`.
3. Delete `links` if not needed; add `warning` if needed.
4. Set `draft: false` when ready.

Use lowercase-hyphen folder names (`my-project`), which become clean URLs.

### Testing
---

| Page | Check |
|---|---|
| http://localhost:1313/projects/ | Cards in weight order, labels from the fixed list |
| Each project page | Header shows category, status and date; view page source and check `<meta name="description">` is filled |
| http://localhost:1313/categories/tools/ | No projects listed |
| Home page Categories widget | Counts include posts only. **Restart `hugo server`** after front-matter changes: the running server can keep showing old counts |

## 17. Project Layout Migration (Projects Match Posts)
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Problem | Project pages looked different from posts even after the front-matter fix (section 16): 14px text instead of 17.6px, bold headings, a 1030px text column instead of 768px, no description or author, no table of contents, back button only at the bottom, and a plain unstyled **Links** list |
| Root cause | Hugo uses `layouts/projects/single.html` for anything under `content/projects/`. That template was built on the theme's plain classes (`.post`, `.post__content`), while all post styling lived in a `<style>` block **inside** `layouts/_default/single.html`, so it only ever loaded on posts |
| Fix | Moved the post styles into `custom.css` (shared), rebuilt the project template on the post structure, cleaned the project text, and fixed code blocks with no language |
| Status | Posts unchanged: **0 differences** in a before/after comparison of 14 snapshots (5 posts, home page, build page; desktop and phone). Projects now measure the same as posts (title 40px, body 17.6px, h2 28.8px, column 768px) |

### What changed
---

| File | Change |
|---|---|
| `layouts/_default/single.html` | The ~390-line `<style>` block was **removed**; a comment points to `custom.css` |
| `static/css/custom.css` | New section **ARTICLE LAYOUT - posts and projects** (around line 1240): the moved post styles. New section **PROJECT LINKS BOX** (around line 1647) |
| `layouts/projects/single.html` | Rebuilt on the post structure (see below) |
| `layouts/partials/post-navigation.html` | The back button now links to the page's own section: `$ cd ../posts` on posts, `$ cd ../projects` on projects |
| `content/projects/nfty/index.md` | Removed the duplicate `# ntfy - Server Alerts` heading and the 23-line hand-written table of contents |
| ntfy, Backup, Intune `index.md` | `toc: true` (automatic table of contents) |
| `archetypes/projects.md` | Allows `toc`; warns against a `# Title` heading in the text |

### How the shared styles are scoped
---

The moved rules use class names that other pages also use (`.post-title`, `.post-meta`, `.post-date`, `.post-category`, `.reading-time` on the home page cards and the build page), plus bare `article` / `article table` rules. To stop them leaking, every rule is limited to the article wrapper `.professional-post`, which both templates use:

| Original rule (in the template) | Now (in `custom.css`) |
|---|---|
| `.post-content h2` | `:where(.professional-post) .post-content h2` |
| `article table` | `article:where(.professional-post) table` |
| `.professional-post ...` | unchanged |

**`:where()` adds no specificity.** Each rule keeps exactly the weight it had in the template, and the section sits at the end of `custom.css`, which is where the template's `<style>` block used to apply. A first attempt with a plain `.professional-post` prefix made the rules stronger and changed code-block backgrounds and one paragraph's spacing on posts; `:where()` removed every difference.

### The project page now
---

Same structure and classes as a post, plus the project-only parts:

| Part | Post | Project |
|---|---|---|
| Wrapper | `<article class="professional-post">` | `<article class="professional-post project-post">` |
| Meta line | date · reading time · category | **month and year · status · category** |
| Title, description, "By …" | yes | yes (description from front matter) |
| Back button | top and bottom | top and bottom |
| Security warning box | – | from `warning:` |
| Image | `featuredImage` in `.featured-image` | `thumbnail` in `.featured-image` (same frame) |
| Table of contents | `toc: true` | `toc: true` |
| Body | `.post-content` | `.post-content` |
| Links box | – | from `links:`: `$ links` heading, `›` markers, in-content link style |
| Author box | yes | yes (same markup as posts) |

`.project-post` is there for project-only tweaks later; nothing uses it yet.

### Code blocks with no language
---

Found during the migration. The article styles give **every** `pre` and `code` a black background, but only syntax-highlighted blocks (` ```powershell `, ` ```bash `) get light text. A plain ` ``` ` fence produced black text on black, which looked like an empty box. Posts almost always set a language, so it only showed once projects used the same layout.

Fix (around line 1442): `:where(.professional-post) pre > code:not([class])` gets the same light text (`#f8f8f2`). Highlighted code always has a `language-*` class and inline code isn't inside `<pre>`, so neither is affected. Inline code stays red on black, as on posts.

Plain fences now display correctly, but naming a language is still better: it turns on syntax colouring. Use ` ```text ` for diagrams and output.

### Controls
---

| To change | Where |
|---|---|
| Post **and** project typography, TOC box, tables, code blocks | **ARTICLE LAYOUT** section in `custom.css` (around line 1240). One change applies to both |
| Links box | **PROJECT LINKS BOX** section (around line 1647); it reuses `--widget-title-prompt`, `--widget-marker` and `--widget-rule` from section 14 |
| Project-only styling | Add rules for `.project-post ...` after the ARTICLE LAYOUT section |
| Back button target/label | Comes from the page's section (`.Section`) in `layouts/partials/post-navigation.html` |

### Rules to follow
---

1. **Don't put styles back into `_default/single.html` or `projects/single.html`.** That's what split posts and projects apart in the first place.
2. **New article rules go in the ARTICLE LAYOUT section, scoped with `:where(.professional-post)`.** Without the scope they leak onto the home page and build page; without `:where()` they get stronger and can change posts.
3. **Keep both templates on the same classes** (`professional-post`, `professional-header`, `post-meta`, `post-title`, `post-description`, `featured-image`, `toc`, `post-content`).
4. **Don't hand-write a table of contents or a `# Title` in project text.** Use `toc: true`; the page header already shows the title.
5. **`layouts/_default/professional.html` still has its own copy of these styles** in a `<style>` block. It wasn't changed; if that layout is still used, migrate it the same way.

### Testing
---

| Page | Check |
|---|---|
| http://localhost:1313/posts/veeam/ | Looks as before: header, TOC, `$ cd ../posts` top and bottom |
| http://localhost:1313/projects/nfty/ | Same header style as a post, description, TOC box, `$ cd ../projects` top and bottom, `$ links` box, author box; architecture diagram shows light text on black |
| http://localhost:1313/projects/webmin/ | Security warning box under the back button |
| http://localhost:1313/ and the build page | Unchanged (they share some class names but aren't inside `.professional-post`) |
| Device mode (`F12`, `Ctrl+Shift+M`) | No sideways scrolling on a project page |

## 18. Font Audit and Body Text Alignment
---

| | |
|---|---|
| Changed | 2026-11-25 |
| Goal | Two rules: **post text in a readable font, never monospace**, and **two font families at most** (Inter + JetBrains Mono), with the same body text on every long-form page |
| Audit | Every page (55) measured in the browser: the font each piece of visible text actually renders in, and the paragraph size per page type |
| Result before | Rule 1 kept (0 monospace paragraphs). Four labels fell back to a **third**, system monospace font (Consolas / Cascadia / SF Mono). Tool pages (16px) and the build post (14px) had different body text from posts and projects (17.6px) |
| Result now | Only Inter and JetBrains Mono on all 55 pages. Posts, projects, tool pages and the build post all measure the same at 1280px and 375px |

### The font rules (keep to these)
---

1. **Inter** for everything read or navigated by: body text, headings, menu, titles, widget links, meta line.
2. **JetBrains Mono** for "machine" text: code, CVE IDs, version tags, prompts, counts, filter.
3. **Never monospace for paragraphs.** Equal-width letters are slower to read in long text.
4. **No third font family.** Always reference the site mono as `var(--prompt-font)` (or put `'JetBrains Mono'` first). Never write a generic `monospace` or `ui-monospace` first: the browser silently picks the system font, which differs per operating system.

### Third-font fallbacks fixed
---

| Element | Where it showed | Cause | Fix |
|---|---|---|---|
| CVE banner IDs (`CVE-2026-103406`) | Every page | `ui-monospace` first in the font list | `"JetBrains Mono"` first, in `assets/css/cve-banner.css` |
| Tool version tags (`v4.9.113`) | Tools list, 7 tool pages | `font-family: monospace` | `var(--prompt-font)` in `layouts/_default/tools.html` and `tools-single.html` |
| Warning box "!" icon | Webmin project | `font-family: monospace` | `var(--prompt-font)` in `custom.css` (`.project-warning__icon`) |
| Code editor (CodeMirror) | Caddy post | Editor sets no font, so the browser default was used | `.cm-editor .cm-scroller` added to the site's code-font rule in `custom.css` (around line 134) |

### Body text aligned
---

| Page type | Before | Now |
|---|---|---|
| Posts, projects | 17.6px, line height 1.7 | unchanged (the reference) |
| Tool pages | 16px (15.2px on phones), h2 28px, 800px column | 17.6px, h2 28.8px, h3 22.4px, 768px column |
| Build post | 14px, h2 24px with a grey line | 17.6px, h2 28.8px, h3 22.4px |

**How:**

- **Tool pages:** the article text rules were removed from `layouts/_default/tools-single.html` (a comment points here) and set in the **TOOL PAGE TEXT** section of `custom.css` (around line 1701), with the same values as the post body. The tool hero, badges and buttons keep their own design.
- **Build post:** its `<article>` in `layouts/build.html` now has the classes `post professional-post build-post`, so its body text uses the shared **ARTICLE LAYOUT** (section 17). Its centred header, spec cards and performance grid keep their own styles in the template, which load later and win.
- **Spec list:** the theme draws square/circle bullets on every `dt` / `dd`. They were already showing on the build post's label/value spec list and were removed in the **BUILD PAGE** section (around line 1746).

### Checks run
---

| Check | Result |
|---|---|
| Font audit, all 55 pages | Only Inter and JetBrains Mono (one hidden `<video>` fallback link excluded) |
| Body text: post, project, tool page, build post at 1280px and 375px | All 17.6px / 1.7, h2 28.8px, h3 22.4px |
| Comparison with the earlier baseline (posts, home page) | Only the expected changes: CVE IDs (new font) and the prompt sizing from section 15 |
| Sideways scrolling on phones | None |

### Testing after future changes
---

Run the font check in DevTools on any page (Console), which lists every font in use:

```js
[...new Set([...document.querySelectorAll('body *')]
  .filter(e => e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
  .map(e => getComputedStyle(e).fontFamily.split(',')[0].trim()))]
```

The result should only contain `Inter` and `"JetBrains Mono"`.
