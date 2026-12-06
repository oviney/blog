---
name: publish-blog-pr
description: Use when asked to turn a blog draft into a formatted post and open a GitHub Pull Request for review.
---

# Publish Blog Post as Pull Request

## Steps
1. Inspect the two most recent files in `_posts/` alongside `AGENTS.md` and `scripts/validate-posts.sh` to match the exact YAML front matter schema, filename convention (`_posts/YYYY-MM-DD-<slug>.md`), and category/tag formatting.
2. Create a new git branch named `post/YYYY-MM-DD-short-slug` from `main`.
3. Write the approved article to `_posts/YYYY-MM-DD-<slug>.md` with complete, valid YAML front matter matching `AGENTS.md` and `scripts/validate-posts.sh`:
   - **Required keys**: `layout` (`post`), `title`, `date` (`YYYY-MM-DD`, not in the future), `author` (`"Ouray Viney"`), `categories` (inline array drawn from `Quality Engineering`, `Software Engineering`, `Test Automation`, `Security`), `tags` (inline bracket array with at least 2 lowercase-hyphenated tags), and `image` (existing path under `/assets/images/`, at least 100×100 px for rasters).
   - **Standard editorial & SEO keys**: `description`, `subtitle`, `slug` (matching the filename suffix), `image_alt`, and `image_caption`.
   - Strip any "Fact-Check Notes" or draft review notes from the article body and move them into the Pull Request description instead.
4. Check for broken Markdown syntax, missing image alt text (`image_alt` and inline `![alt](...)`), and broken relative or internal `/YYYY/MM/DD/<slug>/` links.
5. Run `bash scripts/validate-posts.sh` and `bundle exec jekyll build` locally before committing. Fix any validation or build errors until both pass cleanly.
6. Stage and commit the post (and any accompanying image assets under `assets/`), then run `bash scripts/check-pr-scope.sh` before pushing to confirm scope compliance.
7. Push the feature branch and open a GitHub Pull Request against `main` titled `Draft Post: <Article Title>`. Populate the PR description using `.github/PULL_REQUEST_TEMPLATE.md` and include any stripped "Fact-Check Notes" in the PR body.
8. Never push directly to `main` and never merge the PR automatically. Stop and return the PR URL for human review.
