# SPEC — Render the article kicker (rubric) verbatim

**Cycle:** 2026-12-09 · **Branch:** `fix/rubric-kicker-truncation`
**Prior cycle:** [product boundary](tasks/archive/2026-08-29-product-boundary/SPEC.md) (shipped through #1314)
**Origin:** fix written and verified on 2026-11-12 as `ddc5255` on the unpushed branch
`fix/rubric-truncatewords-off-by-one` (worktree `~/code/blog-rubric`). It stalled because the
pre-push lifecycle gate only records `test`/`review` in sessions started in `~/code/blog`.
This cycle brings it onto current `main` and ships it.

## Objective

The kicker above a post title (`.article-rubric` in `_layouts/post.html`) must show what the
author wrote. Today it is piped through `truncatewords: 4`, and Liquid 4.0.4 appends `...`
when a string has **at least** N words, not more than N. So:

- an author rubric of four words ("Trust in a signal", the kicker of the pending post
  `green-build-safe`) renders as "Trust in a signal...";
- every post with no rubric and a four-word title shows a spurious ellipsis. Live today on
  "Platform engineering's adoption trap" and "What Code Coverage Misses".

Readers: anyone reading a viney.ca article. Owner: the editorial voice of the kicker.

## Acceptance criteria

1. A non-blank `rubric:` renders verbatim (stripped of surrounding whitespace), at any length.
2. With no rubric, a title of four words or fewer renders verbatim, with no ellipsis.
3. With no rubric, a title longer than four words is cut to four words plus `...` (unchanged).
4. A content spec checks every `_posts/` and `_review/` page's rendered kicker against its
   source front matter, and fails if any of the three branches above is not exercised.
   Posts dated in the future are skipped (Jekyll's default `future: false` does not build
   them, and posts have been merged a day ahead of their date). The "rubric branch exercised"
   guard is an intended tripwire: today only `green-build-safe` carries a `rubric:`, so
   dropping that kicker on publish turns CI red on purpose.
5. No other rendered output changes; no SCSS change.

## Commands

```bash
bundle exec jekyll build
bundle exec jekyll serve --config _config.yml,_config_dev.yml
npx playwright test tests/playwright-agents/rubric-source-regression.spec.ts
npx playwright test            # full suite, dev server running
```

## Project structure (files in scope)

| File | Change |
|---|---|
| `_layouts/post.html` | Rubric rendering branches (criteria 1-3) |
| `tests/playwright-agents/rubric-source-regression.spec.ts` | Source-vs-render contract spec (criterion 4) |
| `scripts/playwright-policy.cjs` | Registers the spec in the content-spec group |
| `SPEC.md`, `tasks/plan.md`, `tasks/todo.md` | This cycle's docs; prior cycle archived |

## Code style

Liquid in layouts follows the existing `{% assign %}` + inline `{% if %}` pattern with a
`{% comment %}` explaining the non-obvious Liquid behaviour. The spec mirrors
`excerpt-source-regression.spec.ts`: derive URLs from source, compare rendered text.

## Testing strategy

- Contract spec red on the unfixed layout (exactly the three known defects), green with the fix.
- Full Playwright suite, `jekyll build`, `validate-posts.sh --all` before push.
- CI's required checks on the PR.

## Boundaries

- **Always:** keep the title-fallback truncation for long titles; ship through a PR and CI.
- **Ask first:** changing `.article-rubric` styling, or the rubric of any post.
- **Never:** touch protected files (`_config.yml`, `Gemfile*`, `CODEOWNERS`,
  `copilot-instructions.md`); bypass the pre-push lifecycle gate.
