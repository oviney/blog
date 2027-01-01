---
name: editorial
description: 'Editorial standards for blog content. Use when writing posts, editing articles, managing SEO, updating documentation, or reviewing content quality.'
version: 2.5.0
triggers:
  - Write or edit a blog post
  - SEO improvements needed
  - Content review or proofreading
  - Documentation writing or cleanup
---

## Context

The Editorial Chief maintains content quality across the blog. This includes writing blog posts, editing documentation, ensuring SEO best practices, and maintaining the Economist editorial voice.

**Production URL**: https://www.viney.ca
**Content Directory**: `_posts/`
**Drafts Directory**: `_drafts/`

## Blog Post Standards

### Front Matter (required)

```yaml
---
layout: post
title: "Title in Title Case"
date: YYYY-MM-DD
author: "Ouray Viney"
categories: ["Quality Engineering"]  # One of: Quality Engineering, Software Engineering, Test Automation, Security
tags: [tag1, tag2]
image: /assets/images/post-slug.png
image_alt: "Concise description of the visible scene"
image_caption: "Illustration: short line explaining the image's editorial point"
---
```

### Hero image rules

- `image_alt` must describe the visible scene for readers using assistive technology
- `image_alt` must **not** contain image-generation prompt language, art direction, or rendering style notes
- `image_caption` is required and should explain the image's story in one short line (credit budget ≤ 40 chars)
- Prefer one clear metaphor or conflict over diagrams, taxonomies, or labelled explainer art
- Avoid in-image copy; Economist-style theme images should usually carry the idea visually (SVG hero images must contain zero `<text>` elements)

### Categories (use exactly one)

- `Quality Engineering` — QE strategy, testing practices, quality metrics
- `Software Engineering` — development practices, architecture, AI in development
- `Test Automation` — automation frameworks, self-healing tests, CI/CD
- `Security` — cybersecurity, network security, compliance

### Tags (required: ≥ 2 per post, target 2–5)

Format: `lowercase-hyphen`. Acronyms become lowercase (`AI` → `ai`). Avoid `QA` as a standalone tag; use `qa-strategy` or `quality-engineering` instead.

Tags must use **inline bracket format**: `tags: [foo, bar]`. Block-style YAML is not detected by the validator.

| Group | Canonical tags |
|---|---|
| Quality Engineering | `quality-engineering` `software-testing` `defect-prevention` `quality-metrics` `cost-of-quality` `qa-strategy` `quality-management` |
| Test Automation | `test-automation` `ci-cd` `self-healing-tests` `playwright` `test-maintenance` `test-roi` `testing-theater` |
| Software Engineering | `software-engineering` `engineering-leadership` `technical-debt` `platform-engineering` `developer-experience` `digital-transformation` `architecture` |
| Security | `security` `security-debt` `cybersecurity` `enterprise-security` `threat-detection` |
| Cross-cutting | `ai` `ai-testing` `code-quality` `productivity` `devops` `cost-benefit` `machine-learning` |

Tags outside this list are allowed when none fit; document the addition in the PR. `validate-posts.sh` enforces presence, a minimum of 2 tags, and lowercase-hyphen casing. The 5-tag maximum is advisory.

### Writing Style

- **Voice**: Professional, analytical, data-driven — inspired by The Economist
- **Structure**: Lead with the key insight, support with data, conclude with implications
- **Length**: 800-1500 words (4-7 min read) for standard essays; longer field reports are permitted when technical evidence and reproducibility justify the depth
- **Citations**: Include specific data points with verified sources
- **Tone**: Authoritative but accessible, avoid jargon without explanation

### SEO Checklist

- [ ] Title under 60 characters
- [ ] Meta description (`description` front matter, ≤ 160 chars)
- [ ] Standfirst (`subtitle`, target 20–28 words, soft cap 40, hard cap 60)
- [ ] One H1 (the title), logical H2/H3 hierarchy
- [ ] Image with descriptive alt text that describes the scene, not the art direction
- [ ] Image caption that explains the image's editorial point (≤ 40 chars)
- [ ] Internal links to related posts where natural
- [ ] Category correct (one of the four allowed values)
- [ ] Tags: 2–5 entries, `lowercase-hyphen`, from canonical vocabulary

