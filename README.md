# Ouray's Tech Blog

[![Deploy Jekyll site to Pages](https://github.com/oviney/blog/actions/workflows/jekyll.yml/badge.svg)](https://github.com/oviney/blog/actions/workflows/jekyll.yml)
[![Test Jekyll Build](https://github.com/oviney/blog/actions/workflows/test-build.yml/badge.svg)](https://github.com/oviney/blog/actions/workflows/test-build.yml)
[![Quality Tests](https://github.com/oviney/blog/actions/workflows/test-quality.yml/badge.svg)](https://github.com/oviney/blog/actions/workflows/test-quality.yml)
[![Security Audit](https://github.com/oviney/blog/actions/workflows/test-quality.yml/badge.svg)](https://github.com/oviney/blog/actions/workflows/test-quality.yml)

Software engineering insights on quality, testing, and AI - written in The Economist's signature style.

**Theme:** Custom Economist-inspired design system  
**Typography:** Merriweather (serif) + Inter (sans-serif)  
**Build:** Jekyll 4.3.2 via GitHub Actions  
**Deployment:** GitHub Pages

## About

Professional commentary on software quality engineering, test automation, and emerging technologies. 

**Content Generation**: Articles are produced using [economist-agents](https://github.com/oviney/economist-agents), a multi-agent AI system that generates publication-quality content with The Economist's voice.

## Repository Boundary

`oviney/blog` is the source repository for the **viney.ca publication**: content, theme, layouts, reader-facing quality checks, and deployment all live here.

The repository also contains some agent and governance automation used to operate the site today. That automation exists to support the blog, not to redefine this repository as a general-purpose agent platform. Reusable orchestration, evaluation, or governance tooling that proves valuable beyond this site should be treated as an **extraction candidate** for a separate repository rather than expanded indefinitely here.

## Local Development

```bash
# Install Jekyll
bundle install

# Run locally
bundle exec jekyll serve --config _config.yml,_config_dev.yml

# Visit http://localhost:4000
```

**Testing Locally:**

```bash
# Install testing dependencies
npm install

# Build the site (primary build truth)
bundle exec jekyll build

# Start Jekyll before browser-based QA
bundle exec jekyll serve --config _config.yml,_config_dev.yml

# Run visual regression tests (Playwright toHaveScreenshot vs committed baselines)
npm run test:visual:snap

# Run accessibility audit
npm run test:a11y

# Run Lighthouse performance/SEO tests
npm run test:lighthouse

# Run security audit
npm run test:security

# Run all tests
npm test

# Run the PR scope guard before opening a PR
bash scripts/check-pr-scope.sh

# If the PR changes .github/skills/ or .github/instructions/
PR_LABELS=governance-update bash scripts/check-pr-scope.sh
```

**Pre-commit Hook:**
The pre-commit hook automatically validates Jekyll builds before commits. This catches build errors locally before pushing to GitHub.

## Publishing

Content is published via Git:

```bash
git add _posts/new-article.md
git commit -m "Publish: Article title"  
git push origin main
```

GitHub Actions automatically builds and deploys changes to GitHub Pages.

**Build & Deployment:**
- Triggers on push to `main` branch
- Uses Jekyll 4.3.2 with custom Economist theme
- Deployment time: 1-2 minutes
- Monitor progress: https://github.com/oviney/blog/actions

**Quality Gates:**
- ✅ Pre-commit: Jekyll build validation (local)
- ✅ CI: Jekyll build test + HTML validation
- ✅ CI: Visual regression testing (Playwright `toHaveScreenshot` — blocking "🖼️ Visual Regression" job)
- ✅ CI: Accessibility testing (pa11y-ci WCAG 2.1 AA)
- ✅ CI: Performance testing (Lighthouse CI - Performance, SEO, Best Practices)
- ✅ CI: Security audit (npm audit)
- ✅ PR scope guard: `bash scripts/check-pr-scope.sh`
- ✅ Deployment: Automated to GitHub Pages

## Custom Theme

The site features a bespoke design system inspired by The Economist:

- **Typography**: Merriweather serif for body text, Inter for UI elements
- **Colors**: The Economist red (#E3120B) for accents, clean blacks and grays
- **Layout**: Red header banner, horizontal navigation, article cards, dark footer
- **Components**: Category breadcrumbs, read time indicators, featured images, related posts
- **Responsive**: Mobile-first design with breakpoints at 768px and 1024px

Theme source: `_sass/economist-theme.scss` (600+ lines)

## Project Structure

```
blog/
├── _posts/          # Blog articles (markdown)
├── _layouts/        # Custom theme layouts (default.html, post.html)
├── _sass/           # Custom Economist theme SCSS  
├── _includes/       # Reusable components
├── assets/          # Images, CSS, charts
├── .github/         # Deploy, QA, and repo-governance automation
├── scripts/         # Blog validation and operational support scripts
├── _config.yml      # Jekyll configuration
└── Gemfile          # Ruby dependencies
```

## Content Generation System

For details on the AI content generation pipeline, see [oviney/economist-agents](https://github.com/oviney/economist-agents).

## Repo Governance and Maintenance Tooling

This repository includes agent and governance tooling because it currently helps maintain the blog safely. It should be read as **supporting infrastructure for the publication**, not as the primary product of the repo.

Some of this tooling may move to a separate repository over time if it becomes broadly reusable outside viney.ca. Until then, the operating rule is simple: blog publishing, reader experience, and site quality come first; supporting automation should stay tightly scoped to those needs.

### Scope Self-Check

**Script:** `scripts/check-pr-scope.sh`

A lightweight pre-push self-check that every agent should run before opening or updating a PR. It diffs the current branch against `origin/main` and enforces four scope rules:

| Rule | What it flags |
|------|--------------|
| **1. Protected files** | Any change to `_config.yml`, `Gemfile`, `Gemfile.lock`, `.github/CODEOWNERS`, `.github/copilot-instructions.md`, `AGENTS.md`, or `ARCHITECTURE.md` |
| **2. Scope explosion** | More than 15 files changed in a single PR |
| **3. Governance surfaces** | Any change under `.github/skills/` or `.github/instructions/` — these require a dedicated issue |
| **4. Agent scope** | Files outside the active `agent:*` label's allowed zone (skipped entirely when no agent label is present) |

**When to run:** Before every `git push` on an agent branch.

```bash
bash scripts/check-pr-scope.sh

# If the PR carries a label-driven exemption, pass it in:
PR_LABELS=governance-update bash scripts/check-pr-scope.sh
```

- Exit `0` → no violations; safe to push.
- Exit `1` → one or more violations found; fix them before pushing.

#### Exemptions

Three are label-driven and one is author-driven. All are deliberate-intent
escapes — the script cannot detect misuse, so reviewers must.

| Exemption | Gated on | Effect |
|-----------|----------|--------|
| `bulk-content` | label | Skips Rule 2 |
| `governance-update` | label | Skips Rule 3 |
| `protected-file-update` | label | Relaxes Rule 1 **per-file**, for `AGENTS.md` and `ARCHITECTURE.md` only |
| Dependabot | `PR_AUTHOR` | Relaxes Rule 1 for `Gemfile` and `Gemfile.lock` only, and only when the diff touches nothing else |

The Dependabot exemption ([#1253](https://github.com/oviney/blog/issues/1253))
exists because those two files are protected so that an *agent* never edits them
as a side-effect — but Dependabot is the mechanism by which they are supposed to
change. Without it, every bundler bump failed `check-agent-scope` structurally
and could only be merged with `--admin`. It requires **both** an exact
`dependabot[bot]` author match **and** a diff confined to those two files, so a
bot PR that also reaches for `_config.yml` still trips the rule.

`_config.yml`, `.github/CODEOWNERS` and `.github/copilot-instructions.md` remain
unbypassable by any label or author.

No dependencies beyond `git` and `bash`. Fixture tests live in
`tests/scope-guard.sh` and run in CI alongside the guard itself.
