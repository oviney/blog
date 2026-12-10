import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import * as yaml from 'js-yaml';

test.use({ baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:4000' });

// Guard against the Liquid 4.0.4 `truncatewords` off-by-one: it appends "..."
// when a string has AT LEAST N words, not MORE than N. `post.html` once piped
// the author's `rubric` through `truncatewords: 4`, so the four-word kicker
// "Trust in a signal" rendered "Trust in a signal...", and every four-word
// title fallback ("What Code Coverage Misses") grew a spurious ellipsis.
//
// Contract, per page:
//   - author `rubric` present  -> rendered verbatim, never machine-truncated
//   - no rubric, title <= 4 words -> the whole title, no ellipsis
//   - no rubric, title  > 4 words -> first four words + "..."

const ROOT = path.resolve(__dirname, '..', '..');

type Branch = 'rubric' | 'short-title' | 'long-title';
interface Page { url: string; expected: string; branch: Branch; source: string }

function frontMatter(file: string): Record<string, unknown> | null {
  const text = fs.readFileSync(file, 'utf8');
  const match = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!match) return null;
  const data = yaml.load(match[1]);
  return data && typeof data === 'object' ? (data as Record<string, unknown>) : null;
}

function expectedRubric(fm: Record<string, unknown>): { expected: string; branch: Branch } {
  // Liquid's `strip` stringifies, so `rubric: 2026` renders "2026".
  const rubric = fm.rubric == null ? '' : String(fm.rubric).trim();
  if (rubric) return { expected: rubric, branch: 'rubric' };
  const words = String(fm.title ?? '').trim().split(/\s+/);
  if (words.length <= 4) return { expected: words.join(' '), branch: 'short-title' };
  return { expected: `${words.slice(0, 4).join(' ')}...`, branch: 'long-title' };
}

function pad(n: number): string { return String(n).padStart(2, '0'); }

// Jekyll 4.4 Utils.slugify. Post :title uses mode "pretty", cased (from `slug:` when
// set, else the filename); collection :name uses mode "default", lowercased. In both,
// each run of disallowed characters becomes one hyphen ("a--b" -> "a-b"), ends trimmed.
function slugifyPretty(s: string): string {
  return s.replace(/[^\p{M}\p{L}\p{Nd}._~!$&'()+,;=@]+/gu, '-').replace(/^-+|-+$/g, '');
}
function slugifyDefault(s: string): string {
  return s.replace(/[^\p{M}\p{L}\p{Nd}]+/gu, '-').replace(/^-+|-+$/g, '').toLowerCase();
}

function collectPages(): Page[] {
  const pages: Page[] = [];

  // _posts: permalink /:year/:month/:day/:title/, where :title is `slug` when set.
  for (const name of fs.readdirSync(path.join(ROOT, '_posts')).filter((f) => f.endsWith('.md'))) {
    const file = path.join(ROOT, '_posts', name);
    const fm = frontMatter(file);
    if (!fm || fm.published === false) continue;
    const m = name.match(/^(\d{4})-(\d{2})-(\d{2})-(.+)\.md$/);
    if (!m) continue;
    let [y, mo, d] = [m[1], m[2], m[3]];
    if (fm.date instanceof Date) {
      [y, mo, d] = [String(fm.date.getUTCFullYear()), pad(fm.date.getUTCMonth() + 1), pad(fm.date.getUTCDate())];
    }
    // Jekyll's default `future: false` does not build a post dated after the build,
    // and posts are sometimes merged a day ahead of their date. Skip, don't 404.
    const postTime = fm.date instanceof Date ? fm.date.getTime() : Date.UTC(+y, +mo - 1, +d);
    if (postTime > Date.now()) continue;
    const slug = slugifyPretty(fm.slug != null && String(fm.slug) ? String(fm.slug) : m[4]);
    const url = typeof fm.permalink === 'string' ? fm.permalink : `/${y}/${mo}/${d}/${slug}/`;
    pages.push({ url, source: `_posts/${name}`, ...expectedRubric(fm) });
  }

  // _review: collection permalink /review/:name/.
  const reviewDir = path.join(ROOT, '_review');
  if (fs.existsSync(reviewDir)) {
    for (const name of fs.readdirSync(reviewDir).filter((f) => f.endsWith('.md'))) {
      const fm = frontMatter(path.join(reviewDir, name));
      if (!fm || fm.published === false) continue;
      pages.push({ url: `/review/${slugifyDefault(name.replace(/\.md$/, ''))}/`, source: `_review/${name}`, ...expectedRubric(fm) });
    }
  }
  return pages;
}

function decode(html: string): string {
  return html
    .replace(/&#39;|&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim();
}

test.describe('@content Article rubric is never machine-truncated wrongly @REQ-CONTENT-01', () => {
  test('every post and review page renders the rubric its source implies', async ({ request }) => {
    const pages = collectPages();
    expect(pages.length, 'no posts found').toBeGreaterThan(0);

    const failures: string[] = [];
    for (const p of pages) {
      const res = await request.get(p.url);
      if (res.status() !== 200) { failures.push(`${p.source}: GET ${p.url} -> ${res.status()}`); continue; }
      const m = (await res.text()).match(/<span class="article-rubric">([\s\S]*?)<\/span>/);
      if (!m) { failures.push(`${p.source}: no .article-rubric at ${p.url}`); continue; }
      const got = decode(m[1]);
      if (got !== p.expected) failures.push(`${p.source} [${p.branch}]: expected "${p.expected}", got "${got}"`);
    }
    expect(failures, failures.join('\n')).toEqual([]);
  });

  test('the source tree exercises every rubric branch, so the contract is not vacuous', () => {
    const branches = new Set(collectPages().map((p) => p.branch));
    // `rubric` comes from the green-build-safe kicker: in _review until it is
    // promoted, then in _posts. If no source carries one, this must say so.
    for (const b of ['rubric', 'short-title', 'long-title'] as Branch[]) {
      expect(branches.has(b), `no page exercises the "${b}" branch`).toBe(true);
    }
  });
});