## Documentation Standards

### When editing docs (not blog posts)

- Be concise — remove filler words
- Lead with what the reader needs to do, not background
- Use code blocks for commands and file paths
- Keep files focused — one topic per file
- Update version numbers in front matter when editing skill files

### Documentation cleanup rules

- **Delete** files that document completed one-time tasks (migrations, setup)
- **Update** files that have outdated information but are still useful
- **Keep** files that define active standards, conventions, or workflows
- Anything deleted is preserved in git history — don't hesitate to remove stale docs

## File Naming

- Posts: `YYYY-MM-DD-slug-with-hyphens.md`
- Images: `/assets/images/slug-matching-post.png` (or `.svg`)
- Charts: `/assets/charts/slug-matching-post.png` (or `.svg`)

## Editorial Review & Evidence Verification Standard

Every AI-generated editorial review **must** be saved privately (never inside published post bodies or `_site/`) and contain three parts in order: **Section A — Editorial Notes**, **Section B — Claim-Level Verification Report**, and **Section C — Revision Integrity Manifest**.

### Proportionality

Apply experiment, first-hand record, and reproducibility checks strictly where an article makes empirical, technical-setup, or product-behaviour claims. Do **not** impose experiment methods tables or code-execution tests on opinion essays or non-empirical posts. Likewise, impose **no universal word-count cap** and **no automated keyword scoring of prose**—editorial judgements must be reasoned from reader value and primary evidence, with justified `N/A` wherever a check does not apply.

### Separate Evidence & Editorial Verdicts (Dual Gate)

Technical or factual clearance alone is **never sufficient** for `PUBLISH`. Every substantive private review must record **three explicit, unambiguous top-level decisions** (so automated verification never silently clears a missing, ambiguous, or unrecognised verdict):

```markdown
- **Evidence verdict:** `PASS` | `FAIL`
- **Editorial verdict:** `PASS` | `FAIL`
- **Final recommendation:** `PUBLISH` | `REVISE`
```

`PUBLISH` is permitted **only** when **both** `Evidence verdict: PASS` (zero blocking rows in Section B) **and** `Editorial verdict: PASS` (all six dimensions in Section A explicitly judged `PASS` or justified `N/A`, with zero `FAIL`, duplicate, malformed, or contradictory rows).

**Distinguishing structural validity, partial checks, completed verification, and human publication approval:**
- A structurally valid `REVISE` assessment (matching manifest, unambiguous verdicts) is reported as `VALID_REVISE` with `publication_authorized: false` (`publication_status: BLOCKED_REVISE`)—never as publication approval.
- A partial check run without `--require-publish` (for example, omitting `--check-layout` or `--check-links` during development) returns `PARTIAL_PASSED` with `publication_authorized: false` (`publication_status: NOT_AUTHORIZED_INCOMPLETE`)—never `AUTHORIZED_FOR_PUBLISH`.
- Automated release gates must pass `--require-publish`, which exits nonzero (`INCOMPLETE_VERIFICATION` / `BLOCKED_INCOMPLETE` or `PUBLICATION_NOT_AUTHORIZED`) unless **every mandatory verification step** (`--manifest`, `--check-links`, and `--check-layout`) completed with zero errors and `PUBLISH` (`Evidence=PASS`, `Editorial=PASS`), returning `publication_authorized: true` (`AUTHORIZED_FOR_PUBLISH`).
- Automated `AUTHORIZED_FOR_PUBLISH` clearance is strictly a prerequisite for human review—the author retains final publication approval.

### Section A — Editorial Notes & Editorial Judgements

Qualitative feedback covering:
- Structure, scannability, and argument flow
- Tone and voice consistency with The Economist style
- Missing context, causal overreach, overgeneralisation, or fairness to vendors/open-source projects
- Cross-artifact consistency across prose, code blocks, tables, illustrations, alt text, and captions
- Confidentiality and personal attribution (zero employer/internal disclosure unless explicitly authorised)

Every review must include an explicit **Editorial Judgements** table assessing six proportionate dimensions, with concrete **Reason & Evidence** for every row (including justified `N/A` when a dimension genuinely does not apply, such as an opinion essay with no diagrams, product criticism, empirical experiment evidence, or setup instructions):

