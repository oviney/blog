# Spec: Economist-Parity Listing & Chrome UI/UX Redesign

**Status**: Approved  
**Target Branch**: `redesign/economist-listing-ui`  
**Reference**: `https://www.economist.com/topics/artificial-intelligence`  
**Target Surfaces**: `/blog/`, `/security/`, `/software-engineering/`, `/test-automation/`, plus shared site chrome (`_layouts/default.html` header/nav/newsletter) and `_sass/economist-theme.scss`.

---

## 1. Problem Statement

A desktop (`1440×900`) and mobile (`390×844`) visual audit comparing `https://www.economist.com/topics/artificial-intelligence` against `https://www.viney.ca/blog/` surfaced both structural editorial-hierarchy gaps and eight concrete CSS/markup defects:

1. **Mobile masthead clipping**: At `<=768px`, the 2-line `"Ouray Viney\nblog"` red badge clips against the top edge of `.page-header`.
2. **Topic browse collision**: `.home-intro-links { margin: 0 }` overrides `.econ-topic-browse { margin: 0 0 2rem 0 }`, causing `"Browse by topic:"` links to sit flush (`0px`) against the first card thumbnail.
3. **Leaked red link underlines**: Global `a { border-bottom: 1px solid $economist-red }` bleeds onto `.topic-card-image`, `.econ-topic-browse a`, and pagination links.
4. **Inverted metadata separator**: `.topic-meta-item:not(:last-child)::before { content: '|' }` renders a leading pipe (`| December 26, 2026   9 min read`) instead of separating date and read time.
5. **Internal card vertical voids**: Tall 3-column vertical cards (`510px` height) combine flex `gap`, element bottom margins, and `margin-top: auto` on `.topic-card-author`, leaving ~70–90px blank voids inside every card and pushing row 2 below the fold.
6. **Missing editorial hairlines**: Story rows have no `1px` dividers separating items.
7. **Full-bleed newsletter stripe clash**: On `/blog/` and category pages, `.newsletter-signup` stretches full-bleed across the viewport while the listing grid above it is centered.
8. **Double ellipsis (`....`)**: `truncatewords: 20` appends `...` after sentences ending in `.`, producing four dots.

---

## 2. Approved Design Decisions

1. **Unified Single Editorial Axis (Economist Style)**: Align `.page-header`, `.site-nav`, and all primary grid wrappers (`.econ-topic-page`, `.topic-page`, `.home-2026`) on the same centered left/right container axis, replacing the Sept 2026 two-axis header contract (`responsive.spec.ts` Gap F updated accordingly).
2. **1200px Editorial Grid**: Widen `$grid-max-width` from `1040px` to `1200px` for airier Economist proportions (`~552px` horizontal cards in 2-column desktop layout; `responsive.spec.ts` Gap E updated accordingly).
3. **Scope**: All four listing pages (`/blog/`, `/security/`, `/software-engineering/`, `/test-automation/`) plus shared header/nav/newsletter chrome.

---

## 3. Design Specification

### 3.1 Color & Rule Tokens (`_sass/economist-theme.scss`)

All colours remain SCSS variables (WCAG AA ≥ 4.5:1 verified):

| Token | Value | Role | Contrast on `#FFFFFF` |
| :--- | :--- | :--- | :--- |
| `$economist-red` | `#E3120B` | Masthead badge, category kickers, active nav indicator | `4.82:1` (AA) |
| `$economist-red-dark` | `#B20E09` | Hover/accent on light-grey surfaces (`#F2F2F2`) | `6.19:1` on `#F2F2F2` (AA) |
| `$ink-primary` | `#0D0D0D` | Topic H1, card headlines, emphasized `1px` structural rules | `19.5:1` (AAA) |
| `$ink-secondary` | `#333333` | Card standfirsts/excerpts | `12.6:1` (AAA) |
| `$text-tertiary` | `#595959` | Bylines, dates, reading time | `7.0:1` (AAA) |
| `$border-hairline` | `#D9D9D9` | Card row dividers, subtle hairlines | — |
| `$border-strong` | `#0D0D0D` | Nav bottom rule and topic header bottom rule | — |
| `$surface-subtle` | `#F2F2F2` | Newsletter block, image placeholder fallback | — |

### 3.2 Typography (Existing Fonts Only: `Inter` + `Merriweather`)

