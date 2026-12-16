# Skills Index

The skills in this directory are **blog-specific**: they encode the workflows,
constraints, and quality gates for running viney.ca. Generic engineering
lifecycle skills (`spec-driven-development`, `planning-and-task-breakdown`,
`incremental-implementation`, `test-driven-development`,
`code-review-and-quality`, `git-workflow-and-versioning`, and the rest) come
from the upstream [`agent-skills`](https://github.com/addyosmani/agent-skills)
plugin and are not vendored here (ADR-012, #1430).

Issue-assigned **Copilot cloud agents** follow `.github/copilot-instructions.md`,
then any matching path instructions in `.github/instructions/`. Use `AGENTS.md`
for persona boundaries and `CLAUDE.md` for the local lifecycle backbone.

## Lifecycle Backbone (upstream)

| Phase | Local wrapper | Upstream skill | Blog augmentation |
|---|---|---|---|
| Define | `/spec` | `spec-driven-development` | `github-issues-workflow` for tracked work |
| Plan | `/plan` | `planning-and-task-breakdown` | — |
| Build | `/build` | `incremental-implementation` | `jekyll-development`, `economist-theme`, or `editorial` |
| Verify | `/test` | `test-driven-development` | `jekyll-qa` |
| Review | `/review` | `code-review-and-quality` | `code-review` |
| Ship | `/ship` | `git-workflow-and-versioning` | `git-operations` |
| Discovery | — | — | `using-agent-skills` |

The local `/test` and `/review` wrappers record the exact content tested and
reviewed for the lifecycle push gate. Invoke those wrappers, not only the
upstream guide, before pushing.

## Blog Skills

| Domain | Skill | Use for |
|---|---|---|
| Skill routing | [using-agent-skills](using-agent-skills/SKILL.md) | Choosing the lifecycle phase, then the blog skill |
| Issue workflow | [github-issues-workflow](github-issues-workflow/SKILL.md) | Filing, triaging, labeling, and tracking work |
| Jekyll implementation | [jekyll-development](jekyll-development/SKILL.md) | Dev server, Liquid, content/layout validation |
| QA and deployment checks | [jekyll-qa](jekyll-qa/SKILL.md) | Playwright, CI, accessibility, deployment verification |
| Design system | [economist-theme](economist-theme/SKILL.md) | SCSS, layouts, responsive design |
| Editorial workflow | [editorial](editorial/SKILL.md) | Posts, SEO, writing, and content standards |
| Audience and UX discovery | [audience-research](audience-research/SKILL.md) | Reader journey and audience-fit research |
| Repo review conventions | [code-review](code-review/SKILL.md) | Blog-specific review expectations |
| Repo git workflow | [git-operations](git-operations/SKILL.md) | PR templates, issue linkage, branch conventions |
| Cross-cutting repo work | [general](general/SKILL.md) | Shared docs, refactors, misc repo-wide changes |

## Command Layer

- `/spec` → `spec-driven-development` + `github-issues-workflow`
- `/plan` → `planning-and-task-breakdown`
- `/build` → `incremental-implementation` + the relevant blog skill
- `/test` → local snapshot-recording wrapper + `test-driven-development` + `jekyll-qa`
- `/review` → local snapshot-recording wrapper + `code-review-and-quality` + `code-review`
- `/ship` → `git-workflow-and-versioning` + `git-operations`

Add a new skill here only when it encodes something specific to this blog.
Keep it short: a `SKILL.md` with `name` and `description` front matter.