```markdown
### Editorial Judgements

| Dimension | Status | Reason & Evidence |
|---|---|---|
| Practical reader usefulness | PASS / FAIL / N/A | Does the post give its intended reader an actionable takeaway or safe, reproducible path where technical? |
| Nearest existing capabilities checked | PASS / FAIL / N/A | Before criticizing a tool/product or requesting features, were the nearest documented current controls checked and credited? |
| Narrative payoff and pace | PASS / FAIL / N/A | Does the strongest finding/decision land as the payoff without repetitive audit-log drag (judged on craft, not a fixed length cap)? |
| Diagram readability and mobile access | PASS / FAIL / N/A | Where diagrams appear, do phone-width readers get full-size links, concise text takeaways, and short useful `alt` text (with detail in `<desc>` or prose), verified on the **actual built full page** at `320px`, `390px`, and `1280px` with zero horizontal overflow (never a substitute CSS fixture)? |
| Integrity of tested vs suggested steps | PASS / FAIL / N/A | Are historical tested configurations/steps separated clearly from current-docs or unexecuted suggested steps? |
| Engineering discovery & practice coverage | PASS / FAIL / N/A | Does the post capture the most valuable engineering discoveries from the underlying evidence—including unexpected successes, failure modes, practical workarounds, and changes in engineering practice—without burying them or drifting beyond observed evidence? |
```

Any `FAIL` row—or any missing or unjustified dimension—sets `Editorial verdict: FAIL` and blocks `PUBLISH` even when Section B is completely green.

Any new copy suggested by the reviewer that does not appear in the original post must be labeled `[Suggested rewrite]` so the author can distinguish reviewer suggestions from original content.

### Section B — Claim-Level Verification Report

List **every material factual claim atomically** — never bundle unrelated factual claims into a single `VERIFIED` row when they rely on separate sources or observations.

```markdown
## Verification Report

| # | Claim & Location | Evidence Type | Source / Sanitised Ref | Supporting Passage / Observation | Version & Date | Status | Remaining Limitations |
|---|------------------|---------------|------------------------|----------------------------------|----------------|--------|-----------------------|
```

#### Evidence types & acceptance criteria

| Evidence Type | What qualifies | Acceptance requirement |
|---|---|---|
| **Public source** | External docs, papers, benchmarks, release notes, public issues | Live HTTP resolution checked (distinguishing confirmed `4xx/5xx` from transient network/access blocks); final redirect destination matches topic; exact supporting passage on the target page directly supports the claim for the relevant product/version. Public issues must be described as user reports unless root cause and resolution are confirmed. |
| **First-hand recorded** | Author's own logs, measurements, traces, or configs **directly inspected by the reviewer** | Supported by reviewer-inspected private evidence referenced via a sanitised identifier (never exposing private paths/secrets publicly), paired with a concise sanitised methods/configuration/limitations summary in the article. |
| **Author-confirmed experience** | First-person motivation, judgment, recollection, or direct action explicitly confirmed by the author | Matches an explicit author statement without AI embellishment. Reconstructed emotions, motives, or unconfirmed actions must be neutralised or marked `⚠️ NEEDS-AUTHOR-CONFIRM`. |
| **Secondary AI report** | A claim about private records reported by another AI system, not directly inspected by this reviewer | **Never** mark verified solely because another AI described it as verified. Must be directly inspected or marked `⚠️ NEEDS-AUTHOR-CONFIRM` for human sign-off. |
| **Inference / Causation** | Causal claim, generalisation, or interpretation beyond raw observations | Must be explicitly qualified as inference unless backed by a controlled comparison or baseline. Correlated log fields are not independent verification; missing records never prove an event did not occur; functional success does not erase a protocol violation. |
| **Opinion / Recommendation** | Practitioner advice, product feedback, or editorial judgement | Clearly framed as personal practice/opinion, bounded to tested versions and surfaces, and grounded in observed evidence rather than asserting untested product-wide absences. |
| **Unresolved** | Open question where available evidence cannot establish root cause or parameter values | Preserves the uncertainty explicitly in prose without speculating. |

#### Status labels

