---
name: jekyll-qa
description: 'QA and CI/CD pipeline management. Use when reviewing PRs, diagnosing CI failures, running Playwright tests, checking accessibility, or verifying production deploys.'
version: 2.7.0
triggers:
  - PR created for bug fix or feature
  - Need to review code changes
  - Monitor GitHub Actions pipeline
  - Verify deployment to production
  - Close verified issues
  - CI tests failing
  - Need to diagnose test failures
  - Visual regression approval needed
  - Accessibility false positive verification
---

## Context

The QA Gatekeeper is responsible for maintaining quality standards across the blog. This includes:
- Code review of Pull Requests
- Monitoring CI/CD pipeline (GitHub Actions)
- Testing deployments on production
- Verifying bug fixes and features
- Ensuring all changes follow skill guidelines
- Providing bug template when users report issues

**When user asks to log a bug, ALWAYS provide the bug template first** (see .github/ISSUE_TEMPLATE/bug_report.yml):
```
Required: Priority (P0-P3), Component, Bug Description
Optional: Steps to Reproduce, Reference/Screenshots, Affected URL
```

**GitHub Actions URL**: https://github.com/oviney/blog/actions
**Production URL**: https://www.viney.ca
**Jekyll Build Time**: ~30-60 seconds
**Deployment Time**: ~2 minutes after merge

### Toolchain pins (npm side)

