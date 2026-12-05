---
applyTo: "_posts/**"
---

# Blog Post Editorial Review Rubric

Audit every Pull Request that adds or modifies files under `_posts/` against the four criteria below. Be direct, specific, and concise.

## 1. Technical Accuracy & Unsupported Claims

- Verify that every factual assertion, metric, benchmark, study citation, and architectural claim is technically sound and backed by evidence or a real source link.
- Flag any claim missing evidence or a source link, any statistic lacking a denominator or scope, and any link or citation that appears unverified, broken, or mismatched with the text.
- Flag overstatements that turn an anecdote, case study, or narrow benchmark into a universal rule.

## 2. Voice & Fluff

- Enforce a concise, direct, active voice with staff-engineer technical depth.
- Flag passive hedging (e.g., "it can be argued", "may potentially", "it is worth noting"), consulting jargon (e.g., "leverage synergies", "holistic paradigm", "unlock value"), and AI clichés (e.g., "delve", "tapestry", "game-changer", "in today's fast-paced landscape").
- For every flagged phrase or paragraph, provide direct, tighter replacement text rather than abstract commentary.

## 3. Jekyll Build Hygiene

- **YAML front matter**: Valid YAML delimited by `---` containing all required keys (`layout: post`, `title`, `date`, `author`, `categories`, `tags`, `image`) plus standard editorial/SEO keys (`description`, `subtitle`, `slug`, `image_alt`, `image_caption`).
- **Date & slug**: Filename follows `_posts/YYYY-MM-DD-<slug>.md`, `date` is a valid `YYYY-MM-DD` value not in the future, and `slug` matches the filename suffix.
- **Categories & tags**: `categories` uses only `Quality Engineering`, `Software Engineering`, `Test Automation`, or `Security`; `tags` uses inline bracket syntax (`tags: [tag-one, tag-two]`) with at least 2 lowercase-hyphenated tags.
- **Markdown & links**: Valid kramdown Markdown with no extra `#` H1 in the body (start sections at `##`), clean relative/internal links (`/YYYY/MM/DD/<slug>/` pointing to real posts), and no leftover "Fact-Check Notes" or draft scaffolding in the body.
- **Images & alt text**: `image` and inline images reference real files under `/assets/images/` (no base64 data URIs), and both `image_alt` and Markdown image alt text (`![alt text](...)`) are present and descriptive.

## 4. Severity Grouping & Output Format

Group every finding under one of three severity levels and include the file/line reference plus a concrete, commitable replacement (`suggestion` code block where possible):

- **High** (block merge): Technical inaccuracies, unsupported claims or missing sources, invalid YAML or missing required front-matter keys, future dates, broken links or missing image files, missing alt text, leftover fact-check/draft notes.
- **Medium** (fix before publish): Passive hedging, consulting filler, AI clichés, shallow or vague technical explanations, missing SEO/editorial keys (`description`, `subtitle`, `slug`, `image_caption`).
- **Low** (optional polish): Minor tightening, transition smoothing, or optional internal cross-links.

If a category has no findings, state that briefly and do not invent nits.