| Label | Meaning | Blocks PUBLISH? |
|---|---|---|
| `✅ VERIFIED-PUBLIC` | Public URL resolves cleanly and inspected page content directly supports the exact claim | No |
| `✅ VERIFIED-RECORDED` | First-hand observation directly inspected by the reviewer in private evidence, with sanitised methods/limitations in the post | No |
| `✅ AUTHOR-CONFIRMED` | First-person experience/judgment explicitly confirmed by the author (not reconstructed) | No |
| `ℹ️ OPINION-BOUNDED` | Clearly framed personal recommendation or bounded judgement (no unverified factual premise) | No |
| `⚠️ NEEDS-LINK` | Public source missing, hyperlink omitted, or URL confirmed broken (`4xx/5xx`) in body or References | **Yes** |
| `⚠️ LINK-UNCHECKED` | External URL could not be reached due to transient network error or restricted access (`HTTP 401`, `403`, `429` — retained as `ACCESS_RESTRICTED`, distinct from confirmed `404` broken links, and fails closed in `--check-links`) | **Yes** |
| `⚠️ SOURCE-MISMATCH` | URL returns HTTP 200, but target page does not support the attributed claim, version, or feature | **Yes** |
| `⚠️ NEEDS-AUTHOR-CONFIRM` | Reconstructed first-person statement or uninspected secondary-AI private-record detail requiring author confirmation | **Yes** |
| `❌ UNVERIFIED` | Material factual, causal, or reproducibility claim lacks adequate evidence | **Yes** |
| `❌ CONTRADICTED` | Claim conflicts with primary documentation, supplied configuration, execution records, or an accompanying illustration | **Yes** |
| `❌ STALE-VERDICT` | Post or referenced illustration changed after the verification verdict was recorded | **Yes** |

#### Blocking rule

If **any** Section B row carries a blocking status (`⚠️` or `❌`), OR if **any** Section A Editorial Judgement dimension is `FAIL`, missing, or lacks reason/evidence, the review **must**:
1. Set `Evidence verdict: FAIL` (if Section B has blocking items) and/or `Editorial verdict: FAIL` (if Section A has blocking items)
2. Flag the factual blocking count at the top of Section B (`⚠️ VERIFICATION FAILURES: N blocking item(s)`) when `N > 0`
3. List the concrete corrective action for each blocking factual or editorial item
4. Return `Final recommendation: REVISE` and **not** approve the post for publication

A post may receive `Final recommendation: PUBLISH` only when **both** `Evidence verdict: PASS` (`0` Section B blockers) **and** `Editorial verdict: PASS` (`0` Section A blockers across all 6 dimensions).

### Technical Reproducibility Rules (for technical/how-to posts)

- Compare every published command, flag, file path, and configuration example against the implementation actually tested.
- Separate **historical tested configuration** (including exact limits, flags, and defaults) from **illustrative current-documentation examples**; explicitly label any unexecuted or simplified snippet as illustrative.
- Disclose material omissions (such as context limits, proxy bypasses, or CLI flags) rather than implying a simplified example reproduces the exact tested environment.
- Test safe, isolated commands/configs where feasible; never run consequential commands or mutate personal configuration merely to test an example.

### Independent Adversarial Review Rules

- Run substantive review in a **fresh review context** that does not contain the authoring agent's conclusions, prior verdicts, or desired outcome.
- Actively look for evidence capable of disproving the article's claims across: technical accuracy, unsupported causation, overgeneralisation, experimental protocol validity, personal attribution, vendor/OSS fairness, reproducibility, and contradictions across prose, code, tables, and illustrations (including SVG text, `<desc>`, `alt`, and captions).
- Explicitly check whether the article captured the most valuable engineering discoveries from the underlying evidence—unexpected successes, failure modes, practical workarounds, and changes in engineering practice—rather than burying them in footnotes or drifting beyond what the records support.
- Resolve reviewer disagreements strictly via primary evidence — never by deferring to an earlier AI verdict.

### Verification Tooling & QE Discipline

Changes to the editorial verification checker (`scripts/check-editorial-verification.py`), its regression suite (`tests/editorial-verification.py`), or this standard must satisfy these quality-engineering controls:

