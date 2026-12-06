---
applyTo: "_posts/**"
excludeAgent: "cloud-agent"
---

# Blog Post Editorial Review Rubric

Audit every Pull Request that adds or modifies files under `_posts/` against the four criteria below. Base front-matter, category, file-naming, and image-path conventions are defined in `.github/instructions/posts.instructions.md` and `AGENTS.md`; use this rubric to enforce review-time editorial quality and CI readiness without contradicting those conventions.

## 1. Technical Accuracy & Unsupported Claims

- Audit every factual assertion, metric, benchmark, study reference, and architectural claim for staff-engineer technical accuracy.
- Flag any claim missing concrete evidence or a source link, any statistic missing its denominator or scope, and any citation or URL that appears unverified, broken, or mismatched with the prose.
- Flag overstatements that generalize a narrow benchmark, anecdote, or single case study into a universal rule.

## 2. Voice & Fluff

- Enforce a concise, direct, active voice with concrete engineering substance.
- Flag passive hedging (e.g., "it can be argued", "may potentially", "it is worth noting"), consulting jargon (e.g., "leverage synergies", "holistic paradigm", "unlock value"), and AI clichés (e.g., "delve", "tapestry", "game-changer", "in today's fast-paced landscape").
- For every flagged passage, provide direct, tighter replacement text rather than abstract commentary.

## 3. Jekyll Build Hygiene

Verify compliance with `.github/instructions/posts.instructions.md`, `AGENTS.md`, and `scripts/validate-posts.sh`, focusing on review-time build and editorial defects:

- **YAML & metadata validity**: Front matter parses cleanly between `---` fences; `date` is valid `YYYY-MM-DD` and not in the future; `slug` matches the filename suffix; `tags` uses inline bracket syntax (`tags: [tag-one, tag-two]`) with at least 2 lowercase-hyphenated tags; standard editorial/SEO keys (`description`, `subtitle`, `slug`, `image_alt`, `image_caption`) are present and non-empty.
- **Markdown & links**: Valid kramdown Markdown, no broken relative links or internal `/YYYY/MM/DD/<slug>/` post links, and no leftover "Fact-Check Notes" or draft scaffolding inside the article body.
- **Image integrity & alt text**: Referenced image paths resolve to real, non-stub files under `/assets/images/`, and both `image_alt` and inline Markdown image alt text (`![alt text](...)`) are present and descriptive.

## 4. Severity Grouping & Output Format

Group every finding under one of three severity levels with exact file/line references and concrete, commitable replacements (`suggestion` blocks wherever applicable):

- **High** (block merge): Technical inaccuracies, unsupported claims or missing sources, invalid YAML or missing required front-matter keys, future dates, broken links or missing/stub images, missing alt text, leftover fact-check/draft notes.
- **Medium** (fix before publish): Passive hedging, consulting filler, AI clichés, shallow or vague technical explanations, missing editorial/SEO keys (`description`, `subtitle`, `slug`, `image_caption`).
- **Low** (optional polish): Minor phrasing tightening, transition smoothing, or optional internal cross-links.

If a category has no findings, state that briefly and do not invent nits.
