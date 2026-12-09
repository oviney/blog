# Plan — Render the article kicker verbatim

Spec: [`SPEC.md`](../SPEC.md) · Todo: [`todo.md`](todo.md)

The code already exists (`ddc5255`, cherry-picked clean onto `origin/main` 01580a4). What is
left is to re-prove it on current `main` and ship it. One vertical slice; no new design.

## Dependency graph

```
T1 prove red/green on current main ─┐
                                    ├─> T3 review ─> T4 push + PR ─> T5 CI green ─> T6 merge + verify live
T2 full suite + build + validators ─┘
```

## Tasks

### T1 — Contract spec red without the fix, green with it
- **Acceptance:** with `_layouts/post.html` reverted to `origin/main`, the rubric spec fails
  on exactly the known defects (the four-word kicker and the four-word title fallbacks);
  with the fix, it passes.
- **Verify:** `npx playwright test tests/playwright-agents/rubric-source-regression.spec.ts`
  against `jekyll serve`, both ways.

### T2 — No regressions
- **Acceptance:** `jekyll build` clean; full Playwright suite has no new failures against
  `main`'s baseline; `validate-posts.sh --all` passes.
- **Verify:** run each; record counts in `todo.md`.

### Checkpoint A — T1 and T2 evidence recorded before review.

### T3 — Review (`review` skill) on exactly the content to push
- **Acceptance:** no unresolved Critical/Important findings.

### T4 — Push and open PR
- **Acceptance:** pre-push lifecycle gate passes; PR describes change, evidence, risk.

### T5 — CI green
- **Acceptance:** all required checks pass; any failure diagnosed, not retried blindly.

### T6 — Merge and verify live
- **Acceptance:** after deploy, `/2026/…` pages for "What Code Coverage Misses" and
  "Platform engineering's adoption trap" show no ellipsis in the kicker, and
  `/review/green-build-safe-a00d2629/` shows "Trust in a signal".

## Risks

- The spec derives URLs from slugify rules; posts added since November could hit an edge
  case. T1 runs it on today's content, which covers that.
- Merging deploys to production. The change is a single layout conditional; revert is one
  commit.