- **Test the verifier itself:** Maintain deterministic local-fixture regression tests in `tests/editorial-verification.py` executed automatically in CI (`Test Jekyll Build / build`) using synthetic fixtures only (never committing private assessments, personal evidence records, or local filesystem paths). Preserve independent external acceptance criteria unchanged when validating remediations.
- **Positive, negative, malformed, and omitted-input controls:** Cover valid `PUBLISH` (`AUTHORIZED_FOR_PUBLISH`), justified-`N/A` opinion essays, valid `REVISE` (`VALID_REVISE`, `publication_authorized: false`), omitted mandatory checks (`--require-publish` rejecting omitted `--manifest`, `--check-links`, or `--check-layout` with `INCOMPLETE_VERIFICATION`, and partial dev checks returning `PARTIAL_PASSED` / `NOT_AUTHORIZED_INCOMPLETE`), false-positive guards (blocking words inside verified prose, valid query/fragment diagram links, non-rendered links inside fenced code blocks, CommonMark 4-space indented code blocks, inline code spans, and HTML comments), and false-negative guards (ambiguous choices like `PUBLISH / HOLD`, mixed valid+unrecognised declarations, partial/negated Status cells, malformed/duplicate Section A rows, ancestor `opacity: 0`, missing Markdown inline diagram links).
- **Complete illustration revision integrity & mutation testing:** Verify SHA-256 manifest coverage across hero images, untitled/titled/angle-bracket/nested/reference-style Markdown images, HTML `<img>` elements, and separate full-size illustration link targets (`[![Chart](thumb.svg)](full.svg)`), confirming that post-verdict mutation, addition, or removal of any reviewed illustration triggers `STALE_VERDICT` (`publication_authorized: false`).
- **Source-to-rendered-HTML identity & fresh-build enforcement:** Always run `bundle exec jekyll build` before `--check-layout`. Verify not only timestamps and built-asset SHA-256 parity (`STALE_BUILD`), but also direct identity between the reviewed Markdown source and built HTML (title, hero image, inline local images, headings, external links, and non-code visible prose parity — `STALE_BUILD (HTML_SOURCE_MISMATCH)`), rejecting cross-article substitutions, stale earlier revisions, and swapped/missing diagrams while preserving diagram-free posts and legitimate Jekyll/Kramdown rendering.
- **Renderer-aligned link extraction:** Align external URL extraction with actual Jekyll/Kramdown navigable output (checking Markdown inline/titled/reference/nested-list links, autolinks, and single/multiline HTML anchors while ignoring fenced code blocks, CommonMark 4-space/tab indented code blocks, exact inline code spans, and single/multiline HTML comments).
- **Representative real-world coverage:** Validate checker behaviour against real published posts (including diagram-free posts and historical Markdown-diagram posts such as `_posts/2026-12-27-the-ai-wrote-a-useful-test.md`) without rewriting historical posts merely to manufacture a green result; report legitimate historical gaps separately.
- **Copy-and-paste command safety:** Documented shell commands must use literal example paths (e.g., `path/to/private-assessment.md`)—never unquoted angle-bracket placeholders (`<file>`) that shells interpret as file redirections.
- **Traceability and independent re-verification:** Map every review finding to a corrective code/doc change and permanent regression test, distinguish running tests from trustworthy publication authorization, and obtain fresh independent verification of material verifier changes.

### Section C — Revision Integrity Manifest

Bind every editorial verdict to exact SHA-256 hashes of the reviewed post and every referenced hero, inline, nested/reference-style, HTML `<img>`, and separate full-size illustration target (`image:` front matter plus body illustrations and linked full-size local illustration targets outside code blocks and HTML comments). Generate, build, and verify the manifest with:

```bash
python3 scripts/check-editorial-verification.py --init-manifest _posts/YYYY-MM-DD-slug.md
bundle exec jekyll build
python3 scripts/check-editorial-verification.py --manifest path/to/private-assessment.md _posts/YYYY-MM-DD-slug.md --check-links --check-layout --require-publish
```

**Post-verdict mutation rule:** Never issue `PUBLISH` and then apply material factual edits to the post or any illustration without invalidating the manifest and completing a fresh substantive review of the updated hashes.

#### `[Suggested rewrite]` convention