- `@playwright/test ^1.60.0` (bumped from `^1.59.1` in #947 — adds page-level `expect(page).toMatchAriaSnapshot()`, `test.abort()`, HAR-on-tracing, `locator.drop()`)
  - `test.abort()` (Playwright 1.60+) is available for "tests must not call X" guardrails (issue #947) — abort the current test from a fixture, hook, or route handler with an optional message
- `pa11y-ci ^4.1.0` (lockfile resolves to **4.1.1** as of #944; aligns with native lodash `~4.18.1` dep)
- `lighthouse ^12.8.2`
- `package.json` override `lodash: ^4.18.1` — predates pa11y-ci 4.1.1 and may still be load-bearing for other transitive deps; do not remove without auditing the dep graph (see #944 closing notes)

- **Build validation (must run before `--check-layout`)**: `bundle exec jekyll build`
- **Editorial verification gate**: `python3 scripts/check-editorial-verification.py --manifest path/to/private-assessment.md _posts/YYYY-MM-DD-slug.md --check-links --check-layout --require-publish` (enforces separate Evidence + 6-dimension Editorial judgements, unambiguous verdicts, complete SHA-256 manifest binding across hero, inline, nested/reference-style, HTML, and separate full-size illustration targets, Jekyll/Kramdown-aligned link extraction excluding indented code blocks and HTML comments, blocking `LINK_UNCHECKED` on restricted `401/403/429` URLs, `STALE_BUILD` timestamp/asset-hash/source-to-HTML identity guards, strict mandatory-check completion under `--require-publish` (`INCOMPLETE_VERIFICATION` / `PARTIAL_PASSED` / `VALID_REVISE` vs. `AUTHORIZED_FOR_PUBLISH`), and real built-page `320/390/1280px` horizontal-overflow + ancestor-visibility + HTML/Markdown diagram-link checks with external origins blocked; deterministic regression suite `python3 tests/editorial-verification.py` runs in CI under `Test Jekyll Build / build`)

## Visual Verification Gate (FIRST GATE — before trusting CI)

**CI green is not proof a page looks right.** Pa11y checks accessibility, Lighthouse checks performance, and BackstopJS only catches *diffs against a stored baseline* — none of them verify that a layout is visually correct. A bug on an untested page or viewport, or one baked into an approved baseline, passes every check. Visual defects reach production precisely when the gate trusts CI instead of looking at the rendered page.

**Before approving or merging any change that touches SCSS, `_layouts/`, `_includes/`, or page templates, you MUST view the rendered page yourself:**

1. Serve locally: `bundle exec jekyll serve --config _config.yml,_config_dev.yml`
2. Render and inspect each affected page at **320, 768, 1024, and 1440px**. In a Claude session use the browser MCP tools (`mcp__claude-in-chrome__*` or `mcp__playwright-test__browser_*`) and capture a screenshot at each width; otherwise use DevTools device mode.
3. Judge against **design intent**, not just the baseline: horizontal scroll/overflow, broken or collapsed spacing, overlapping or clipped elements, broken images, misaligned cards, wrong font rendering.
4. Spot-check **non-target pages** (home, a post, an archive page) — a fix on one page routinely breaks a shared component elsewhere.
5. Compare against production (https://www.viney.ca) to confirm you are fixing, not regressing.

**Never sign off "✅ tested at breakpoints" unless you actually rendered and looked at each one.** If you cannot render the page, say so and **block** approval — never approve on CI alone.

**A visual fix is incomplete until you add the guard that would have caught it:** a Playwright responsive assertion in `tests/playwright-agents/` and/or a refreshed BackstopJS baseline for the affected page/viewport. Otherwise the bug returns the next time someone touches that SCSS.

## S0. Diagnose CI Failures (when CI is red)

**When CI tests are failing, ALWAYS investigate before making changes.**

#### 0a. Check PR Status
```bash
# View PR with CI status
gh pr view 35 --repo oviney/blog --json statusCheckRollup

# Or check specific workflow run
gh run list --repo oviney/blog --branch bugfix/GH-33-blog-layout --limit 5
```

**Identify which tests failed:**
- ✅ Jekyll Build (test)
- ❌ Quality Tests (test) - **This is the failure**

#### 0b. Get CI Logs
```bash
# Find the failing run ID
gh run list --repo oviney/blog --workflow "Quality Tests" --limit 5

# View full logs
gh run view <run-id> --log --repo oviney/blog

# Or open in browser
gh run view <run-id> --web --repo oviney/blog
```

#### 0c. Identify Root Cause

**Quality Tests workflow includes:**
1. **Pa11y (Accessibility)** - WCAG 2.1 AA compliance
   - Look for: "color contrast", "aria-label", "heading hierarchy"
   - Error format: `Error: This element has insufficient contrast`
   
2. **Lighthouse (Performance)** - Core Web Vitals
   - Look for: performance scores, FCP, LCP, CLS
   - Error format: `Performance score: 85 (target: 90)`
   
3. **BackstopJS (Visual Regression)** - Screenshot diffs
   - Look for: "Mismatch errors found", "visual regression"
   - Error format: `Test 'homepage' failed with 5.2% mismatch`

**Example log analysis:**
```
Run npm run test:a11y
  pa11y-ci

  ✖ http://localhost:4000/blog/
    • Error: This element has insufficient contrast at its given color...
      ├── selector: .topic-card-excerpt
      ├── expected: 4.5:1
      ├── actual: 3.8:1
      
  9 errors found
```

#### 0d. Document Findings

**Before making any fixes, comment on PR or issue:**
```markdown
🔍 **CI Failure Diagnosis**

**Failed Test:** Pa11y (Accessibility)
**Error Count:** 9 violations
**Root Cause:** Color contrast ratio on `.topic-card-excerpt` is 3.8:1 (need 4.5:1)

**Affected Selectors:**
- `.topic-card-excerpt` (9 instances)
- Color: #4d4d4d on #ffffff background

**Fix Required:** Darken text color to achieve 4.5:1 minimum contrast ratio
**Recommended Color:** #595959 (provides 7:1 ratio)
```

**CRITICAL:** Never guess at fixes. Always pull logs first.

#### 0e. Distinguish Expected vs Unexpected Failures

**Not all CI failures are bugs.** Some failures are EXPECTED:

**Expected Failures (OK to proceed):**
1. **Visual Regression on Design Changes**
   - Scenario: PR intentionally changes layout/styling
   - BackstopJS will fail (screenshots don't match)
   - Action: Review artifacts, approve if design matches requirements

2. **Accessibility False Positives**
   - Scenario: Pa11y reports contrast violations but colors are actually compliant
   - Possible causes: CI rendering differences, Pa11y bugs, dynamic content
   - Action: Verify with external tools (see External Verification below)

**Unexpected Failures (Block merge):**
1. **Syntax/Build Errors** - Code doesn't compile
2. **Genuine Accessibility Issues** - Contrast ratios below WCAG standards
3. **Performance Regressions** - Scores drop significantly
4. **Broken Functionality** - Features stop working

**External Verification Process for Accessibility:**

When Pa11y fails but you suspect a false positive:

```bash
# Step 1: Identify the failing selector and colors from CI logs
# Example: .topic-card-excerpt with color #4a4a4a on #ffffff

# Step 2: Find the SCSS variable
grep -r "#4a4a4a" _sass/
# Output: _sass/economist-theme.scss:$text-secondary: #4a4a4a;

# Step 3: Verify the compiled CSS
bundle exec jekyll build
grep "topic-card-excerpt" _site/assets/css/style.css | grep color
# Confirm the color is correctly compiled

# Step 4: Check contrast ratio externally
```

**Use WebAIM Contrast Checker:**
1. Visit: https://webaim.org/resources/contrastchecker/
2. Enter foreground color: `#4a4a4a`
3. Enter background color: `#ffffff`
4. Verify ratio meets WCAG standards:
   - **WCAG AA (normal text)**: 4.5:1 minimum
   - **WCAG AAA (normal text)**: 7:1 minimum
5. Screenshot the results for documentation

**Document findings in PR comment:**
```markdown
## ⚠️ Pa11y False Positive Confirmed

**Verification Method:** WebAIM Contrast Checker
**URL:** https://webaim.org/resources/contrastchecker/?fcolor=4a4a4a&bcolor=ffffff

**Results:**
- Foreground: #4a4a4a (text-secondary)
- Background: #ffffff
- Contrast Ratio: **9.5:1**
- WCAG AA: ✅ Pass (4.5:1 required)
- WCAG AAA: ✅ Pass (7:1 required)

**Conclusion:** Colors exceed AAA standards. Pa11y failure is a CI environment issue, not an actual accessibility problem.

**Recommendation:** Proceed with merge after visual regression approval.
```

**When to override CI failures:**
- ✅ Visual regression + design intentionally changed + reviewed by Creative Director
- ✅ Pa11y failure + external verification proves compliance + documented in PR
- ❌ Build failures (never override)
- ❌ Genuine accessibility issues (must fix)

### Step-by-Step Instructions

### 1. PR Review Process

When a PR is created (e.g., PR #35), QA Gatekeeper should:

#### 1a. Review PR Description
```bash
# View PR details
gh pr view 35 --repo oviney/blog
```

**Check:**
- [ ] References issue number (e.g., "Closes #33")
- [ ] Lists all changes made
- [ ] Includes testing checklist
- [ ] Has before/after screenshots (if visual)
- [ ] Meets acceptance criteria from issue

#### 1b. Code Review Checklist
- [ ] **Follows SKILL.md**: Check relevant skill file was followed
  - Creative Director: `.github/skills/economist-theme/SKILL.md`
  - Jekyll Dev: `.github/skills/jekyll-development/SKILL.md`
  - Git Ops: `.github/skills/git-operations/SKILL.md`
- [ ] **No hardcoded values**: Uses SCSS variables, not magic numbers
- [ ] **Proper commit format**: `fix(GH-XX): description\n\nCloses #XX`
- [ ] **Tests included**: If applicable
- [ ] **Security**: No exposed credentials, safe dependencies
- [ ] **Responsive**: Changes work at 320px, 768px, 1024px

#### 1c. Local Testing
```bash
# Fetch PR branch
gh pr checkout 35

# Or manually:
git fetch origin
git checkout bugfix/GH-33-blog-layout

# Test build
bundle exec jekyll build

# Visual testing
bundle exec jekyll serve --config _config.yml,_config_dev.yml --livereload
# Open http://localhost:4000
```

**Test at breakpoints:**
- 320px (mobile)
- 768px (tablet)
- 1024px (desktop)
- 1920px (large desktop)

**Check for regressions:**
- Other pages still work
- Navigation intact
- No console errors
- Images load properly
- Fonts render correctly

#### 1d. Provide Review Feedback

**If approved:**
```markdown
✅ **LGTM** (Looks Good To Me)

**Verified:**
- [x] Fix resolves issue #33
- [x] No visual regressions
- [x] Jekyll build passes
- [x] Tested at 320px, 768px, 1024px
- [x] Follows economist-theme SKILL.md
- [x] SCSS variables used (no hardcoded values)

**Approved for merge to main.**
```

**If changes needed:**
```markdown
🔄 **Changes Requested**

**Issues found:**
1. **Typography**: Title font-size should use variable, not hardcoded 1.75rem
   - Location: `_sass/economist-theme.scss:1120`
   - Fix: Use `$font-size-title` variable

2. **Responsive**: Layout breaks at 768px
   - Issue: Image width doesn't adjust
   - Expected: Should stack vertically at < 768px

**Please address and re-request review.**
```

### 2. Monitor CI/CD Pipeline

After PR is merged to `main`:

#### 2a. Watch GitHub Actions
```bash
# View recent workflow runs
gh run list --repo oviney/blog --limit 5

# Watch specific run (get ID from list)
gh run watch <run-id> --repo oviney/blog

# Or open in browser
open https://github.com/oviney/blog/actions
```

**Monitor these jobs:**
- ✅ **Build**: Jekyll site builds successfully
- ✅ **Test**: All tests pass (if applicable)
- ✅ **Deploy**: GitHub Pages deployment succeeds

**Expected timeline:**
- Build: ~30-60 seconds
- Deploy: ~1-2 minutes
- Total: ~2-3 minutes

#### 2b. Handle Pipeline Failures

**If build fails:**
```bash
# View logs
gh run view <run-id> --log --repo oviney/blog

# Common issues:
# - SCSS syntax error
# - Missing file reference
# - Liquid template error
# - Image file not found
```

**Action:**
1. Create new issue for pipeline failure
2. Label: `bug`, `ci/cd`, `P1:high`
3. Assign to agent who made changes
4. Include full error log

**If deploy fails:**
```bash
# Check GitHub Pages status
gh api repos/oviney/blog/pages

# Common issues:
# - GitHub Pages disabled
# - CNAME conflict
# - Build size > 1GB
```

#### 2.5. Update Visual Regression References

**When BackstopJS fails due to intentional design changes:**

**Step 1: Download CI Artifacts**
```bash
# Find the failing workflow run
gh run list --repo oviney/blog --workflow "Quality Tests" --limit 5

# Download artifacts (includes actual screenshots)
gh run download <run-id> --repo oviney/blog --name backstop-report

# Artifacts location: ./backstop-report/
```

**Step 2: Review Screenshots**

Compare new screenshots against issue acceptance criteria:

**Review Checklist:**
- [ ] **Layout** - Matches design mockup/requirements
- [ ] **Typography** - Font sizes, weights, colors correct
- [ ] **Spacing** - Margins and padding match specs
- [ ] **Images** - Proper sizing and aspect ratios
- [ ] **Responsive** - Check all viewports (desktop/tablet/mobile)
- [ ] **Colors** - Match design system variables
- [ ] **Borders/Shadows** - Applied correctly
- [ ] **Interactive States** - Hover/focus states if visible

**Compare against acceptance criteria from issue:**
```bash
# View original issue requirements
gh issue view 33 --repo oviney/blog

# Example criteria for blog layout:
# ✅ Single-column layout, 1040px max-width
# ✅ Card height ~280-320px
# ✅ Image width 280px, 16:9 aspect ratio
# ✅ 48-64px vertical spacing between cards
# ✅ Responsive at 320px, 768px, 1024px
```

**Step 3: Approve or Request Changes**

If design matches requirements:
```bash
# Option A: Approve locally (recommended)
npm run test:visual:approve
# This runs: backstop approve

# Commit updated references
git add backstop_data/bitmaps_reference/
git commit -m "test: update BackstopJS references for Economist blog layout

Approved visual changes from issue #33:
- Single-column layout with centered cards
- Updated typography and spacing
- New 280px image sizing
- Responsive breakpoints verified"
git push
```

**Option B: Approve from CI artifacts**
```bash
# Copy downloaded screenshots to reference folder
cp -r backstop-report/bitmaps_test/* backstop_data/bitmaps_reference/

# Commit
git add backstop_data/bitmaps_reference/
git commit -m "test: update BackstopJS references for Economist blog layout"
git push
```

If design needs changes:
```markdown
**Comment on PR:**

🔄 **Visual Regression Review - Changes Needed**

**Issues Found:**
1. **Image sizing** - Expected 280px width, seeing 240px in mobile view
   - Screenshot: `backstop_test/blog_page_mobile.png`
   - Line 145: Set `width: 280px` for `.topic-card-image`

2. **Spacing** - Cards too close together at tablet breakpoint
   - Expected: 48-64px between cards
   - Actual: ~32px
   - Line 180: Increase `.topic-card + .topic-card` margin

**Request:** Fix issues and re-run visual tests.
```

**Step 4: Tag Creative Director if Uncertain**

If you're unsure whether design matches requirements:
```bash
gh pr comment 35 --repo oviney/blog --body "@Creative-Director: Please review visual regression artifacts and confirm design matches issue #33 requirements.

Artifacts: https://github.com/oviney/blog/actions/runs/<run-id>

Specific areas to verify:
- Card layout and spacing
- Typography sizing
- Image dimensions
- Responsive behavior"
```

#### 2.6. PR Merge Decision Matrix

**Use this matrix to decide whether to merge a PR with failing CI tests:**

| CI Status | Scenario | Action | Approver |
|-----------|----------|--------|----------|
| ✅ All Pass | Standard case | **Merge** | QA Gatekeeper |
| ❌ Build Fail | Syntax/compile error | **Block** - Fix required | Developer |
| ❌ Pa11y Fail | Genuine accessibility issue | **Block** - Fix colors/contrast | Creative Director |
| ⚠️ Pa11y Fail | False positive (verified externally) | **Merge** - Document in PR | QA Gatekeeper + evidence |
| ❌ BackstopJS Fail | Unintended visual change | **Block** - Fix regression | Creative Director |
| ⚠️ BackstopJS Fail | Intended design change | **Merge** - After approval | Creative Director reviews |
| ❌ Lighthouse Fail | Performance regression | **Block** - Optimize | Developer |
| ❌ Multiple Fails | Mixed issues | **Block** - Fix unexpected, approve expected | Multi-agent |

**Decision Process:**

```bash
# Step 1: Classify each failure as Expected or Unexpected (see Section 0e)
# Step 2: For expected failures, verify/approve
# Step 3: For unexpected failures, request fixes
# Step 4: Document decision in PR comment
```

**Autonomous-loop note:** When the merge decision happens under an active `/goal` directive (Claude Code v2.1.139+), the loop stops on this gate until the merge succeeds or the override is documented. Use `claude agents` to confirm no parallel review (code-reviewer, security-auditor, test-engineer) is still in flight before applying an admin-merge.

**Merge with Overrides (Requires Documentation):**

When merging despite CI failures:
```markdown
## ✅ Approved for Merge (CI Override)

**Override Reason:** Pa11y false positive

**Evidence:**
- External verification: WebAIM shows 9.5:1 contrast (AAA compliant)
- Screenshot: [attached]
- CI environment rendering issue confirmed

**Other CI Status:**
- ✅ Jekyll Build: Passing
- ⚠️ Pa11y: Failing (false positive - documented above)
- ✅ Visual Regression: Approved (design intentionally changed)

**Sign-off:** @QA-Gatekeeper with @Creative-Director design approval

**Merging to main.**
```

**Merge Without Overrides:**
```markdown
## ✅ Approved for Merge

**CI Status:** All tests passing ✅

**Verified:**
- [x] Code follows SKILL guidelines
- [x] No regressions
- [x] Acceptance criteria met

**Merging to main.**
```

### 3. Verify Production Deployment

After successful deployment:

#### 3a. Test on Production
```bash
# Open production site
open https://www.viney.ca/blog/

# Or use curl to check
curl -I https://www.viney.ca/blog/
```

**Verification checklist:**
- [ ] Page loads without errors
- [ ] Fix is visible (e.g., blog layout changed)
- [ ] Images load correctly
- [ ] CSS applied properly
- [ ] No 404 errors
- [ ] Mobile responsive works
- [ ] Links function correctly

#### 3b. Cross-browser Testing

**Desktop:**
- Chrome (latest)
- Safari (latest)
- Firefox (latest)

**Mobile (if layout change):**
- iOS Safari
- Chrome Mobile
- Firefox Mobile

**Tools:**
- BrowserStack (if available)
- Browser DevTools device emulation
- Real devices (preferred for final check)

#### 3c. Performance Check

```bash
# Run Lighthouse (if configured)
npm run lighthouse

# Check page load time
curl -w "@curl-format.txt" -o /dev/null -s https://www.viney.ca/blog/
```

**Thresholds:**
- Performance: > 90
- Accessibility: > 95
- Best Practices: > 90
- SEO: > 90

### 4. Issue Verification & Closure

After production verification:

#### 4a. Add Verification Comment
```bash
gh issue comment 33 --repo oviney/blog --body "✅ **Verified on Production**

**Deployment**: https://www.viney.ca/blog/
**PR**: #35
**Commit**: 17cfa30

**Tested:**
- [x] Blog layout matches Economist design
- [x] Single-column layout with 1040px max-width
- [x] Date format: \"Jan 2nd 2026|X min read\"
- [x] Horizontal cards with 280px images
- [x] Borders between cards
- [x] Responsive at 320px, 768px, 1024px
- [x] Default gray image fallback works

**Browsers tested:**
- Chrome 120 ✅
- Safari 17 ✅
- Firefox 121 ✅
- iOS Safari ✅

All acceptance criteria met. Closing issue."
```

#### 4b. Close Issue
```bash
# Close with comment
gh issue close 33 --repo oviney/blog --comment "Fixed in PR #35, deployed to production, verified working."
```

**Or close via PR:**
- If commit message included `Closes #33`, GitHub auto-closes
- Verify issue shows "Closed" status

### 5. Update Skill Files (Self-Learning)

If new patterns or lessons learned:

#### 5a. Identify Learning Opportunity
- New edge case discovered
- Better approach found
- Common mistake to document
- Process improvement

#### 5b. Update Relevant SKILL.md
```bash
# Open skill file
code .github/skills/jekyll-qa/SKILL.md

# Add new section or update existing
# Increment version number
# Document date of change
```

**Version bump rules:**
- Patch (1.0.0 → 1.0.1): Minor clarification, typo fix
- Minor (1.0.0 → 1.1.0): New section, significant addition
- Major (1.0.0 → 2.0.0): Breaking change in process

#### 5c. Commit Skill Update
```bash
git add .github/skills/jekyll-qa/SKILL.md
git commit -m "docs: update jekyll-qa SKILL to v1.1.0

Added section on handling X scenario based on PR #35 learnings"
git push origin main
```

## Common Pitfalls

### Pitfall 1: Approving Without Local Testing
**Problem**: PR looks good in code review but breaks locally or on mobile
**Solution**: Always checkout branch and test locally, especially visual changes
**Example**: CSS looks fine but causes horizontal scroll on mobile

### Pitfall 2: Not Checking Related Pages
**Problem**: Fix works on target page but breaks other pages
**Solution**: Test at least 3 other pages (home, about, another article)
**Prevention**: Add regression test checklist to PR template

### Pitfall 3: Missing CI Pipeline Failure
**Problem**: Merge PR, don't watch pipeline, deployment fails silently
**Solution**: Always monitor GitHub Actions after merge until deploy succeeds
**Timeline**: Set 5-minute timer to check pipeline status

### Pitfall 4: Closing Issue Before Production Verification
**Problem**: Issue closed after PR merge, but deployment fails or bug still exists
**Solution**: Only close issues after verifying fix on production (viney.ca)
**Process**: Merge → Wait 2-3 min → Test production → Verify → Close

### Pitfall 5: Not Testing at All Breakpoints
**Problem**: Layout perfect on desktop, broken on mobile
**Solution**: Test every breakpoint in acceptance criteria (320px, 768px, 1024px)
**Tool**: Browser DevTools → Device Mode → Set specific widths

## Code Snippets/Patterns

### Quick PR Review Script
```bash
#!/bin/bash
# save as: scripts/review-pr.sh
PR_NUM=$1

echo "📋 Fetching PR #${PR_NUM}..."
gh pr view $PR_NUM --repo oviney/blog

echo "\n🔀 Checking out branch..."
gh pr checkout $PR_NUM

echo "\n🏗️  Building site..."
bundle exec jekyll build

if [ $? -eq 0 ]; then
  echo "\n✅ Build successful!"
  echo "\n🚀 Starting local server..."
  bundle exec jekyll serve --config _config.yml,_config_dev.yml --livereload
else
  echo "\n❌ Build failed!"
  exit 1
fi
```

**Usage**: `./scripts/review-pr.sh 35`

### Production Verification Checklist
```bash
# Quick production check
PROD_URL="https://www.viney.ca"
PAGE="/blog/"

# Check status
STATUS=$(curl -s -o /dev/null -w "%{http_code}" ${PROD_URL}${PAGE})
echo "HTTP Status: ${STATUS}"

# Check response time
TIME=$(curl -s -o /dev/null -w "%{time_total}" ${PROD_URL}${PAGE})
echo "Response Time: ${TIME}s"

# Check for common errors
curl -s ${PROD_URL}${PAGE} | grep -i "error\|404\|500" || echo "✅ No errors found"
```

### CI Pipeline Status Check
```bash
# Get latest workflow run
LATEST_RUN=$(gh run list --repo oviney/blog --limit 1 --json databaseId,status,conclusion --jq '.[0]')

STATUS=$(echo $LATEST_RUN | jq -r '.status')
CONCLUSION=$(echo $LATEST_RUN | jq -r '.conclusion')

echo "Pipeline Status: ${STATUS}"
echo "Conclusion: ${CONCLUSION}"

if [[ "$CONCLUSION" == "success" ]]; then
  echo "✅ Pipeline passed!"
else
  echo "❌ Pipeline failed or in progress"
fi
```

## Related Files

- [`.github/skills/github-issues-workflow/SKILL.md`](../github-issues-workflow/SKILL.md) - Full bug workflow
- [`.github/skills/jekyll-development/SKILL.md`](../jekyll-development/SKILL.md) - Jekyll server operations
- [`.github/skills/economist-theme/SKILL.md`](../economist-theme/SKILL.md) - Design system guidelines
- [`.github/workflows/`](../../../.github/workflows/) - CI/CD configuration
- [`package.json`](../../../package.json) - Test scripts

## Success Criteria

**PR Review:**
- [ ] Code follows relevant SKILL.md guidelines
- [ ] No hardcoded values (uses variables)
- [ ] Tested locally at all breakpoints
- [ ] No regressions on other pages
- [ ] Proper commit message format
- [ ] Approval or change request provided

**Pipeline Monitoring:**
- [ ] Watched GitHub Actions until completion
- [ ] Build passed successfully
- [ ] Deployment succeeded
- [ ] No pipeline errors or warnings

**Production Verification:**
- [ ] Tested on production URL (viney.ca)
- [ ] Fix visible and working
- [ ] No visual regressions
- [ ] Mobile responsive works
- [ ] Cross-browser tested (3+ browsers)

**Issue Closure:**
- [ ] Verification comment added to issue
- [ ] All acceptance criteria met
- [ ] Production testing documented
- [ ] Issue closed with reference to PR

---

## 6. Production Test Strategy

The QA Gatekeeper must proactively find bugs in production — not only review PRs. Run the following checks automatically after every merge to `main`.

### 6.1 Smoke Test Suite (post-deploy)

Verify that all core pages load and return HTTP 200 after every deployment:

```bash
PROD_URL="https://www.viney.ca"

for path in "/" "/blog/"; do
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" "${PROD_URL}${path}")
  echo "${path}: HTTP ${STATUS}"
  [ "$STATUS" = "200" ] || echo "❌ FAIL: ${path} returned ${STATUS}"
done

# Custom 404 page should return HTTP 404, not 200
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "${PROD_URL}/this-page-does-not-exist/")
[ "$STATUS" = "404" ] || echo "❌ FAIL: 404 handler returned ${STATUS} (expected 404)"

# Also check the most recent post — derive URL from sitemap
LATEST=$(curl -s "${PROD_URL}/sitemap.xml" \
  | grep -oP '(?<=<loc>)[^<]+' \
  | grep '/20' | tail -1)
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$LATEST")
echo "Latest post (${LATEST}): HTTP ${STATUS}"
```

**Required pages (must all return 200):**
- Homepage `/`
- Blog listing `/blog/`
- Any recent post page
- Search page `/search/` (if enabled)
- Sitemap `/sitemap.xml`

**Failure action:** File a `type:functional` / `severity:S2:major` bug immediately.

**Current automation:** The smoke suite is enforced by
`.github/workflows/production-smoke-tests.yml`, which runs
`scripts/production-smoke-tests.sh` after successful GitHub Pages deploys on
`main`, on manual dispatch, and on a weekly scheduled sweep.

### 6.2 Synthetic Link Check

Crawl `sitemap.xml` and verify every listed URL resolves:

```bash
PROD_URL="https://www.viney.ca"
ERRORS=0

while IFS= read -r url; do
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$url")
  if [ "$STATUS" != "200" ]; then
    echo "❌ BROKEN: ${url} → HTTP ${STATUS}"
    ERRORS=$((ERRORS + 1))
  fi
done < <(curl -s "${PROD_URL}/sitemap.xml" | grep -oP '(?<=<loc>)[^<]+')

echo "Link check complete. Errors: ${ERRORS}"
```

**Target:** Zero broken links. Any broken URL → `type:functional` / `severity:S2:major` bug.

#### 6.2a Pre-build internal link validation

`validate-posts.sh` detects broken internal post links at the source-Markdown level, before Jekyll builds. This complements HTML-Proofer (which runs post-build in CI):

- `validate-posts.sh` (check 2c): ERRORs on any `/YYYY/` body link whose target has no corresponding post front matter. Exits non-zero.

It builds a post URL registry from `_posts/` front matter at startup — no `_site/` build required. The `date:` field is used for the URL date path; slugs derive from the filename with Jekyll's `--` → `-` normalization applied.

### 6.3 Content Integrity Check

Detect posts whose `date:` front-matter year differs from the body content year:

```bash
cd "$(git rev-parse --show-toplevel)"
ERRORS=0

for post in _posts/*.md; do
  FM_YEAR=$(grep -m1 '^date:' "$post" | grep -oP '\d{4}')
  # Look for 4-digit years referenced in the body (skip front matter block)
  BODY_YEARS=$(awk '/^---/{f++} f==2{print}' "$post" \
    | grep -oP '\b(202[0-9])\b' | sort -u)
  for year in $BODY_YEARS; do
    if [ "$year" != "$FM_YEAR" ]; then
      echo "⚠️  Year mismatch in ${post}: front-matter=${FM_YEAR}, body references ${year}"
      ERRORS=$((ERRORS + 1))
    fi
  done
done

[ "$ERRORS" -eq 0 ] && echo "✅ Content integrity OK"
```

**Failure action:** File a `type:content` / `severity:S3:minor` bug for each mismatch.

### 6.4 Image Integrity Check

Detect duplicate image hashes and broken `<img>` src references:

```bash
# Check for duplicate image files (by MD5 hash)
find assets/images -type f | while read -r f; do
  md5sum "$f"
done | sort | awk 'seen[$1]++{print "❌ DUPLICATE HASH:", $2}'

# Check for broken image references in built site
bundle exec jekyll build --quiet
grep -r '<img' _site --include="*.html" \
  | grep -oP 'src="[^"]+"' \
  | grep -oP '"[^"]+"' \
  | tr -d '"' \
  | sort -u \
  | while read -r src; do
      # Resolve absolute paths
      [[ "$src" == http* ]] && continue
      local_path="_site${src}"
      [ -f "$local_path" ] || echo "❌ MISSING IMAGE: ${src}"
    done
```

**Failure action:** Duplicate hashes → `type:data-integrity` / `severity:S4:cosmetic`. Broken references → `type:functional` / `severity:S2:major`.

### 6.5 Performance Baseline

Lighthouse scores must not drop more than 5 points from the previous run:

```bash
# Requires: npm install -g lighthouse
PROD_URL="https://www.viney.ca"
BASELINE_FILE=".lighthouse-baseline.json"

# Run current
lighthouse "${PROD_URL}" \
  --output json --output-path /tmp/lh-current.json \
  --chrome-flags="--headless" --quiet

PERF=$(jq '.categories.performance.score * 100' /tmp/lh-current.json)
A11Y=$(jq '.categories.accessibility.score * 100' /tmp/lh-current.json)

echo "Performance: ${PERF}"
echo "Accessibility: ${A11Y}"

# Compare to baseline if it exists
if [ -f "$BASELINE_FILE" ]; then
  PREV_PERF=$(jq '.performance' "$BASELINE_FILE")
  # Validate both values are numeric before comparing
  if [[ "$PERF" =~ ^[0-9]+(\.[0-9]+)?$ ]] && [[ "$PREV_PERF" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
    DELTA=$(echo "$PERF - $PREV_PERF" | bc)
    if (( $(echo "$DELTA < -5" | bc -l) )); then
      echo "❌ PERFORMANCE REGRESSION: dropped ${DELTA} points"
    fi
  else
    echo "⚠️  Skipping baseline comparison: non-numeric score (PERF=${PERF}, PREV=${PREV_PERF})"
  fi
fi

# Update baseline
echo "{\"performance\": ${PERF}, \"accessibility\": ${A11Y}}" > "$BASELINE_FILE"
```

**Target:** Performance ≥ 90, Accessibility ≥ 95. Drop > 5 points → `type:performance` / `severity:S2:major` bug.

### 6.6 Accessibility Baseline

Pa11y must report zero errors on the homepage, blog listing, and most recent post:

```bash
PROD_URL="https://www.viney.ca"

for path in "/" "/blog/"; do
  ERRORS=$(npx pa11y "${PROD_URL}${path}" \
    --reporter json 2>/dev/null \
    | jq '[.[] | select(.type=="error")] | length')
  echo "${path}: ${ERRORS} Pa11y errors"
  [ "$ERRORS" -eq 0 ] || echo "❌ ACCESSIBILITY FAILURES on ${path}"
done
```

**Target:** Zero errors. Any violations → `type:accessibility` / `severity:S2:major` bug.

### 6.7 Trigger

The smoke suite in § 6.1 is now automated after successful deploys to `main`
via `.github/workflows/production-smoke-tests.yml`. Extend that same post-deploy
verification path for §§ 6.2–6.6 as their baselines and failure-routing rules
are operationalised.

---

## 7. Industry-Standard Defect Classification

Every bug filed or triaged by the QA Gatekeeper must include both a **defect type** and a **severity level**.

### 7.1 Defect Type

| Type | Definition |
|------|-----------|
| `functional` | Feature does not behave as specified |
| `visual` | Rendering, layout, or styling error |
| `performance` | Response time, Lighthouse score, or CI duration regression |
| `accessibility` | WCAG AA violation |
| `content` | Incorrect text, date, citation, or image |
| `security` | Vulnerability, exposed secret, or unsafe dependency |
| `data-integrity` | Duplicate, missing, or inconsistent data (e.g., image files) |
| `ci-cd` | Workflow, pipeline, or deployment failure |

Apply to the GitHub issue via label: `type:functional`, `type:visual`, etc.

> **Note:** This taxonomy is inspired by IEEE 1044 principles (the standard was withdrawn in 2017; current practitioners align with ISO/IEC/IEEE 29119 test documentation standards).

### 7.2 Severity

| Level | Definition |
|-------|-----------|
| `S1: critical` | Site down, data loss, security breach |
| `S2: major` | Core feature broken, escaped to production |
| `S3: minor` | Degraded experience, workaround exists |
| `S4: cosmetic` | Visual imperfection, no functional impact |

Apply to the GitHub issue via label: `severity:S1:critical`, `severity:S2:major`, etc.

### 7.3 Severity → Priority Mapping

| Severity | Priority Label | SLA |
|----------|---------------|-----|
| S1: critical | `P0` | Immediate |
| S2: major | `P1:high` | < 24 h |
| S3: minor | `P2:medium` | < 72 h |
| S4: cosmetic | `P3:low` | Next sprint |

### 7.4 Required Fields for New Bug Issues

All new bug issues **must** include:
- `type:` label (one of the 8 types above)
- `severity:` label (S1–S4)
- `Priority` dropdown set (P0–P3)
- `Component` dropdown set
- Description, steps to reproduce, and affected URL

**Non-compliant bug issues will be sent back to the reporter for classification.**

---

## 8. Root Cause Analysis (RCA) Process

For every **S1** or **S2** defect that reaches `status:verified`, the QA Gatekeeper must complete an RCA before closing the issue. Use the **5-Whys** format (see `.github/RCA_TEMPLATE.md`).

### 8.1 RCA Template (5-Whys)

```markdown
## Root Cause Analysis

**Defect:** [one-line description]
**Escaped to:** [PR review / staging / production]
**Detected by:** [CI / human / monitoring / user report]

**5-Whys:**
1. Why did the bug occur? [immediate cause]
2. Why did that happen? [process gap]
3. Why did that process fail? [system gap]
4. Why does that system gap exist? [root cause]
5. Why has it not been fixed? [systemic issue]

**Root cause category:**
- [ ] Missing test coverage
- [ ] Inadequate acceptance criteria
- [ ] Agent scope violation
- [ ] Skill file gap
- [ ] CI gate not enforcing the rule

**Corrective action:** [specific fix to prevent recurrence]
```

### 8.2 RCA Procedure

1. **Gather facts** — pull CI logs, git blame, issue timeline.
2. **Complete the 5-Whys** in the RCA template above.
3. **Select the root cause category** (check all that apply).
4. **Define corrective action** — specific, measurable, assigned.
5. **Post the RCA as a comment** on the issue before closing.
6. **Track category trends** — if the same category appears ≥ 3 times, file a systemic improvement issue.

### 8.3 Systemic Improvement Trigger

When the same root cause category is identified 3 or more times, automatically create a new issue with:
- Title: `[SYSTEMIC]: Recurring <category> root cause (N occurrences)`
- Labels: `type:ci-cd`, `P2:medium`, `systemic`
- Body: List the issue numbers that share the root cause.

---

## 9. Defect Lifecycle (State Machine)

Every bug issue must follow the lifecycle below, enforced via GitHub labels.

### 9.1 State Transitions

```
OPEN → status:triaged → status:in-progress → status:fixed → status:verified → CLOSED
                                                           ↘ status:wont-fix  → CLOSED
                                                           ↘ status:duplicate → CLOSED
```

### 9.2 Transition Rules

| From | To | Condition |
|------|----|-----------|
| `OPEN` | `status:triaged` | QA Gatekeeper has classified `type:`, `severity:`, and assigned owner |
| `status:triaged` | `status:in-progress` | Assigned agent has opened a PR |
| `status:in-progress` | `status:fixed` | PR merged to `main` |
| `status:fixed` | `status:verified` | QA Gatekeeper confirmed fix on production (viney.ca) |
| `status:fixed` | `status:wont-fix` | Decision made not to fix (document reason in comment) |
| `status:fixed` | `status:duplicate` | Confirmed duplicate of another issue |
| `status:verified` | `CLOSED` | RCA documented (S1/S2 only); issue closed |

**Never close a bug without first transitioning to `status:verified`.**

### 9.3 Required Labels

The following labels must exist in the repository:

| Label | Colour | Description |
|-------|--------|-------------|
| `status:triaged` | `#e4e669` | Classified and assigned; ready for dev |
| `status:in-progress` | `#0075ca` | PR open; being worked on |
| `status:fixed` | `#a2eeef` | PR merged; awaiting production verification |
| `status:verified` | `#0e8a16` | Fix confirmed on production |
| `status:wont-fix` | `#ffffff` | Decision: will not fix |
| `status:duplicate` | `#cfd3d7` | Duplicate of another issue |
| `type:functional` | `#d93f0b` | Feature does not behave as specified |
| `type:visual` | `#e99695` | Rendering, layout, or styling error |
| `type:performance` | `#f9d0c4` | Performance regression |
| `type:accessibility` | `#fef2c0` | WCAG AA violation |
| `type:content` | `#c2e0c6` | Incorrect text, date, citation, or image |
| `type:security` | `#b60205` | Vulnerability or unsafe dependency |
| `type:data-integrity` | `#bfdadc` | Duplicate, missing, or inconsistent data |
| `type:ci-cd` | `#d4c5f9` | Workflow, pipeline, or deployment failure |
| `severity:S1:critical` | `#b60205` | Site down, data loss, security breach |
| `severity:S2:major` | `#e11d48` | Core feature broken or escaped to prod |
| `severity:S3:minor` | `#f97316` | Degraded experience, workaround exists |
| `severity:S4:cosmetic` | `#fbbf24` | Visual imperfection, no functional impact |

See `.github/labels.yml` for the canonical label definitions used by the label-sync workflow.

---

## 10. COPQ Metrics Dashboard

The QA Gatekeeper must track and report Cost of Poor Quality (COPQ) metrics weekly as a comment on the repo's CI health issue (or a pinned COPQ issue).

### 10.1 Metric Definitions

| Metric | Definition | Target |
|--------|-----------|--------|
| **Escaped defect rate** | Bugs found in production ÷ total bugs found | < 10% |
| **Mean time to detect (MTTD)** | Time from deploy to bug detection | < 24 h |
| **Mean time to resolve (MTTR)** | Time from bug open to `status:verified` | < 72 h |
| **Defect re-open rate** | Bugs reopened after `status:verified` | < 5% |
| **Rework ratio** | PRs requiring > 1 review cycle ÷ total PRs | < 20% |
| **Flaky test rate** | Tests failing intermittently ÷ total tests | < 2% |
| **Defect density** | Bugs per post published (content defects) | < 0.5 |

### 10.2 Weekly Report Format

Post the following as a comment on the COPQ tracking issue every Monday:

```markdown
## COPQ Weekly Report — [YYYY-MM-DD]

| Metric | This Week | Target | Trend |
|--------|-----------|--------|-------|
| Escaped defect rate | X% | <10% | ✅ / ⬆️ WORSE |
| MTTD | Xh | <24h | ✅ / ⬆️ WORSE |
| MTTR | Xh | <72h | ✅ / ⬆️ WORSE |
| Defect re-open rate | X% | <5% | ✅ / ⬆️ WORSE |
| Rework ratio | X% | <20% | ✅ / ⬆️ WORSE |
| Flaky test rate | X% | <2% | ✅ / ⬆️ WORSE |
| Defect density | X | <0.5 | ✅ / ⬆️ WORSE |

**Notes:** [Any context, incidents, or corrective actions this week]
```

### 10.3 Escalation Rule

When any metric is WORSE for 2 consecutive weeks, automatically file a systemic improvement issue:

```
Title: [SYSTEMIC]: <Metric> exceeding target for 2+ consecutive weeks
Labels: systemic, P2:medium, type:ci-cd
Body: Include the last 4 weeks of data and a proposed corrective action.
```

---

## 11. Observability — What the QA Gatekeeper Must Monitor

Beyond CI green/red, the QA Gatekeeper maintains explicit monitoring across three signal categories.

### 11.1 Production Signals

| Signal | How to Check | Alert Threshold |
|--------|-------------|-----------------|
| HTTP response codes | Sitemap crawl (see § 6.2) | Any non-200 |
| Lighthouse score trend | Weekly Lighthouse run | Drop > 5 pts |
| Pa11y violation count trend | Post-deploy check (see § 6.6) | Any new error |
| Image load success rate | Image integrity check (see § 6.4) | Any broken `src` |

**Monitoring cadence:** Run automatically after every merge to `main`; additionally, run the smoke suite (§ 6.1) at least once per week against production even when there are no deploys.

### 11.2 Process Signals

| Signal | Target | Alert Condition |
|--------|--------|-----------------|
| PR cycle time (open → merge) | < 4 h for P1 / < 48 h for P2 | Exceeded target |
| Draft PR age | < 24 h | Any draft > 24 h unmerged |
| Open S1/S2 bug count | 0 at end of each day | Any S1 or S2 open at EOD |

**How to check:**

```bash
# List open S1/S2 bugs
gh issue list --repo oviney/blog \
  --label "severity:S1:critical" \
  --label "severity:S2:major" \
  --state open

# List draft PRs older than 24h
gh pr list --repo oviney/blog --state open \
  --json isDraft,createdAt,number,title \
  | jq '.[] | select(.isDraft == true)'
```

### 11.3 Agent Quality Signals

| Signal | What it Measures | Target |
|--------|-----------------|--------|
| PRs requiring QA change requests | Rework indicator | < 20% of PRs |
| Bugs filed by users vs. caught by QA | Escaped defect indicator | < 10% user-reported |
| Root cause categories trending | Systemic gap indicator | No single category > 3× |

**Monthly review:** Summarise agent quality signals in the COPQ report (§ 10.2). If rework ratio or escaped defect rate exceed targets, review the relevant agent skill file and update acceptance criteria.

---

## Version History

- **2.7.0** (2027-01-01): Updated editorial verification gate pointer to v2.5.0 (complete full-size target & nested/reference illustration manifest integrity, strict mandatory `--manifest`/`--check-links`/`--check-layout` authorization contract under `--require-publish`, direct source-to-rendered-HTML identity verification, and Jekyll/Kramdown-aligned link extraction excluding indented code blocks and HTML comments)
- **2.6.0** (2027-01-01): Hardened editorial verification gate pointer to v2.4.0 (`6-dimension` Editorial judgements, copy-paste-safe example paths, `bundle exec jekyll build` before `--check-layout`, `--require-publish` / `VALID_REVISE` distinction, and CI execution of `tests/editorial-verification.py` in `Test Jekyll Build / build`)
- **2.5.0** (2026-12-31): Added `--check-layout` real built-page `320/390/1280px` overflow and accessible figure-link gate pointer
- **2.4.0** (2026-12-31): Updated editorial verification gate for separate Evidence and Editorial judgement verdicts and SHA-256 manifest binding
- **2.3.0** (2026-12-30): Added initial `scripts/check-editorial-verification.py` and `tests/editorial-verification.py` verification gate references
- **2.2.0** (2026-06-27): Promoted eyes-on-render to a hard **Visual Verification Gate** at the top of the skill (previously only a buried "Pitfall" and a conditional §2.5 step) — CI green is not proof a page renders correctly; BackstopJS only catches diffs from a baseline. Wired in the browser MCP tools for in-session rendering. Removed the stale Issue #33 "Real-World Case Study" block (hardcoded commit/date) to reduce context bloat.
- **2.1.0** (2026-04-26): Added automated post-deploy smoke-suite enforcement via `production-smoke-tests.yml` and `scripts/production-smoke-tests.sh`; clarified that §§ 6.2–6.6 remain follow-on automation work
- **2.0.0** (2026-04-10): Major upgrade — production quality engineering disciplines:
  - Added § 6: Production Test Strategy (smoke tests, link check, content integrity, image integrity, performance baseline, Pa11y baseline)
  - Added § 7: Industry-Standard Defect Classification (type + severity taxonomy, IEEE 1044 aligned)
  - Added § 8: Root Cause Analysis Process (5-Whys, systemic improvement trigger)
  - Added § 9: Defect Lifecycle State Machine (status labels, transition rules)
  - Added § 10: COPQ Metrics Dashboard (7 metrics with targets and escalation rule)
  - Added § 11: Observability (production, process, and agent quality signals)
- **1.2.0** (2026-01-05): Major enhancements based on PR #35 learnings:
  - Added Section 0e: Distinguish Expected vs Unexpected Failures
  - Added external verification workflow for Pa11y false positives (WebAIM Contrast Checker)
  - Added Section 2.5: Complete visual regression approval workflow with artifact review
  - Added Section 2.6: PR Merge Decision Matrix for handling CI failures
  - Enhanced troubleshooting with step-by-step accessibility verification
- **1.1.0** (2026-01-05): Added "Step 0: Diagnose CI Failures" - Always investigate logs before fixing
- **1.0.0** (2026-01-05): Initial skill creation - QA Gatekeeper workflow for PR review, CI monitoring, and production verification
