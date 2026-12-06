# AGENTS.md — Shared Agent Memory

This file documents the multi-agent system used to maintain this blog.
It serves as shared memory so each agent understands its role, boundaries,
and how to hand off work to sibling agents.

---

## Setup & Development

```bash
# Install dependencies
bundle install
npm install

# Build the site (validation — run before every PR)
bundle exec jekyll build

# Start dev server (local preview at http://localhost:4000)
bundle exec jekyll serve --port 4000

# Run Playwright tests (requires dev server running)
npx playwright test

# Run a single test file
npx playwright test tests/playwright-agents/navigation.spec.ts

# Run tests for a specific viewport
npx playwright test --project="Mobile Chrome"

# Validate blog posts (staged files only)
bash scripts/validate-posts.sh

# Validate all posts
bash scripts/validate-posts.sh --all
```

**Tech stack:** Jekyll (Ruby), SCSS, Vanilla JS, Playwright (TypeScript), GitHub Actions, GitHub Pages

---

## Agent Roster

### 1. Creative Director

| Property | Value |
|----------|-------|
| **Label** | `agent:creative-director` |
| **Skill file** | `.github/skills/economist-theme/SKILL.md` |
| **Domain** | Design, CSS, UI, layouts, responsive behaviour |
| **May touch** | `_sass/`, `_layouts/`, `assets/css/`, `assets/images/`, `assets/charts/`, `favicon.*` |
| **Must not touch** | `.github/workflows/`, `tests/`, `scripts/`, `_config.yml`, `_posts/` |
| **Valid handoff targets** | [Editorial Chief](#3-editorial-chief), [QA Gatekeeper](#2-qa-gatekeeper) |

**Responsibilities**: Maintains visual consistency with The Economist design language. Owns the `_sass/economist-theme.scss` design system (600+ lines). Ensures WCAG AA contrast, responsive breakpoints (320px / 768px / 1024px), and typography hierarchy.

**Handoff triggers**: When a design change requires content edits (e.g., front-matter image paths), hand off to Editorial Chief. When a visual change requires CI/test updates, hand off to QA Gatekeeper.

---

### 2. QA Gatekeeper

| Property | Value |
|----------|-------|
| **Label** | `agent:qa-gatekeeper` |
| **Skill file** | `.github/skills/jekyll-qa/SKILL.md` |
| **Domain** | Testing, CI/CD, bugs, accessibility, performance |
| **May touch** | `.github/workflows/`, `tests/`, `specs/`, `scripts/`, `playwright.config.ts`, `backstop.json`, `.pa11yci.json`, `lighthouserc.json`, `package.json` |
| **Must not touch** | `_sass/`, `_layouts/`, `_posts/`, `_config.yml` |
| **Valid handoff targets** | [Creative Director](#1-creative-director), [Editorial Chief](#3-editorial-chief) |

**Responsibilities**: Reviews PRs, monitors GitHub Actions pipelines, runs visual regression (BackstopJS), accessibility (Pa11y), and performance (Lighthouse) checks. Closes verified issues. Provides bug templates when users report defects.

**Handoff triggers**: When failing tests stem from a design regression, escalate to Creative Director. When a content error is caught in CI, escalate to Editorial Chief.

---

### 3. Editorial Chief

| Property | Value |
|----------|-------|
| **Label** | `agent:editorial-chief` (alias: `agent:editorial-manager`) |
| **Skill file** | `.github/skills/editorial/SKILL.md` |
| **Domain** | Content, blog posts, SEO, writing, documentation |
| **May touch** | `_posts/`, `_drafts/`, `docs/`, `*.md` (root level), `blog.html`, `search.html`, `search.json` |
| **Must not touch** | `_sass/`, `_layouts/`, `.github/workflows/`, `tests/`, `scripts/`, `_config.yml` |
| **Valid handoff targets** | [Creative Director](#1-creative-director), [QA Gatekeeper](#2-qa-gatekeeper) |

**Responsibilities**: Writes and edits blog posts using The Economist's editorial voice. Ensures SEO front-matter (title, description, categories, author). Normalises categories to exactly four values: `Quality Engineering`, `Software Engineering`, `Test Automation`, `Security`.

**Handoff triggers**: When a post requires a new layout or styling, hand off to Creative Director. When a published post causes a build failure, hand off to QA Gatekeeper.

---

### 4. Audience Researcher

| Property | Value |
|----------|-------|
| **Label** | `agent:audience-researcher` |
| **Skill file** | `.github/skills/audience-research/SKILL.md` |
| **Domain** | Audience research, UX, usability, reader journey |
| **May touch** | `docs/`, `references/`, `*.md` (root level) |
| **Must not touch** | `_posts/`, `_sass/`, `_layouts/`, `.github/workflows/`, `tests/`, `scripts/`, `_config.yml` |
| **Valid handoff targets** | [Creative Director](#1-creative-director), [Editorial Chief](#3-editorial-chief), [QA Gatekeeper](#2-qa-gatekeeper) |

**Responsibilities**: Investigates how the blog feels to readers across homepage, archive, search, post pages, and mobile navigation. Converts vague "make it more appealing" requests into evidence-backed recommendations and routes the resulting implementation work to design, editorial, or QA.

**Handoff triggers**: When findings require layout or visual hierarchy changes, hand off to Creative Director. When findings require copy, headline, SEO, or internal-link improvements, hand off to Editorial Chief. When findings require accessibility, interaction, or regression-proofing work, hand off to QA Gatekeeper.

---

### 5. General Agent (no label)

| Property | Value |
|----------|-------|
| **Label** | *(none)* |
| **Skill file** | `.github/skills/general/SKILL.md` |
| **Domain** | Documentation, refactoring, miscellaneous |
| **May touch** | Any file except the protected list below |
| **Must not touch** | `_config.yml`, `.github/CODEOWNERS`, `.github/copilot-instructions.md`, `Gemfile`, `Gemfile.lock` |
| **Valid handoff targets** | _(terminal — handles work end-to-end)_ |

**Responsibilities**: Handles cross-cutting concerns (e.g., shared memory files like this one), refactoring, and tasks that do not belong to a single specialised agent.

---

## Handoff Graph

The directed graph below visualises the per-persona handoff target rows above. It is derived from — and must stay consistent with — the per-persona `**Handoff triggers**:` prose. Adding a new persona means adding a new node *and* declaring its targets in both the persona's property table row and the Mermaid block below. The General Agent is terminal: it handles cross-cutting work end-to-end and does not transfer ownership.

The diagram is a visual aid. Screen-reader users can rely on the per-persona rows above and the prose triggers for each persona — those are the canonical source of truth.

The graph shows **who** hands off to whom; the [Handoff Packet](#handoff-packet) convention below defines **what** rides along with every transfer so the receiving persona starts with full context instead of reconstructing it.

```mermaid
graph LR
    CD[Creative Director] --> EC[Editorial Chief]
    CD --> QA[QA Gatekeeper]
    QA --> CD
    QA --> EC
    EC --> CD
    EC --> QA
    AR[Audience Researcher] --> CD
    AR --> EC
    AR --> QA
    GA(["General Agent (terminal)"])
```

### Handoff Packet

The Handoff Graph above declares the routes; a **Handoff Packet** declares the payload. Whenever one persona transfers ownership at a phase boundary (a `**Handoff triggers**:` condition fires), it must hand the next persona a structured packet so state is carried forward rather than lost. The receiving persona should be able to start work from the packet alone, without re-deriving context from the diff or chat history.

Every cross-persona handoff must include at least these fields:

| Field | What it captures |
|-------|------------------|
| **Context** | One-line summary of the intent — what problem is being solved and why the handoff is happening now. |
| **Work done** | Files touched and their outcomes (what changed, what passed, what was deliberately left alone). |
| **Artifacts / PRs** | Links to the branch, PR, issue, failing CI job, or screenshot the next owner needs. `GH-<number>`, a bare `#<number>`, and full URLs are all safe — the orchestrator reads issue refs only from closing keywords (GH-1183). |
| **Open questions** | The specific blocker, decision, or ambiguity that requires the receiving persona's expertise. |
| **Next owner** | The target persona, consistent with this persona's `**Handoff triggers**:` row and the Mermaid graph above. |
| **Acceptance checks** | The conditions that let the next owner confirm the handoff is resolved (e.g. `bundle exec jekyll build` passes, a specific test is green, contrast meets WCAG AA). |

The **Context**, **Work done**, and **Open questions** fields are the irreducible minimum — a packet missing any of them should be returned to the sender. The General Agent is terminal (see above) and does not emit Handoff Packets; it resolves cross-cutting work end-to-end.

---

## Protected Files (all agents)

The following files require human review and must **never** be modified by any agent:

- `_config.yml` — site-wide Jekyll configuration
- `.github/CODEOWNERS` — repository governance
- `.github/copilot-instructions.md` — agent routing rules
- `Gemfile` / `Gemfile.lock` — Ruby dependencies
- `.github/agents/` — agent automation internals

---

## Cross-Agent Conventions

- **Build validation**: `bundle exec jekyll build` must pass before merging.
- **Branching & PR workflow**: All work happens on a feature branch; PRs reference the issue (`Closes #N`). Never push directly to `main` and never merge Pull Requests automatically.
- **SCSS variables**: Never hardcode colours, fonts, or spacing — use variables from `_sass/economist-theme.scss`.
- **Categories**: Use exactly `Quality Engineering`, `Software Engineering`, `Test Automation`, or `Security`.
- **Max files per PR**: 30 — split larger changes across multiple PRs.
- **Accessibility**: WCAG AA minimum (4.5:1 contrast ratio).
- **No new dependencies** without explicit justification in the PR.

---

## Blog Publishing, Writing Standards & Workflow Guardrails

### Jekyll Post Filename & Front Matter Schema

Inferred from `_config.yml` (`markdown: kramdown`, `permalink: /:year/:month/:day/:title/`) and the most recent posts in `_posts/`, and enforced by `scripts/validate-posts.sh`:

- **Filename format**: `_posts/YYYY-MM-DD-<slug>.md` (lowercase ASCII words separated by single hyphens; `<slug>` matches the `slug` front-matter key).
- **Required front-matter keys** (validated by `scripts/validate-posts.sh`):
  - `layout`: `post`
  - `title`: quoted title string
  - `date`: `YYYY-MM-DD` (must not be in the future)
  - `author`: `"Ouray Viney"`
  - `categories`: inline YAML array using only `Quality Engineering`, `Software Engineering`, `Test Automation`, or `Security`
  - `tags`: inline bracket array with at least 2 lowercase-hyphenated tags (e.g., `tags: [quality-engineering, test-automation]`; never block-style YAML or uppercase characters)
  - `image`: root-relative path to an existing image under `/assets/images/` (e.g., `/assets/images/<slug>-hero.svg`; rasters must be at least 100×100 px)
- **Standard editorial & SEO keys** (present on all recent posts):
  - `description`: concise 1–2 sentence meta description
  - `subtitle`: editorial deck / subheadline
  - `slug`: lowercase-hyphenated slug matching the filename suffix
  - `image_alt`: descriptive alt text for the hero image
  - `image_caption`: editorial caption for the hero image

```yaml
---
layout: post
title: "Article Title"
date: YYYY-MM-DD
author: "Ouray Viney"
categories: ["Quality Engineering", "Test Automation"]
description: "One or two concise sentences summarising the post for SEO and previews."
subtitle: "A sharp deck framing the core engineering argument."
slug: "short-kebab-slug"
tags: [quality-engineering, test-automation]
image: /assets/images/short-kebab-slug-hero.svg
image_alt: "Descriptive alt text for the hero illustration."
image_caption: "Editorial caption connecting the visual to the post's argument."
---
```

### Writing Standards

- **Voice & clarity**: Concise, direct, active voice. Lead with the engineering argument and cut preamble.
- **Technical depth**: Staff-engineer technical depth grounded in real systems, trade-offs, failure modes, and checkable practices.
- **Zero consulting filler**: No corporate buzzwords, passive hedging, or AI clichés.
- **Evidence & honesty**: No invented claims, fabricated statistics, unverified quotes, or made-up URLs. Every factual claim or benchmark must cite a real, verifiable source.
- **Editorial hygiene**: Strip any "Fact-Check Notes" or draft review notes from the article body before committing and place them in the Pull Request description instead.

### Workflow Guardrails

- **Never push directly to `main`.** Always create a feature branch (e.g., `post/YYYY-MM-DD-<short-slug>` for blog posts) and open a Pull Request against `main`.
- **Never merge Pull Requests automatically.** Stop after opening or updating the PR and return the PR URL for human review and approval.

---

## Skill Invocation — Lifecycle Mapping

Each task maps to a development phase. Find your phase, invoke the corresponding skill.

```
Task arrives
    │
    ├── Bug / incident / production issue? ────→ github-issues-workflow
    ├── Audience / UX / reader journey? ───────→ audience-research
    ├── Content / post / SEO? ─────────────────→ editorial
    ├── Design / CSS / layout? ────────────────→ economist-theme
    ├── Tests / CI / QA? ──────────────────────→ jekyll-qa
    ├── Jekyll build / Liquid templates? ──────→ jekyll-development
    ├── Git / branch / PR / commit? ───────────→ git-operations
    ├── Sprint planning / backlog? ────────────→ planning
    └── Code review? ──────────────────────────→ code-review
```

| Phase | What you're doing | Skill |
|-------|------------------|-------|
| **REPORT** | Bug, incident, feature request | `github-issues-workflow` |
| **DISCOVER** | Audience research, usability review, reader journey | `audience-research` |
| **PLAN** | Sprint planning, task breakdown | `planning` |
| **BUILD** | Jekyll, SCSS, Liquid, layouts | `jekyll-development` + `economist-theme` |
| **WRITE** | Blog posts, drafts, SEO | `editorial` |
| **TEST** | Playwright, pa11y, Lighthouse, CI | `jekyll-qa` |
| **REVIEW** | PR review, code quality check | `code-review` |
| **SHIP** | Commit, push, open PR, deploy | `git-operations` |

**Meta-skill:** `.github/skills/using-agent-skills/SKILL.md` — read this when unsure which skill applies.

---

## Architectural Decisions

See [`decisions.md`](decisions.md) for a log of architectural decisions that span agent sessions.

---

## Documentation Ownership Map

Every documentation file has an explicit owner and a review cadence.
Ownership means the agent is responsible for keeping the file accurate and up to date.
The automated doc-audit workflow (`.github/workflows/doc-audit.yml`) flags stale or broken
docs and assigns issues to the appropriate owner.

| File / Path | Owner | Review cadence |
|---|---|---|
| `AGENTS.md` | General Agent | On any agent/workflow change |
| `CLAUDE.md` | General Agent | On any skill file or routing change |
| `decisions.md` | General Agent | On any architectural decision |
| `.github/skills/economist-theme/SKILL.md` | Creative Director | On any design-system change |
| `.github/skills/jekyll-qa/SKILL.md` | QA Gatekeeper | On any CI/testing change |
| `.github/skills/editorial/SKILL.md` | Editorial Chief | On any content-workflow change |
| `.github/skills/audience-research/SKILL.md` | Audience Researcher | On any research-workflow change |
| `.github/skills/general/SKILL.md` | General Agent | On any scope/workflow change |
| `.github/skills/git-operations/SKILL.md` | General Agent | On any git-workflow change |
| `.github/skills/github-issues-workflow/SKILL.md` | General Agent | On any issue-workflow change |
| `.github/skills/jekyll-development/SKILL.md` | QA Gatekeeper | On any dev-server change |
| `docs/` | Editorial Chief | Monthly |
| `README.md`, `GETTING_STARTED.md` | General Agent | On any setup change |
| `CHANGELOG.md` | General Agent | On every sprint |
| `ARCHITECTURE.md` | General Agent | On any structural change |

### Doc-Audit Automation

The `.github/workflows/doc-audit.yml` workflow runs every Monday at 08:00 UTC (and on manual dispatch) and performs:

**Structural checks:**
- All internal Markdown links in `*.md` files resolve to existing files
- All `bash` / `sh` code blocks in skill files reference known commands (see `scripts/doc-audit.sh` for the full allow-list)
- All file paths explicitly referenced in docs (`` `path/to/file` `` patterns) exist in the repo
- All workflow files referenced in docs exist in `.github/workflows/`
- Shared routing docs (`AGENTS.md`, `CLAUDE.md`, `.github/skills/README.md`) do not reference missing command-layer or persona-layer directories

**Staleness checks:**
- Skill files not updated in > 90 days → flag for human review
- `AGENTS.md` agent roster labels match actual GitHub labels in the repo

When a check fails, the workflow files a GitHub issue with label `doc-debt` and `P2:medium`
so the correct owner can address it promptly.
