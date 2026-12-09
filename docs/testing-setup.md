# Testing Setup Guide

## Quick Start

Ensure Jekyll is running on `http://localhost:4000` before running tests:

```bash
bundle exec jekyll serve
```

Then run the complete test suite:

```bash
npm test
```

## Individual Test Components

```bash
npm run test:visual:snap # Playwright visual regression (toHaveScreenshot)
npm run test:a11y        # pa11y-ci accessibility
npm run test:lighthouse  # Lighthouse CI performance
npm run test:playwright  # Playwright behavioral testing
npm run test:security    # npm audit security scan
```

## Troubleshooting

### Accessibility Testing Browser Issue

If pa11y-ci fails with Chrome browser errors:

```bash
# Install the specific Chrome version pa11y-ci expects
npx puppeteer browsers install chrome@143.0.7499.169
```

This installs Chrome to `/Users/[username]/.cache/puppeteer/chrome/mac_arm-143.0.7499.169/`

### Performance Testing SEO Warnings

Lighthouse CI may show warnings for:
- Missing canonical URLs
- robots.txt configuration

These are infrastructure improvements, not test failures. Performance scores of 83-90% are acceptable.

## Test Suite Health Dashboard

| Component | Status | Score | Notes |
|-----------|--------|-------|-------|
| **Visual Regression** | ✅ | 15/15 (100%) | Playwright `toHaveScreenshot` across 3 viewports |
| **Behavioral Testing** | ✅ | 111/111 (100%) | Playwright with nuclear healing |
| **Accessibility** | ✅ | 2/2 (100%) | pa11y-ci WCAG2AA compliance |
| **Performance** | ⚠️ | 83-90% | Lighthouse CI with minor SEO issues |
| **Security** | ✅ | Clean | npm audit production security |

**Overall Health: 95%+ Success Rate**

## CI/CD Integration

All tests run automatically in GitHub Actions on:
- Pull requests
- Pushes to main branch
- Pre-commit hooks for quality gates