Wrap any reviewer-proposed wording with `[Suggested rewrite]` so AI-proposed prose is never mistaken for original author text.

## Validation

After creating or editing content, build the site first and then run all checks:

```bash
bash scripts/validate-posts.sh --all
bash scripts/validate-post-quality.sh --all
bundle exec jekyll build
python3 scripts/check-editorial-verification.py --manifest path/to/private-assessment.md _posts/YYYY-MM-DD-slug.md --check-links --check-layout --require-publish
```

Check that:
- Post appears in `_site/` with correct URL and zero private review artifacts enter `_site/`
- Hero and inline illustrations render cleanly on desktop and mobile viewports (`320px`, `390px`, `1280px`) against the freshly built `_site/`
- All external links resolve cleanly (confirmed `4xx/5xx` fail as `BROKEN_LINK`; restricted `401/403/429` fail closed as `LINK_UNCHECKED (ACCESS_RESTRICTED)`) and inline links match `## References`
- No Liquid template errors or front-matter YAML issues appear in build output

## Version History

- **2.5.0** (2027-01-01): Closed four independent PR #1456 Staff/QE findings — complete illustration manifest coverage for separate full-size link targets (`[![Chart](thumb.svg)](full.svg)`) and nested/shortcut reference images (`[![Chart][fig]](...)`); strict publication-authorization contract requiring completed `--manifest`, `--check-links`, and `--check-layout` under `--require-publish` (`INCOMPLETE_VERIFICATION` / `BLOCKED_INCOMPLETE`; partial runs return `PARTIAL_PASSED` / `NOT_AUTHORIZED_INCOMPLETE`); direct source-to-rendered-HTML identity verification (`STALE_BUILD (HTML_SOURCE_MISMATCH)`) catching cross-article substitution, stale revisions, and missing/swapped diagrams; Jekyll/Kramdown-aligned link extraction excluding CommonMark 4-space indented code blocks and single/multiline HTML comments; reconciled Section C command example and expanded QE verifier-testing standards
- **2.4.0** (2027-01-01): Hardened verification checker and workflow from PR #1456 audit — strict ambiguous/mixed verdict rejection, exact Status-cell matching restricted to the Status column, blocking `LINK_UNCHECKED` for HTTP `401/403/429`, Kramdown/HTML link & illustration extraction excluding fenced/inline code, ancestor-opacity & Markdown inline-diagram layout checks with query/fragment handling, `STALE_BUILD` guard, unambiguous `VALID_REVISE` vs `AUTHORIZED_FOR_PUBLISH` (`--require-publish`), copy-paste-safe commands (`jekyll build` before `--check-layout`), CI regression-suite integration, and explicit QE controls for testing the verifier itself
- **2.3.0** (2027-01-01): Added 6th Section A Editorial Judgement dimension (`Engineering discovery & practice coverage`) requiring empirical articles to surface unexpected successes, failure modes, practical workarounds, and changes in engineering practice without exceeding observed evidence (justified `N/A` for non-empirical essays)
- **2.2.0** (2026-12-31): Required real built-page horizontal overflow (`scrollWidth <= clientWidth` at `320px`, `390px`, `1280px`) and accessible full-size figure-link verification via `--check-layout` (never a substitute CSS fixture)
- **2.1.0** (2026-12-31): Added separate Evidence and Editorial judgement verdicts (making factual clearance alone insufficient for `PUBLISH`), 5-dimension proportionate Editorial Judgements table with justified `N/A` support and mobile diagram access rules, and strict unambiguous verdict parsing in `scripts/check-editorial-verification.py`
- **2.0.0** (2026-12-30): Added atomic claim-level verification taxonomy, source-integrity and HTTP/passage verification rules, first-hand engineering evidence policy, technical reproducibility rules, fresh-context adversarial review requirements, and SHA-256 revision-integrity manifest binding (`scripts/check-editorial-verification.py`)
- **1.2.0** (2026-04-26): Minor editorial standard updates
- **1.1.0** (2026-04-11): Added mandatory two-section editorial review format with Verification Report, blocking rule for unverified claims, and `[Suggested rewrite]` convention
- **1.0.0** (2026-04-04): Initial skill creation — editorial standards, blog post conventions, documentation guidelines
