# CLAUDE.md — AI Agent Context for oviney/blog

This file provides context for AI agents (GitHub Copilot, Claude, etc.) invoked
directly in this repository. Read this first, then follow the references below.

> **MANDATORY for every Claude Code session — no exceptions for bug fixes,
> follow-ups, or "small" changes.**
>
> 1. Invoke the lifecycle skills in order: `spec` → `plan` → `build` → `test` → `review` → `ship`.
>    Invoke a phase's skill *before* doing that phase's work.
> 2. Do not push or open a PR until `test` and `review` have both run **on exactly the content
>    being pushed**. Any change after they run (by any tool, shell command, or subagent)
>    means running them again. The built-in `/code-review` does not substitute for the
>    repo's `review` skill.
>
> Rule 2 is enforced for Claude Code sessions (it does not affect pushes made outside them):
> `hooks/lifecycle-record.js` snapshots the working tree when `test` or `review` runs;
> git's pre-push hook (`hooks/lifecycle-prepush.js`, installed at session start) rejects any
> push whose refs do not all match both snapshots, listing the stale skills, refs and changed
> files; and `hooks/lifecycle-gate.js` applies the same check to writes that bypass git (GitHub
> MCP file tools, `gh api` content writes) and blocks attempts to skip the hook. Only the owner
> can bypass, by launching Claude Code with `BLOG_LIFECYCLE_GATE_BYPASS=1`. See #1340 and
> `specs/agent-skills-lifecycle-enforcement.md`.

---

## Lifecycle Backbone

For direct/local agent sessions in this repo, the upstream `agent-skills`
lifecycle is the mandatory working backbone. In this runtime, agents must invoke the
lifecycle skills from the upstream `agent-skills` plugin first, then add any
viney.ca blog skill from `.github/skills/` needed for repo-specific constraints
and conventions. Generic lifecycle skills are not vendored here (ADR-012).

Issue-assigned **Copilot cloud agents** still follow the label-first routing in
`.github/copilot-instructions.md`; this file describes the lifecycle backbone for
local/direct execution and command-driven workflows in the repo.

## Repo Instruction Layers

Use the repo's instruction sources as complementary layers:

1. `.github/copilot-instructions.md` — repo-wide instructions and hard boundaries for issue-assigned Copilot cloud agent work
2. `.github/instructions/` — path instructions that add file- or directory-specific rules when a touched path matches
3. `AGENTS.md` — shared memory for personas, scope boundaries, ownership, and handoffs; it adds repo context but does not override repo or path instructions
4. `CLAUDE.md` — local/direct execution guidance for lifecycle skill order and command-layer workflows

Runtime features such as custom agents or MCP/tool integrations can vary by execution environment. Use them when available, but do not imply every runtime exposes the same surface area.

## Product Boundary

`oviney/blog` is the source repository for the viney.ca publication. The primary
job of the instructions and skills in this repo is to help agents publish,
validate, review, and safely operate the blog.

Some agent and governance machinery in this repo is broader than the publishing
surface itself. Treat that machinery as supporting infrastructure, not as the
reason the repository exists. If a workflow, skill, or automation pattern
proves broadly reusable outside this site, it is a candidate for extraction
rather than indefinite expansion here.

## Persona Layers

Use the repo's current agent documentation in two complementary layers:

- `AGENTS.md` — the shared roster for personas, scope boundaries, ownership, handoffs, and documentation ownership.
- `.github/skills/` — lifecycle and repo support skills that shape *when* and *how* work happens.

If future runtime-specific persona directories are introduced, treat them as optional augmentations to this backbone rather than as the current source of truth.

| Phase | Default backbone | Add local augmentation when needed |
|-------|------------------|------------------------------------|
| **DEFINE** | `spec` | `github-issues-workflow` if the work should become a tracked GitHub issue |
| **PLAN** | `planning-and-task-breakdown` | Add repo planning context only when issue-specific ordering or decomposition needs local guidance |
| **BUILD** | `build` | `jekyll-development`, `economist-theme`, or `editorial` depending on domain |
| **VERIFY** | `test` | `jekyll-qa` for Playwright/CI/a11y/perf validation |
| **REVIEW** | `review` | `code-review` for repo-specific review standards |
| **SHIP** | `ship` | `git-operations` for repo PR and deployment workflow |

---

## GitHub Issue Routing

For non-trivial work on oviney/blog, prefer tracked GitHub Issues:

1. Define the work with `/spec`
2. Create or identify the GitHub issue
3. Apply the correct agent label (see table below)
4. Assign to `@copilot`: `gh issue edit <N> --repo oviney/blog --add-assignee "@copilot"`
5. The Copilot cloud agent picks it up, reads the relevant skill files, and opens a PR
6. Admin-merge when appropriate: `gh pr merge <N> --repo oviney/blog --admin --squash --delete-branch`

