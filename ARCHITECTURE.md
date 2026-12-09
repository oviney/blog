# Architecture

A high-level overview of the systems that make up https://www.viney.ca/.

## System Diagram

```
┌─────────────────────────────────────────────────────────────┐
│  Content & Code (GitHub: oviney/blog)                        │
│                                                              │
│  _posts/ ──┐                                                 │
│  _layouts/ ─┤                                                │
│  _sass/    ─┼─► Jekyll 4.3.2 build ──► GitHub Pages         │
│  _includes/ ─┤                          (www.viney.ca)       │
│  _config.yml ┘                                               │
│                                                              │
│  GitHub Actions                                              │
│  ├── jekyll.yml        (deploy on push to main)              │
│  ├── test-build.yml    (build + HTML validation)             │
│  └── test-quality.yml  (visual, a11y, Lighthouse, security)  │
└─────────────────────────────────────────────────────────────┘
```

## Components

### Jekyll (Static Site Generator)

- **Version**: 4.3.2
- **Config**: `_config.yml`
- **Build**: Runs in GitHub Actions on every push to `main`
- **Output**: Static HTML/CSS/JS deployed to GitHub Pages

**Key directories**:

| Path | Contents |
|---|---|
| `_posts/` | Blog articles (Markdown with YAML front matter) |
| `_layouts/` | HTML templates (`default.html`, `post.html`) |
| `_sass/` | SCSS stylesheets (`economist-theme.scss`) |
| `_includes/` | Reusable HTML fragments |
| `_data/` | Structured data (YAML/JSON) |
| `assets/` | Static files (images, fonts, JS) |

### Economist Theme

A custom design system (`_sass/economist-theme.scss`, 600+ lines) inspired by The Economist's visual identity.

- **Typography**: Merriweather (serif) for body, Inter (sans-serif) for UI — loaded from Google Fonts
- **Colours**: Economist red `#E3120B` for accents, `#1a1a1a` text on white
- **Layouts**: `default.html` wraps all pages; `post.html` extends it for articles
- **Responsive**: Mobile-first SCSS with breakpoints at 768px and 1024px

See [`.github/skills/economist-theme/SKILL.md`](.github/skills/economist-theme/SKILL.md) for design guidelines.

### GitHub Actions

Six workflows under `.github/workflows/` (agent automation and scheduled
reporters were retired in #1425; see ADR-012):

| Workflow | Trigger | Purpose |
|---|---|---|
| `jekyll.yml` | Push to `main` | Build and deploy to GitHub Pages |
| `test-build.yml` | Push / PR | Jekyll build, HTML/link checks, post validation, scope guard |
| `test-quality.yml` | Push / PR | Visual regression, pa11y-ci, Lighthouse CI, npm audit |
| `content-validation.yml` | PR touching posts | Front-matter and editorial quality gates |
| `production-smoke-tests.yml` | After deploy | Post-deploy smoke suite against www.viney.ca |
| `copilot-setup-steps.yml` | Copilot agent | Environment setup for the Copilot cloud agent |

### Playwright Testing

End-to-end tests live in `tests/` and `specs/`.

- **Config**: `playwright.config.ts`
- **Specs**: `tests/`, `specs/`

### Published vs. internal files

Jekyll copies any file without front matter into `_site` verbatim. Everything
that is repo tooling or agent context (`scripts/`, `hooks/`, `tests/`, `specs/`,
`tasks/`, `references/`, `agents/`, root `*.md` docs) is listed under `exclude:`
in `_config.yml` so it is never served (#1426).
`tests/playwright-agents/sitemap-exclusions.spec.ts` asserts those paths 404.

### Content Generation

Articles are drafted by [economist-agents](https://github.com/oviney/economist-agents), a separate multi-agent AI system that generates content in The Economist's editorial voice. All AI-generated content is reviewed and approved by a human editor before publication. An AI disclosure appears on assisted articles.

## Data Flow

```
Author / economist-agents
        │
        ▼
  Markdown post (_posts/)
        │
        ▼
  git commit + push
        │
        ▼
  GitHub Actions (jekyll.yml)
        │
        ├── bundle exec jekyll build
        │         │
        │         ▼
        │   _site/ (static HTML/CSS)
        │         │
        └─────────▼
             GitHub Pages
                  │
                  ▼
           www.viney.ca (CDN)
```

## Quality Gates

Changes to `main` must pass all automated checks before serving live traffic:

1. **Pre-commit** (local): Jekyll build validation
2. **test-build.yml**: Jekyll build + HTML validation
3. **test-quality.yml**: Visual regression (BackstopJS), accessibility (pa11y-ci WCAG 2.1 AA), performance/SEO (Lighthouse CI), security (npm audit)
4. **Deployment**: Jekyll build in `jekyll.yml`; if it fails, the previous version stays live

## Key Technologies

| Technology | Version | Role |
|---|---|---|
| Jekyll | 4.3.2 | Static site generator |
| Ruby | 3.3 | Jekyll runtime |
| SCSS/Sass | via Jekyll | Stylesheet compilation |
| Node.js | 18+ | Test tooling |
| BackstopJS | npm | Visual regression testing |
| pa11y-ci | npm | Accessibility testing |
| Lighthouse CI | npm | Performance/SEO testing |
| Playwright | npm | End-to-end tests |
| Chart.js | CDN | Dashboard visualisations |
| GitHub Actions | — | CI/CD automation |
| GitHub Pages | — | Static hosting |

## Related Documentation

- [GETTING_STARTED.md](GETTING_STARTED.md) — local setup and development workflow
- [docs/CURRENT_STATE.md](docs/CURRENT_STATE.md) — current production state
- [docs/DEVELOPMENT_WORKFLOW.md](docs/DEVELOPMENT_WORKFLOW.md) — day-to-day development guide
- [.github/skills/README.md](.github/skills/README.md) — agent skill files index