- **Topic H1 (`.econ-topic-title`, `.topic-title`)**: `$font-sans` (`Inter`), `2.75rem` desktop (`2.125rem` mobile), `700`, `line-height: 1.12`, `letter-spacing: -0.025em`, `$ink-primary`.
- **Topic Standfirst (`.econ-topic-tagline`, `.topic-description`)**: `$font-serif` (`Merriweather`), `1.1875rem` desktop (`1.0625rem` mobile), `400`, *italic*, `line-height: 1.5`, `$ink-primary`, `max-width: 40rem`.
- **Card Kicker (`.topic-category`)**: `$font-sans`, `0.8125rem` (`13px`), `600`, title-case (not all-caps), `$economist-red`.
- **Card Headline (`.topic-card-title a`)**: `$font-serif`, `1.25rem` (`20px`), `700`, `line-height: 1.25`, `letter-spacing: -0.015em`, `$ink-primary`; underline (`text-decoration-thickness: 2px; text-underline-offset: 3px`) on hover/focus.
- **Card Excerpt (`.topic-card-excerpt`)**: `$font-serif`, `0.9375rem` (`15px`), `400`, `line-height: 1.5`, `$ink-secondary`.
- **Card Byline & Meta (`.topic-card-author-name`, `.topic-card-meta`)**: `$font-sans`, `0.8125rem` (`13px`), `$text-tertiary`, compact footer anchored immediately below the excerpt with a proper infix separator (`·`) between date and read time.

### 3.3 Layout & Breakpoints

- **Header & Navigation (`_layouts/default.html`, `_sass/economist-theme.scss`)**:
  - `.page-header-inner` and `.site-nav ul` share `max-width: $grid-max-width` (`1200px`), `margin: 0 auto`, and horizontal gutter `$spacing-lg` (`32px`) at `>= 768px`.
  - `.site-nav` carries a crisp `1px solid $border-strong` bottom border matching The Economist's masthead bar.
  - Mobile (`<= 768px`): `.page-header` uses comfortable vertical padding (`$spacing-xs $spacing-md`) with compact `.site-title a` (`font-size: 1.125rem; line-height: 1.15; padding: 6px 10px`) so neither line of `"Ouray Viney\nblog"` ever clips.
- **Topic Header**:
  - Desktop: Left-aligned, standfirst capped at `40rem`, separated from the feed by `border-bottom: 1px solid $border-strong`.
  - Mobile (`<= 768px`): Centered title and italic standfirst (matching Economist mobile), separated by `border-bottom: 1px solid $border-strong`.
  - `/blog/` topic-browse nav: Clean horizontal pill/link strip tucked cleanly inside or above the header rule with explicit bottom clearance (`>= 16px`), zero red link underlines colliding with cards.
- **Article Feed Grid (`.topic-grid` & `.topic-card`)**:
  - **Desktop (`>= 960px`)**: 2-column editorial grid (`grid-template-columns: repeat(2, minmax(0, 1fr))`, `column-gap: 2.5rem`, `row-gap: 0`). Each `.topic-card` uses a horizontal media-right grid (`grid-template-columns: minmax(0, 1fr) 44%`, `gap: 1.25rem`, `align-items: start`), `padding: 1.5rem 0`, and `border-bottom: 1px solid $border-hairline`.
  - **Tablet (`768px–959px`)**: 1-column horizontal media-right (`grid-template-columns: minmax(0, 1fr) 42%`), preserving generous text measure.
  - **Mobile (`<= 767px`)**: Single-column media-top stack (image ordered first at `16:9` full width, text column below), `padding: 1.5rem 0`, `border-bottom: 1px solid $border-hairline`.
- **Newsletter CTA**:
  - Constrained to `calc(#{$grid-max-width} - #{$spacing-lg} * 2)` on `.econ-topic-page` and `.topic-page` (matching `.home-2026`), aligned with the listing content box.

---

## 4. Acceptance Criteria

- [ ] `bundle exec jekyll build` passes cleanly with zero errors.
- [ ] Zero protected files modified; PR touches `<= 15` files (`bash scripts/check-pr-scope.sh` exits 0).
- [ ] On `/blog/` and all three category pages (`/security/`, `/software-engineering/`, `/test-automation/`):
  - Desktop (`>= 960px`) renders 2-column horizontal media-right cards separated by `1px solid #D9D9D9` hairlines with at least 2 rows visible above the fold at `1440×900`.
  - Mobile (`320px` / `390px`) renders single-column media-top cards with centered topic header, unclipped masthead badge, and zero horizontal overflow.
  - Category kicker is `#E3120B` Economist red; card thumbnails have zero leaked red bottom border.
  - Metadata renders with an infix separator between date and read time (no leading `|` before date).
  - Excerpts never render `....` (four consecutive dots).
  - Byline remains visible and matches `/^By\s+\S.+$/` (`byline-regression.spec.ts`).
  - Newsletter CTA aligns horizontally with the `1200px` content column.
- [ ] Unified single-axis alignment holds across `1024px`, `1440px`, and `1920px` (`responsive.spec.ts` Gap E & Gap F updated and green).
- [ ] All Playwright contract, responsive, navigation, overflow, byline, excerpt, WebP, and bottom-nav suites pass locally against `http://localhost:4000`.
- [ ] Visual snapshot CI baselines (`visual-snapshot.spec.ts`) noted for `test-quality.yml` `update_snapshots=true` re-seed on Linux CI before merge.
