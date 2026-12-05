---
name: publish-blog-pr
description: Use when asked to turn a blog draft into a formatted post and open a GitHub Pull Request for review.
---

# Publish Blog Post as Pull Request

## Steps
1. Inspect the two most recent files in `_posts/` (or the repo's posts directory) to match the exact YAML front matter schema, filename convention (`YYYY-MM-DD-slug.md`), and category/tag formatting.
2. Create a new git branch named `post/YYYY-MM-DD-short-slug` from `main`.
3. Write the approved article into the posts directory with valid front matter (`title`, `date`, `categories`, `tags`, `description`). Strip any "Fact-Check Notes" from the article body and move them into the PR description instead.
4. Check for broken Markdown syntax, missing alt text, or relative link issues.
5. Commit the file and open a GitHub Pull Request against `main` titled `Draft Post: <Article Title>`.
6. Never merge the PR or push directly to `main`. Stop and return the PR link for human review.