**Reserve direct work for:** triage, orchestration, admin-merges, pipeline debugging,
and tasks that cannot be expressed cleanly as a GitHub issue.

**Governance-surface reminder:** PRs that intentionally modify `.github/skills/`
or `.github/instructions/` should carry the `governance-update` label so the repo
scope guard treats them as deliberate governance work.

**Scope-explosion reminder:** PRs that are **structurally atomic** and cannot be
split without creating a worse intermediate `main` state may carry the
`bulk-content` label to bypass Rule 2 (the 15-file scope-explosion cap) in
`scripts/check-pr-scope.sh`. Use sparingly — the label is a deliberate-intent
exemption, not a general "split avoidance" tool. The scope guard cannot detect
misuse; reviewers must.

Valid `bulk-content` use cases:
- Atomic content backfills (e.g., adding a required front-matter field to every
  post when a validator gate goes live in the same PR — see #951 / PR #955)
- Mass author / byline / category / tag rename across many `_posts/`
- Atomic front-matter migrations that need every post in one commit for the
  validator to pass

Do **NOT** use `bulk-content` for:
- Unrelated changes you don't want to split into separate PRs
- Refactors of any size (refactors should be incremental; intermediate state is
  usually fine for refactors)
- Combining with `governance-update` to bypass two guards on a single PR —
  allowed but **requires an explicit justification in the PR description** naming
  why both bypasses are needed together. Reviewers should reject PRs that combine
  the two labels without that justification.

**Protected-file reminder:** PRs that intentionally modify `AGENTS.md` or
`ARCHITECTURE.md` should carry the `protected-file-update` label so the repo
scope guard treats the change as deliberate, issue-driven work rather than an
accidental side-effect. The label is **per-file** — it only relaxes Rule 1 for
`AGENTS.md` and `ARCHITECTURE.md`. Other protected files (`_config.yml`,
`Gemfile`, `Gemfile.lock`, `.github/CODEOWNERS`, `.github/copilot-instructions.md`)
remain unbypassable even with the label, because their audit trail must outlive
any single PR's intent.

Valid `protected-file-update` use cases:
- Issue-driven `AGENTS.md` updates that follow a tracked GitHub issue (e.g. #946
  promoting persona handoff prose into structured rows + Mermaid graph)
- Issue-driven `ARCHITECTURE.md` updates that record an architectural decision

Do **NOT** use `protected-file-update` for:
- Accidental drive-by edits to `AGENTS.md` or `ARCHITECTURE.md` — file a tracked
  issue first, then label the PR
- Modifications to other protected files (the label has no effect on them)

---

## Local Agent Labels

| Label | Skill File | Domain |
|-------|-----------|--------|
| `agent:creative-director` | `.github/skills/economist-theme/SKILL.md` | CSS, SCSS, layouts, responsive |
| `agent:qa-gatekeeper` | `.github/skills/jekyll-qa/SKILL.md` | Tests, CI, bugs, accessibility |
| `agent:editorial-chief` | `.github/skills/editorial/SKILL.md` | Posts, drafts, SEO, writing |
| `agent:audience-researcher` | `.github/skills/audience-research/SKILL.md` | Audience fit, reader journey, UX research |
| `agent:editorial-manager` | `.github/skills/editorial/SKILL.md` | Alias for editorial-chief |
| *(no label)* | `.github/skills/general/SKILL.md` | Docs, refactoring, misc |

Full roster and repo conventions: [`AGENTS.md`](AGENTS.md)  
Routing rules and hard boundaries: [`.github/copilot-instructions.md`](.github/copilot-instructions.md)

---

## Tech Stack

- **Jekyll 4.3.2** (Ruby 3.3) — static site, builds with `bundle exec jekyll build`
- **SCSS** — design system in `_sass/economist-theme.scss`, variables-only, never hardcode
- **Playwright** (TypeScript) — tests in `tests/playwright-agents/`, base URL `http://localhost:4000`
- **GitHub Actions** — CI in `.github/workflows/`, deploys to GitHub Pages on merge to `main`
- **Branch protection** — `main` requires 1 reviewer; use `--admin` to bypass as maintainer

---

## Protected Files (never modify)

`_config.yml` · `.github/CODEOWNERS` · `.github/copilot-instructions.md` · `Gemfile` · `Gemfile.lock`

---

## Key Commands

```bash
bundle exec jekyll build               # validate (run before every PR)
bundle exec jekyll serve --config _config.yml,_config_dev.yml   # local dev server
npx playwright test                    # run all tests (requires dev server)
bash scripts/validate-posts.sh --all   # validate front matter on all posts
bash scripts/validate-post-quality.sh  # run the editorial quality gate on all posts
bash scripts/production-smoke-tests.sh # run the post-deploy production smoke suite
```
