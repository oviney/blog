#!/usr/bin/env python3
"""Deterministic editorial verification and revision-integrity checker.

Enforces the machine-checkable controls defined in `.github/skills/editorial/SKILL.md` (v2.5.0):
  1. Renderer-consistent external URL extraction across body + `## References` (inline/titled/
     multiline Markdown links, reference links, autolinks, and single/multiline HTML `<a href>`
     anchors; excludes fenced code blocks, CommonMark 4-space/tab indented code blocks, exact
     inline code spans, and single/multiline HTML comments) with exact line numbers.
  2. Live or local-fixture HTTP link checking (`--check-links`), distinguishing confirmed
     broken links (`4xx/5xx`) from access restrictions (`401/403/429`) and transient
     network errors, while failing closed on restricted references (`LINK_UNCHECKED`).
  3. Private-path leak detection (flags local `/Users/...` or `/home/...` paths in posts).
  4. Complete SHA-256 revision-integrity binding (`--manifest path/to/private-assessment.md`)
     covering the article and every referenced hero, inline, nested, reference-style, HTML,
     and separate full-size illustration target (excluding code blocks/spans and HTML comments),
     catching post-verdict additions, removals, or mutations (`STALE_VERDICT`).
  5. Strict, unambiguous verdict parsing across all non-code sections: missing, unrecognised,
     template-placeholder, trailing free-text qualifiers, or mixed declarations fail closed.
  6. Separate Evidence and Editorial judgement gates: `PUBLISH` requires BOTH:
     - Section B Verification Report present with >= 1 evidence row, every designated Status
       cell matching one complete recognised non-blocking status (`VERIFIED-PUBLIC`,
       `VERIFIED-RECORDED`, `AUTHOR-CONFIRMED`, or `OPINION-BOUNDED`), zero blocking Status
       cells, and explicit `Evidence verdict: PASS`.
     - Section A Editorial Judgements table with all 6 canonical dimensions, zero malformed,
       duplicate, or contradictory rows, each carrying an exact single status (`PASS` or
       justified `N/A`) plus concrete reason & evidence, and explicit `Editorial verdict: PASS`.
  7. Real built-page layout, diagram, and source-identity verification (`--check-layout`) at
     `320px`, `390px`, and `1280px`: binds `_site` HTML directly to the reviewed Markdown
     source (title, hero image, inline images, headings, external links, and non-code prose
     token parity — rejecting substituted articles, missing/swapped diagrams, stale revisions,
     and divergent built assets), detects ancestor invisibility (`opacity: 0`, `overflow-x/y`),
     inspects `figure.article-chart` and inline Markdown/HTML diagrams, strips query/fragment
     suffixes on local file lookup, uses `ThreadingTCPServer`, and fails closed if Chrome is
     unavailable when explicitly requested.
  8. Strict publication-authorization contract: `publication_authorized=true` /
     `AUTHORIZED_FOR_PUBLISH` is emitted ONLY when manifest, `--check-links`, and `--check-layout`
     have ALL completed with 0 errors and `PUBLISH` + `PASS/PASS`. Partial runs without
     `--require-publish` report `PARTIAL_PASSED` / `NOT_AUTHORIZED_INCOMPLETE`
     (`publication_authorized=false`); `--require-publish` fails closed (`rc=1`) on missing
     mandatory checks (`INCOMPLETE_VERIFICATION`) or `REVISE` (`PUBLICATION_NOT_AUTHORIZED`).

Uses Python 3 standard library plus the repository's Kramdown GFM Ruby gem (already installed
with Jekyll; zero additional dependencies). Fails closed (`KRAMDOWN_UNAVAILABLE`) if Kramdown is
unavailable during manifest generation/verification, link checking, layout checking, or publish gating.
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import platform
import posixpath
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

EXACT_VALID_STATUS_RE = re.compile(
    r"^(?:(?:✅|\u2139\ufe0f?)\s*)?(VERIFIED-PUBLIC|VERIFIED-RECORDED|AUTHOR-CONFIRMED|OPINION-BOUNDED)$"
)
EXACT_BLOCKING_STATUS_RE = re.compile(
    r"^(?:(?:\u26a0\ufe0f?|❌)\s*)?(NEEDS-LINK|LINK-UNCHECKED|SOURCE-MISMATCH|NEEDS-AUTHOR-CONFIRM|UNVERIFIED|CONTRADICTED|STALE-VERDICT)$"
)

REQUIRED_EDITORIAL_DIMENSIONS = [
    ("practical_usefulness", re.compile(r"practical\s+reader\s+usefulness", re.I)),
    ("nearest_capabilities", re.compile(r"nearest\s+existing\s+capabilities", re.I)),
    ("narrative_payoff", re.compile(r"narrative\s+payoff", re.I)),
    ("diagram_mobile_access", re.compile(r"diagram\s+readability", re.I)),
    ("tested_vs_suggested", re.compile(r"tested\s+vs\.?\s+suggested", re.I)),
    ("engineering_discovery", re.compile(r"engineering\s+discovery", re.I)),
]

MIN_REASON_CHARS = 15

PRIVATE_PATH_RE = re.compile(
    r"(?:file://)?/(?:Users|home)/[A-Za-z0-9._-]+/|(?i:[A-Za-z]:[\\/]Users[\\/][A-Za-z0-9._-]+[\\/])"
)
SCRIPT_REPO_ROOT = Path(__file__).resolve().parent.parent
_KRAMDOWN_CACHE: Dict[str, str | None] = {}
_KRAMDOWN_RUNNER: List[str] | None = None
_KRAMDOWN_RUNNER_CHECKED = False
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
REF_DEF_RE = re.compile(
    r"^\s*\[([^\]]+)\]:\s*(?:<([^>\s]+)>|(\S+))(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*$"
)
AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>", re.I)
IMG_REF_USAGE_RE = re.compile(r"(?<!\\)!\[([^\]]*)\]\[([^\]]*)\]")
IMG_SHORTCUT_RE = re.compile(r"(?<!\\)!\[([^\]]+)\](?!\s*[\(\[])")
LINK_REF_USAGE_RE = re.compile(r"(?<!\\)(?<!!)\[([^\]]*)\]\[([^\]]*)\]")
LIST_ITEM_RE = re.compile(r"^( {0,3})(?:[-*+]|\d{1,9}[.)])(\s+)")

# Header prefix matchers (support bullets, numbered lists, blockquotes, headings, and ** or __ emphasis)
_LINE_LEAD = r"^\s*(?:(?:[-*>]|#{1,6}|\d+\.)\s+)*"
_B = r"(?:\*{0,2}|_{0,2})"
_B2 = r"(?:\*{2}|_{2})"
FINAL_VERDICT_PREFIX_RE = re.compile(
    _LINE_LEAD + _B + r"(?:Final\s+recommendation|Editorial\s+recommendation|Verdict)"
    r"(?:\s*\([^)\n]*\))?\s*:?\s*" + _B + r"\s*:\s*(.*)$",
    re.I,
)
FINAL_VERDICT_COLON_INSIDE_BOLD_RE = re.compile(
    _LINE_LEAD + _B2 + r"(?:Final\s+recommendation|Editorial\s+recommendation|Verdict)"
    r"(?:\s*\([^)\n]*\))?\s*:\s*" + _B2 + r"\s*(.*)$",
    re.I,
)
EVIDENCE_VERDICT_PREFIX_RE = re.compile(
    _LINE_LEAD + _B + r"Evidence\s+verdict(?:\s*\([^)\n]*\))?\s*:?\s*" + _B + r"\s*:\s*(.*)$",
    re.I,
)
EDITORIAL_VERDICT_PREFIX_RE = re.compile(
    _LINE_LEAD + _B + r"Editorial\s+(?:judgement\s+)?verdict(?:\s*\([^)\n]*\))?\s*:?\s*" + _B + r"\s*:\s*(.*)$",
    re.I,
)

# Polarity-safe Section A editorial status matcher (rejects contradictory icons like `❌ PASS`)
EXACT_EDITORIAL_STATUS_RE = re.compile(
    r"^(?:(?:✅\s*)?(PASS)|(?:(?:\u26a0\ufe0f?|❌)\s*)?(FAIL)|(?:\u2139\ufe0f?\s*)?(N/A))$",
    re.I,
)

FULL_SIZE_STEM_SUFFIXES = (
    "-full",
    "_full",
    "-large",
    "_large",
    "-original",
    "_original",
    "-hires",
    "_hires",
    "-2x",
    "@2x",
)

IMAGE_EXTENSIONS = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}


class _ThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def split_front_matter(text: str) -> Tuple[str, str, int]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text, 1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            fm = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1 :])
            return fm, body, i + 2
    return "", text, 1


def _is_fence_opener(line: str) -> Tuple[str, int] | None:
    """Detect CommonMark fenced code block opener (0-3 spaces; backtick fences disallow backticks in info)."""
    m = FENCE_OPEN_RE.match(line)
    if not m:
        return None
    marker, info = m.group(1), m.group(2)
    if marker[0] == "`" and "`" in info:
        return None
    return marker[0], len(marker)


def _is_fence_closer(line: str, fence_char: str, fence_len: int) -> bool:
    m = FENCE_OPEN_RE.match(line)
    if not m:
        return False
    marker, rest = m.group(1), m.group(2)
    return marker[0] == fence_char and len(marker) >= fence_len and rest.strip() == ""


def _leading_indent_cols(line: str) -> int:
    cols = 0
    for ch in line:
        if ch == " ":
            cols += 1
        elif ch == "\t":
            cols += 4 - (cols % 4)
        else:
            break
    return cols


def _mask_inline_code(text: str) -> str:
    """Replace exact CommonMark inline code spans with spaces (preserving newlines and offsets)."""
    out: List[str] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        if text[i] != "`":
            out.append(text[i])
            i += 1
            continue
        j = i
        while j < n and text[j] == "`":
            j += 1
        k = j - i
        pos = j
        found = -1
        while pos < n:
            if text[pos] == "`":
                end_run = pos
                while end_run < n and text[end_run] == "`":
                    end_run += 1
                if end_run - pos == k:
                    found = end_run
                    break
                pos = end_run
            else:
                pos += 1
        if found != -1:
            span = text[i:found]
            out.append("".join("\n" if ch == "\n" else " " for ch in span))
            i = found
        else:
            out.append(text[i:j])
            i = j
    return "".join(out)


def _mask_html_comments_on_lines(lines: List[Tuple[int, str, str]]) -> List[Tuple[int, str, str]]:
    """Mask single-line and multiline HTML comments (`<!-- ... -->`) outside inline code spans."""
    if not lines:
        return []
    raw_joined = "\n".join(s for _, _, s in lines)
    # Identify inline code span ranges so `<!-- ... -->` inside backticks is not treated as an HTML comment
    code_masked = _mask_inline_code(raw_joined)
    out_chars = list(raw_joined)
    i = 0
    n = len(code_masked)
    while i < n:
        start = code_masked.find("<!--", i)
        if start == -1:
            break
        end = code_masked.find("-->", start + 4)
        stop = (end + 3) if end != -1 else n
        for p in range(start, stop):
            if out_chars[p] != "\n":
                out_chars[p] = " "
        i = stop
    cleaned_lines = "".join(out_chars).split("\n")
    return [(ln_no, sec, cleaned_lines[idx]) for idx, (ln_no, sec, _) in enumerate(lines)]


def _match_editorial_status(cell: str) -> str:
    m = EXACT_EDITORIAL_STATUS_RE.match(cell)
    if not m:
        return "INVALID"
    return (m.group(1) or m.group(2) or m.group(3) or "INVALID").upper()


def _has_unclosed_fence(text: str) -> int | None:
    """Return opening line number if Markdown body has an unclosed CommonMark fenced code block at EOF."""
    lines = text.splitlines()
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start_idx = i + 1
                break
    fence_char: str | None = None
    fence_len = 0
    open_line: int | None = None
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        if fence_char is not None:
            if _is_fence_closer(line, fence_char, fence_len):
                fence_char = None
                fence_len = 0
                open_line = None
            continue
        opener = _is_fence_opener(line)
        if opener is not None:
            fence_char, fence_len = opener
            open_line = idx + 1
    return open_line


def _iter_non_code_body_lines(text: str) -> Iterator[Tuple[int, str, str]]:
    """Yield (line_no, section, line) for Markdown body lines outside front matter,
    fenced code blocks, CommonMark 4-space/tab indented code blocks, and HTML comments.
    """
    lines = text.splitlines()
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start_idx = i + 1
                break

    in_refs = False
    fence_char: str | None = None
    fence_len = 0
    prev_blank = True
    in_indented_code = False
    list_content_indent: int | None = None
    collected: List[Tuple[int, str, str]] = []

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        line_no = idx + 1
        if fence_char is not None:
            if _is_fence_closer(line, fence_char, fence_len):
                fence_char = None
                fence_len = 0
                prev_blank = False
            continue

        if not line.strip():
            prev_blank = True
            collected.append((line_no, ("references" if in_refs else "body"), ""))
            continue

        cols = _leading_indent_cols(line)

        if in_indented_code:
            if cols >= 4:
                continue
            in_indented_code = False

        opener = _is_fence_opener(line)
        if opener is not None:
            fence_char, fence_len = opener
            list_content_indent = None
            prev_blank = False
            continue

        m_li = LIST_ITEM_RE.match(line)
        if m_li:
            list_content_indent = len(m_li.group(0))
            prev_blank = False
        elif cols >= 4:
            # CommonMark §4.4: 4+ spaces (or list_content_indent + 4 inside a list) after a blank line is an indented code block
            if prev_blank and (list_content_indent is None or cols >= list_content_indent + 4):
                in_indented_code = True
                continue
            prev_blank = False
        else:
            list_content_indent = None
            prev_blank = False

        if line.startswith("## References"):
            in_refs = True
        elif in_refs and line.startswith("## "):
            in_refs = False

        collected.append((line_no, ("references" if in_refs else "body"), line))

    for item in _mask_html_comments_on_lines(collected):
        yield item


def _build_body_blocks(body_lines: List[Tuple[int, str, str]]) -> List[Tuple[List[int], List[str], str]]:
    """Group non-code body lines into contiguous blocks split by blank lines or headings (preserving line map)."""
    blocks: List[Tuple[List[int], List[str], str]] = []
    cur_nums: List[int] = []
    cur_secs: List[str] = []
    cur_lines: List[str] = []

    def flush() -> None:
        if cur_lines:
            blocks.append((list(cur_nums), list(cur_secs), "\n".join(cur_lines)))
            cur_nums.clear()
            cur_secs.clear()
            cur_lines.clear()

    for ln_no, sec, line in body_lines:
        if not line.strip():
            flush()
            continue
        if line.startswith("#"):
            flush()
            blocks.append(([ln_no], [sec], line))
            continue
        cur_nums.append(ln_no)
        cur_secs.append(sec)
        cur_lines.append(line)
    flush()
    return blocks


def _offset_to_line_index(text: str, offset: int) -> int:
    return text.count("\n", 0, offset)


def _parse_md_dest_inside_parens(s: str, start_pos: int) -> Tuple[str | None, int]:
    """Parse destination from Markdown `(... )` starting right after `(`."""
    n = len(s)
    i = start_pos
    while i < n and s[i].isspace():
        i += 1
    if i >= n or s[i] == ")":
        return None, i

    dest = ""
    if s[i] == "<":
        end_gt = s.find(">", i + 1)
        if end_gt == -1:
            return None, i
        dest = s[i + 1 : end_gt].strip()
        i = end_gt + 1
    else:
        depth = 0
        start = i
        while i < n:
            ch = s[i]
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch.isspace():
                break
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            i += 1
        dest = s[start:i].strip()

    while i < n and s[i].isspace():
        i += 1
    if i < n and s[i] in ('"', "'", "("):
        quote = ")" if s[i] == "(" else s[i]
        i += 1
        while i < n:
            if s[i] == "\\" and i + 1 < n:
                i += 2
                continue
            if s[i] == quote:
                i += 1
                break
            i += 1
        while i < n and s[i].isspace():
            i += 1
    if i < n and s[i] == ")":
        return dest, i + 1
    return None, start_pos


def _extract_inline_md_links_and_images_with_offsets(text: str) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    """Return ([(offset, link_dest), ...], [(offset, img_dest), ...]) from Markdown text (supports multiline)."""
    links: List[Tuple[int, str]] = []
    images: List[Tuple[int, str]] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            i += 2
            continue
        is_img = False
        if text[i] == "!" and i + 1 < n and text[i + 1] == "[":
            is_img = True
            bracket_start = i + 1
        elif text[i] == "[":
            bracket_start = i
        else:
            i += 1
            continue

        depth = 0
        j = bracket_start
        while j < n:
            if text[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= n or text[j] != "]":
            i += 1
            continue

        if j + 1 < n and text[j + 1] == "(":
            dest, end_pos = _parse_md_dest_inside_parens(text, j + 2)
            if dest:
                if is_img:
                    images.append((i, dest))
                else:
                    links.append((i, dest))
                    inner = text[bracket_start + 1 : j]
                    if "![" in inner:
                        _, nested_imgs = _extract_inline_md_links_and_images_with_offsets(inner)
                        for rel_off, img_dest in nested_imgs:
                            images.append((bracket_start + 1 + rel_off, img_dest))
                i = end_pos
                continue
        i += 1
    return links, images


def _normalize_external_url(raw: str) -> str | None:
    """Normalize http/https (case-insensitive) and protocol-relative `//` URLs; return None otherwise."""
    u = raw.strip()
    if not u:
        return None
    if u.startswith("//") and len(u) > 2 and not u.startswith("///"):
        return "https:" + u
    low = u.lower()
    if low.startswith("http://"):
        return "http://" + u[7:]
    if low.startswith("https://"):
        return "https://" + u[8:]
    return None


def _parse_srcset_urls(srcset: str) -> List[str]:
    """Extract non-data URLs from an HTML5 srcset attribute (handles comma-no-space and data: URIs)."""
    urls: List[str] = []
    s = srcset.strip()
    n = len(s)
    i = 0
    while i < n:
        while i < n and (s[i].isspace() or s[i] == ","):
            i += 1
        if i >= n:
            break
        if s[i:].lower().startswith("data:"):
            # Advance past `data:<mediatype>,` header
            comma1 = s.find(",", i)
            if comma1 == -1:
                break
            i = comma1 + 1
            while i < n and s[i].isspace():
                i += 1
            # If inline SVG payload (`<svg...`), advance past self-closing `<svg .../>` or closing `</svg>`
            if s[i:].lower().startswith("<svg"):
                m_self = re.match(r"<svg\b[^>]*/>", s[i:], re.I)
                if m_self:
                    i += m_self.end()
                else:
                    end_svg = s.lower().find("</svg>", i)
                    if end_svg != -1:
                        i = end_svg + 6
                    else:
                        break
            else:
                # Advance through the data payload up to whitespace or candidate-separating comma
                while i < n and not s[i].isspace() and s[i] != ",":
                    i += 1
            # If stopped at whitespace, skip optional descriptor up to the next comma (never crossing into next URL)
            while i < n and s[i] != ",":
                i += 1
            if i < n and s[i] == ",":
                i += 1
            continue
        start = i
        while i < n and not s[i].isspace() and s[i] != ",":
            i += 1
        url = s[start:i]
        if url and not url.lower().startswith("data:"):
            urls.append(url)
        # If stopped at whitespace (not comma), skip optional width/pixel-density descriptor up to next comma
        while i < n and s[i] != ",":
            i += 1
        if i < n and s[i] == ",":
            i += 1
    return urls


class _HTMLTagExtractor(HTMLParser):
    RAW_TEXT_SKIP_TAGS = {"textarea", "xmp", "title", "script", "style"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: List[Tuple[int, str]] = []
        self.images: List[Tuple[int, str]] = []
        self._skip_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str | None]]) -> None:
        t = tag.lower()
        if self._skip_tag is not None:
            return
        if t in self.RAW_TEXT_SKIP_TAGS:
            self._skip_tag = t
            return
        ln_offset = max(0, self.getpos()[0] - 1)
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        if t == "a":
            href = attr_map.get("href") or attr_map.get("xlink:href")
            if href:
                self.anchors.append((ln_offset, href))
        elif t == "area" and attr_map.get("href"):
            self.anchors.append((ln_offset, attr_map["href"]))
        elif t == "img":
            if attr_map.get("src"):
                self.images.append((ln_offset, attr_map["src"]))
            if attr_map.get("srcset"):
                for url_part in _parse_srcset_urls(attr_map["srcset"]):
                    self.images.append((ln_offset, url_part))
        elif t == "source" and attr_map.get("srcset"):
            for url_part in _parse_srcset_urls(attr_map["srcset"]):
                self.images.append((ln_offset, url_part))
        elif t in ("image", "use"):
            href = attr_map.get("href") or attr_map.get("xlink:href")
            if href:
                self.images.append((ln_offset, href))
        elif t == "object" and attr_map.get("data"):
            self.images.append((ln_offset, attr_map["data"]))
        elif t == "embed" and attr_map.get("src"):
            self.images.append((ln_offset, attr_map["src"]))
        elif t == "video" and attr_map.get("poster"):
            self.images.append((ln_offset, attr_map["poster"]))
        elif t == "input" and attr_map.get("type", "").lower() == "image" and attr_map.get("src"):
            self.images.append((ln_offset, attr_map["src"]))

    def handle_endtag(self, tag: str) -> None:
        if self._skip_tag is not None and tag.lower() == self._skip_tag:
            self._skip_tag = None


def _preprocess_liquid_for_kramdown(body: str) -> str:
    """Normalize lightweight Jekyll Liquid constructs in post bodies before Kramdown rendering."""
    # Strip Liquid comments ({% comment %}...{% endcomment %})
    out = re.sub(r"\{%-?\s*comment\s*-?%\}.*?\{%-?\s*endcomment\s*-?%\}", "", body, flags=re.S)
    # Expand {% post_url YYYY-MM-DD-slug %} to Jekyll's /:year/:month/:day/:title/ URL
    def _rep_post_url(m: re.Match) -> str:
        raw = m.group(1).strip().strip("'\"")
        pm = re.match(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$", raw)
        if pm:
            y, mo, d, slug = pm.groups()
            slug = re.sub(r"-{2,}", "-", slug)
            return f"/{y}/{mo}/{d}/{slug}/"
        return m.group(0)
    out = re.sub(r"\{%-?\s*post_url\s+([^%]+?)\s*-?%\}", _rep_post_url, out)
    # Expand {{ '/path' | relative_url }} or {{ "/path" | relative_url }}
    out = re.sub(
        r"\{\{\s*['\"]([^'\"]+)['\"]\s*\|\s*relative_url\s*\}\}",
        lambda m: m.group(1),
        out,
    )
    return out


def _render_markdown_with_kramdown(body: str) -> str | None:
    """Render Markdown body using the repository's Kramdown GFM parser (identical to Jekyll)."""
    global _KRAMDOWN_RUNNER, _KRAMDOWN_RUNNER_CHECKED
    prepped = _preprocess_liquid_for_kramdown(body)
    key = hashlib.sha256(prepped.encode("utf-8")).hexdigest()
    if key in _KRAMDOWN_CACHE:
        return _KRAMDOWN_CACHE[key]

    ruby_script = (
        'require "kramdown"; require "kramdown-parser-gfm"; '
        'print Kramdown::Document.new(STDIN.read, input: "GFM", hard_wrap: false, auto_ids: true).to_html'
    )
    if not _KRAMDOWN_RUNNER_CHECKED:
        _KRAMDOWN_RUNNER_CHECKED = True
        candidates = [
            (["ruby", "-e", ruby_script], None),
            (["bundle", "exec", "ruby", "-e", ruby_script], str(SCRIPT_REPO_ROOT)),
        ]
        for cmd, cwd in candidates:
            try:
                probe = subprocess.run(
                    cmd, input="probe", capture_output=True, text=True, timeout=15, cwd=cwd
                )
                if probe.returncode == 0 and "<p>probe</p>" in probe.stdout:
                    _KRAMDOWN_RUNNER = (cmd, cwd)  # type: ignore[assignment]
                    break
            except Exception:
                continue

    if _KRAMDOWN_RUNNER is None:
        _KRAMDOWN_CACHE[key] = None
        return None

    cmd, cwd = _KRAMDOWN_RUNNER  # type: ignore[misc]
    try:
        proc = subprocess.run(
            cmd, input=prepped, capture_output=True, text=True, timeout=30, cwd=cwd
        )
        if proc.returncode == 0:
            _KRAMDOWN_CACHE[key] = proc.stdout
            return proc.stdout
    except Exception:
        pass
    _KRAMDOWN_CACHE[key] = None
    return None


def _extract_html_links_and_images_block(block_text: str) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    if "<" not in block_text:
        return [], []
    parser = _HTMLTagExtractor()
    try:
        parser.feed(block_text)
        parser.close()
    except Exception:
        return [], []
    return parser.anchors, parser.images


def _clean_local_asset_ref(raw: str) -> str:
    return raw.split("#", 1)[0].split("?", 1)[0].strip()


def _is_local_illustration_target(raw: str) -> bool:
    """Return True if a link destination targets a local illustration/diagram image asset."""
    if not raw or _normalize_external_url(raw) is not None or raw.lower().startswith(("data:", "mailto:", "#")):
        return False
    clean = _clean_local_asset_ref(raw)
    if not clean:
        return False
    return Path(urllib.parse.unquote(clean)).suffix.lower() in IMAGE_EXTENSIONS


def _extract_body_assets(text: str) -> Tuple[List[str], List[str]]:
    """Return (inline_body_img_refs, all_body_illustration_refs) from rendered Markdown body.

    Prefers the repository's Kramdown GFM renderer so nested/collapsed/shortcut reference links,
    escaped backslashes, wrapped ref labels, `srcset`, inline `<svg><image>`, HTML comments,
    and indented code blocks match Jekyll's exact rendered output.
    """
    _, body, _ = split_front_matter(text)
    rendered_html = _render_markdown_with_kramdown(body)
    if rendered_html is not None:
        html_anchors, html_imgs = _extract_html_links_and_images_block(rendered_html)
        img_refs = [dest for _, dest in html_imgs]
        all_refs = list(img_refs)
        for _, dest in html_anchors:
            if _is_local_illustration_target(dest):
                all_refs.append(dest)
        return img_refs, all_refs

    ref_defs: Dict[str, str] = {}
    body_lines = list(_iter_non_code_body_lines(text))
    for _, _, raw_line in body_lines:
        m_def = REF_DEF_RE.match(raw_line)
        if m_def:
            label = re.sub(r"\s+", " ", m_def.group(1)).strip().lower()
            dest = (m_def.group(2) or m_def.group(3) or "").strip()
            if dest:
                ref_defs[label] = dest

    img_refs = []
    all_refs = []

    for _, _, block_text in _build_body_blocks(body_lines):
        masked = _mask_inline_code(block_text)
        md_links, md_imgs = _extract_inline_md_links_and_images_with_offsets(masked)
        for _, dest in md_imgs:
            img_refs.append(dest)
            all_refs.append(dest)
        for _, dest in md_links:
            if _is_local_illustration_target(dest):
                all_refs.append(dest)

        html_anchors, html_imgs = _extract_html_links_and_images_block(masked)
        for _, dest in html_imgs:
            img_refs.append(dest)
            all_refs.append(dest)
        for _, dest in html_anchors:
            if _is_local_illustration_target(dest):
                all_refs.append(dest)

        for m_ru in IMG_REF_USAGE_RE.finditer(masked):
            ref_key = re.sub(r"\s+", " ", (m_ru.group(2) or m_ru.group(1))).strip().lower()
            if ref_key in ref_defs:
                img_refs.append(ref_defs[ref_key])
                all_refs.append(ref_defs[ref_key])

        for m_sc in IMG_SHORTCUT_RE.finditer(masked):
            ref_key = re.sub(r"\s+", " ", m_sc.group(1)).strip().lower()
            if ref_key in ref_defs:
                img_refs.append(ref_defs[ref_key])
                all_refs.append(ref_defs[ref_key])

        for m_lu in LINK_REF_USAGE_RE.finditer(masked):
            ref_key = re.sub(r"\s+", " ", (m_lu.group(2) or m_lu.group(1))).strip().lower()
            if ref_key in ref_defs and _is_local_illustration_target(ref_defs[ref_key]):
                all_refs.append(ref_defs[ref_key])

    return img_refs, all_refs


def find_referenced_assets(post_path: Path, repo_root: Path) -> List[Tuple[str, Path]]:
    text = post_path.read_text(encoding="utf-8")
    fm, _, _ = split_front_matter(text)
    raw_refs: List[Tuple[str, bool]] = []  # (raw_ref, is_front_matter)

    m_img = re.search(r"^image:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.M)
    if m_img:
        hero_ref = m_img.group(1).strip()
        raw_refs.append((hero_ref, True))
        # `_includes/responsive-image.html` uses case-sensitive `replace: '.png', '.webp'`.
        clean_hero = _clean_local_asset_ref(hero_ref)
        if clean_hero.endswith(".png"):
            webp_ref = clean_hero[:-4] + ".webp"
            unq_webp = urllib.parse.unquote(webp_ref)
            webp_path = repo_root / unq_webp.lstrip("/")
            site_webp = repo_root / "_site" / unq_webp.lstrip("/")
            if webp_path.is_file() or site_webp.is_file():
                raw_refs.append((webp_ref, True))

    _, body_all_refs = _extract_body_assets(text)
    raw_refs.extend((r, False) for r in body_all_refs)

    seen = set()
    resolved: List[Tuple[str, Path]] = []
    for raw, is_fm in raw_refs:
        if _normalize_external_url(raw) is not None or raw.lower().startswith(("data:", "mailto:", "#")):
            continue
        ref = _clean_local_asset_ref(raw)
        if not ref or ref in seen:
            continue
        seen.add(ref)
        unq_ref = urllib.parse.unquote(ref)
        if unq_ref.startswith("/") or is_fm:
            p = repo_root / unq_ref.lstrip("/")
        else:
            p = (post_path.parent / unq_ref).resolve()
        resolved.append((ref, p))
    return resolved


def extract_external_urls(post_path: Path) -> List[Dict]:
    text = post_path.read_text(encoding="utf-8")
    _, body, body_start = split_front_matter(text)
    rendered_html = _render_markdown_with_kramdown(body)

    if rendered_html is not None:
        html_anchors, _ = _extract_html_links_and_images_block(rendered_html)
        rendered_urls = []
        for _, raw_u in html_anchors:
            norm_u = _normalize_external_url(raw_u)
            if norm_u is not None:
                rendered_urls.append(norm_u)
        if not rendered_urls:
            return []

        # Map each rendered URL back to its source line number and section (`body` vs `references`).
        body_lines_raw = body.splitlines()
        section_by_line: Dict[int, str] = {}
        non_fenced_lines: List[Tuple[int, str, str]] = []
        cur_sec = "body"
        fence_char: str | None = None
        fence_len = 0
        ref_def_line_by_url: Dict[str, List[Tuple[int, str]]] = {}
        ref_labels_by_url: Dict[str, List[str]] = {}
        for off, raw_ln in enumerate(body_lines_raw):
            ln_no = body_start + off
            if fence_char is not None:
                if _is_fence_closer(raw_ln, fence_char, fence_len):
                    fence_char = None
                    fence_len = 0
                section_by_line[ln_no] = cur_sec
                continue
            op = _is_fence_opener(raw_ln)
            if op is not None:
                fence_char, fence_len = op
                section_by_line[ln_no] = cur_sec
                continue
            if re.match(r"^\s*##\s+References\b", raw_ln, re.I):
                cur_sec = "references"
            section_by_line[ln_no] = cur_sec
            non_fenced_lines.append((ln_no, cur_sec, raw_ln))
            m_def = REF_DEF_RE.match(raw_ln)
            if m_def and not m_def.group(1).startswith("^"):
                lbl = re.sub(r"\s+", " ", m_def.group(1)).strip().lower()
                dest = _normalize_external_url((m_def.group(2) or m_def.group(3) or "").strip())
                if dest is not None:
                    ref_def_line_by_url.setdefault(dest, []).append((ln_no, cur_sec))
                    ref_labels_by_url.setdefault(dest, []).append(lbl)

        # Build per-URL candidate source line queues from non-fenced lines only (preserving footnote lines)
        cand_queues: Dict[str, List[Tuple[int, str]]] = {}
        for u in set(rendered_urls):
            cands: List[Tuple[int, str]] = []
            u_low = u.lower()
            u_esc_low = u.replace("&", "&amp;").lower()
            u_pr_low = u_low[6:] if u_low.startswith("https://") else ""
            lbls = ref_labels_by_url.get(u, [])
            for ln_no, sec, raw_ln in non_fenced_lines:
                raw_low = raw_ln.lower()
                m_def = REF_DEF_RE.match(raw_ln)
                is_pure_ref_def = bool(m_def and not m_def.group(1).startswith("^"))
                if u_low in raw_low or u_esc_low in raw_low or (u_pr_low and u_pr_low in raw_low):
                    if not is_pure_ref_def:
                        cands.append((ln_no, sec))
                elif lbls and any(f"[{lbl}]" in raw_low for lbl in lbls):
                    if not is_pure_ref_def:
                        cands.append((ln_no, sec))
            if not cands and u in ref_def_line_by_url:
                cands.extend(ref_def_line_by_url[u])
            cand_queues[u] = cands

        occurrences: List[Dict] = []
        used_idx: Dict[str, int] = {}
        for u in rendered_urls:
            q = cand_queues.get(u, [])
            idx_q = used_idx.get(u, 0)
            if idx_q < len(q):
                ln_no, sec = q[idx_q]
                used_idx[u] = idx_q + 1
            elif q:
                ln_no, sec = q[-1]
            else:
                ln_no, sec = body_start, "body"
            occurrences.append({"line": ln_no, "section": sec, "url": u})
        occurrences.sort(key=lambda o: o["line"])
        return occurrences

    body_lines = list(_iter_non_code_body_lines(text))
    occurrences = []
    seen_line_url: set[Tuple[int, str]] = set()

    def record(line_no: int, section: str, raw_url: str, strip_punct: bool = False) -> None:
        cleaned = raw_url.rstrip(".,;:") if strip_punct else raw_url.strip()
        u = _normalize_external_url(cleaned)
        if u is None:
            return
        if (line_no, u) in seen_line_url:
            return
        seen_line_url.add((line_no, u))
        occurrences.append({"line": line_no, "section": section, "url": u})

    ref_def_lines: set[int] = set()
    for line_no, section, raw_line in body_lines:
        m_def = REF_DEF_RE.match(raw_line)
        if m_def:
            ref_def_lines.add(line_no)
            dest = (m_def.group(2) or m_def.group(3) or "").strip()
            record(line_no, section, dest)

    non_def_lines = [(ln, sec, s) for ln, sec, s in body_lines if ln not in ref_def_lines]
    for line_nums, secs, block_text in _build_body_blocks(non_def_lines):
        masked = _mask_inline_code(block_text)
        md_links, _ = _extract_inline_md_links_and_images_with_offsets(masked)
        for off, u in md_links:
            li = min(_offset_to_line_index(masked, off), len(line_nums) - 1)
            record(line_nums[li], secs[li], u)
        for m_auto in AUTOLINK_RE.finditer(masked):
            li = min(_offset_to_line_index(masked, m_auto.start()), len(line_nums) - 1)
            record(line_nums[li], secs[li], m_auto.group(1), strip_punct=True)
        html_anchors, _ = _extract_html_links_and_images_block(masked)
        for li_raw, u in html_anchors:
            li = min(li_raw, len(line_nums) - 1)
            record(line_nums[li], secs[li], u)

    occurrences.sort(key=lambda o: o["line"])
    return occurrences


def check_url(url: str, timeout: int = 15) -> Dict:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "viney-ca-editorial-verifier/2.5"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(131072).decode("utf-8", errors="replace")
            tm = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
            title = unescape(re.sub(r"\s+", " ", tm.group(1))).strip() if tm else ""
            return {
                "url": url,
                "status": "OK",
                "http_code": resp.status,
                "final_url": resp.geturl(),
                "title": title,
            }
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            status = "ACCESS_RESTRICTED"
        else:
            status = "BROKEN_HTTP"
        return {
            "url": url,
            "status": status,
            "http_code": e.code,
            "final_url": getattr(e, "url", url),
            "error": str(e),
        }
    except Exception as e:
        return {
            "url": url,
            "status": "NETWORK_ERROR",
            "http_code": None,
            "final_url": url,
            "error": f"{type(e).__name__}: {e}",
        }


def build_manifest(post_path: Path, repo_root: Path) -> Dict:
    files = {"post": {"ref": str(post_path.name), "sha256": sha256_file(post_path)}}
    assets = []
    for ref, path in find_referenced_assets(post_path, repo_root):
        assets.append({
            "ref": ref,
            "exists": path.exists(),
            "sha256": sha256_file(path) if path.exists() else None,
        })
    files["assets"] = assets
    return files


def _clean_cell(cell: str) -> str:
    return re.sub(r"[`*_]", "", cell).strip()


def _is_escaped_at(s: str, pos: int) -> bool:
    """Return True iff the character at `pos` is preceded by an odd number of backslashes."""
    bs = 0
    j = pos - 1
    while j >= 0 and s[j] == "\\":
        bs += 1
        j -= 1
    return (bs % 2) == 1


def _has_unescaped_pipe(s: str) -> bool:
    for i, ch in enumerate(s):
        if ch == "|" and not _is_escaped_at(s, i):
            return True
    return False


def _split_table_row(line: str) -> List[str]:
    """Split a Markdown pipe-table row on unescaped `|` only (correctly handling `\\\\|`)."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not _is_escaped_at(s, len(s) - 1):
        s = s[:-1]

    cells: List[str] = []
    cur: List[str] = []
    n = len(s)
    i = 0
    while i < n:
        if s[i] == "|" and not _is_escaped_at(s, i):
            cells.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        if s[i] == "\\" and i + 1 < n and s[i + 1] == "|" and not _is_escaped_at(s, i):
            cur.append("|")
            i += 2
            continue
        cur.append(s[i])
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _is_separator_row(line: str) -> bool:
    if not _has_unescaped_pipe(line):
        return False
    cells = _split_table_row(line)
    return len(cells) >= 2 and all(bool(re.match(r"^:?-{1,}:?$", c)) for c in cells)


def _parse_single_verdict_value(raw_val: str, allowed_tokens: Tuple[str, ...]) -> Tuple[str, bool]:
    """Parse a verdict value after the colon strictly (fail-closed on any trailing text or choices)."""
    cleaned = _clean_cell(raw_val).rstrip(".").strip()
    token_pat = "|".join(re.escape(t) for t in allowed_tokens)
    lead_m = re.match(rf"^\s*({token_pat})\b(.*)$", cleaned, re.I)
    if not lead_m:
        return "UNKNOWN", False
    first_tok = lead_m.group(1).upper()
    if cleaned.upper() != first_tok:
        return "AMBIGUOUS", True
    return first_tok, False


def _extract_verdict_value(line: str, kind: str) -> str | None:
    if kind == "final":
        m = FINAL_VERDICT_COLON_INSIDE_BOLD_RE.match(line) or FINAL_VERDICT_PREFIX_RE.match(line)
        return m.group(1) if m else None
    if kind == "evidence":
        if ":" not in line:
            return None
        m = EVIDENCE_VERDICT_PREFIX_RE.match(line)
        return m.group(1) if m else None
    if kind == "editorial":
        if ":" not in line:
            return None
        m = EDITORIAL_VERDICT_PREFIX_RE.match(line)
        return m.group(1) if m else None
    return None


def parse_assessment(assessment_path: Path) -> Dict:
    text = assessment_path.read_text(encoding="utf-8")
    all_lines = text.splitlines()

    # Extract verification-manifest blocks ONLY outside fenced code blocks and reject duplicates
    non_fenced_lines: List[str] = []
    mf_fence_char: str | None = None
    mf_fence_len = 0
    for ln in all_lines:
        if mf_fence_char is not None:
            if _is_fence_closer(ln, mf_fence_char, mf_fence_len):
                mf_fence_char = None
                mf_fence_len = 0
            continue
        op = _is_fence_opener(ln)
        if op is not None:
            mf_fence_char, mf_fence_len = op
            continue
        non_fenced_lines.append(ln)
    non_fenced_text = "\n".join(non_fenced_lines)
    mf_matches = list(re.finditer(r"<!--\s*verification-manifest\s*\n(.*?)\n\s*-->", non_fenced_text, re.S))
    manifest = None
    manifest_error: str | None = None
    if len(mf_matches) > 1:
        manifest_error = f"INVALID_MANIFEST_JSON: found {len(mf_matches)} verification-manifest blocks (expected exactly 1)"
    elif len(mf_matches) == 1:
        try:
            loaded = json.loads(mf_matches[0].group(1))
            if isinstance(loaded, dict):
                manifest = loaded
            else:
                manifest_error = f"INVALID_MANIFEST_JSON: expected JSON object, got {type(loaded).__name__}"
        except json.JSONDecodeError as exc:
            manifest_error = f"INVALID_MANIFEST_JSON: malformed JSON in verification-manifest ({exc})"

    final_matches: List[Tuple[int, str]] = []
    evidence_matches: List[Tuple[int, str]] = []
    editorial_matches: List[Tuple[int, str]] = []
    final_ambig_inline = False
    evidence_ambig_inline = False
    editorial_ambig_inline = False

    has_section_b = False
    in_sec_b_table = False
    section_b_has_status_table = False
    section_b_skip_aux_table = False
    section_b_status_col: int | None = None
    section_b_header_cols: int | None = None
    section_b_data_rows = 0
    section_b_invalid_rows: List[str] = []
    blocking_hits: List[str] = []

    editorial_rows: Dict[str, Dict] = {}
    editorial_table_issues: List[str] = []
    in_editorial_judgements_table = False
    in_sec_a_table = False

    section = "header"
    fence_char: str | None = None
    fence_len = 0
    unclosed_fence_line: int | None = None

    for idx, line in enumerate(all_lines, start=1):
        stripped = line.strip()
        if fence_char is not None:
            if _is_fence_closer(line, fence_char, fence_len):
                fence_char = None
                fence_len = 0
                unclosed_fence_line = None
            continue
        opener = _is_fence_opener(line)
        if opener is not None:
            fence_char, fence_len = opener
            unclosed_fence_line = idx
            continue

        if not stripped:
            in_sec_a_table = False
            in_sec_b_table = False
            section_b_skip_aux_table = False
            section_b_status_col = None
            section_b_header_cols = None
            continue

        if re.match(r"^##\s+(?:Section A|Editorial Notes|Editorial Judgements)", line, re.I):
            section = "A"
            in_editorial_judgements_table = False
            in_sec_a_table = False
            in_sec_b_table = False
            section_b_skip_aux_table = False
            section_b_status_col = None
            section_b_header_cols = None
            continue
        if re.match(r"^##\s+(?:Section B|Verification Report|Claim-Level Verification)", line, re.I):
            section = "B"
            has_section_b = True
            section_b_status_col = None
            section_b_header_cols = None
            section_b_skip_aux_table = False
            in_editorial_judgements_table = False
            in_sec_a_table = False
            in_sec_b_table = False
            continue
        if re.match(r"^##\s+(?:Section C|Revision Integrity)", line, re.I):
            section = "C"
            in_editorial_judgements_table = False
            in_sec_a_table = False
            in_sec_b_table = False
            section_b_skip_aux_table = False
            section_b_status_col = None
            section_b_header_cols = None
            continue
        if re.match(r"^##\s+", line):
            section = "other"
            in_editorial_judgements_table = False
            in_sec_a_table = False
            in_sec_b_table = False
            section_b_skip_aux_table = False
            section_b_status_col = None
            section_b_header_cols = None
            continue

        if section == "A" and re.match(r"^###\s+Editorial\s+Judgements", line, re.I):
            in_editorial_judgements_table = True
            in_sec_a_table = False
            continue
        if section == "A" and re.match(r"^###\s+", line):
            in_editorial_judgements_table = False
            in_sec_a_table = False
            continue
        if section == "B" and re.match(r"^###\s+", line):
            in_sec_b_table = False
            section_b_skip_aux_table = False
            section_b_status_col = None
            section_b_header_cols = None
            continue

        fv = _extract_verdict_value(line, "final")
        if fv is not None:
            tok, is_amb = _parse_single_verdict_value(fv, ("PUBLISH", "REVISE"))
            if is_amb:
                final_ambig_inline = True
                final_matches.append((idx, "AMBIGUOUS"))
            else:
                final_matches.append((idx, tok))

        ev = _extract_verdict_value(line, "evidence")
        if ev is not None:
            tok, is_amb = _parse_single_verdict_value(ev, ("PASS", "FAIL"))
            if is_amb:
                evidence_ambig_inline = True
                evidence_matches.append((idx, "AMBIGUOUS"))
            else:
                evidence_matches.append((idx, tok))

        edv = _extract_verdict_value(line, "editorial")
        if edv is not None:
            tok, is_amb = _parse_single_verdict_value(edv, ("PASS", "FAIL"))
            if is_amb:
                editorial_ambig_inline = True
                editorial_matches.append((idx, "AMBIGUOUS"))
            else:
                editorial_matches.append((idx, tok))

        has_unescaped_pipe = _has_unescaped_pipe(stripped)
        next_is_sep = idx < len(all_lines) and _is_separator_row(all_lines[idx])

        # Parse Section A Editorial Judgements table
        if section == "A" and (stripped.startswith("|") or (has_unescaped_pipe and (in_sec_a_table or next_is_sep))):
            if _is_separator_row(stripped):
                in_sec_a_table = True
                continue
            cells = _split_table_row(stripped)
            dim_cell = _clean_cell(cells[0]) if cells else ""
            if not in_sec_a_table and re.match(r"^Dimension$", dim_cell, re.I):
                in_editorial_judgements_table = True
                in_sec_a_table = True
                continue
            in_sec_a_table = True

            matched_key = None
            for key, pat in REQUIRED_EDITORIAL_DIMENSIONS:
                if pat.search(dim_cell):
                    matched_key = key
                    break

            if matched_key is not None:
                if len(cells) < 3:
                    st_raw = _clean_cell(cells[1]) if len(cells) >= 2 else ""
                    st_parsed = _match_editorial_status(st_raw)
                    editorial_table_issues.append(
                        f"Line {idx}: malformed editorial judgement row for '{matched_key}' "
                        f"(expected 3 columns: Dimension | Status | Reason & Evidence, found {len(cells)})"
                    )
                    if matched_key in editorial_rows:
                        editorial_table_issues.append(f"Line {idx}: duplicate editorial dimension '{matched_key}'")
                        if st_parsed in ("FAIL", "INVALID"):
                            editorial_rows[matched_key]["status"] = "FAIL"
                    else:
                        editorial_rows[matched_key] = {
                            "line": idx,
                            "dimension": dim_cell,
                            "status": "FAIL" if st_parsed == "FAIL" else "INVALID",
                            "reason": "",
                        }
                    continue

                status_cell = _clean_cell(cells[1])
                reason_cell = _clean_cell(cells[2])
                st = _match_editorial_status(status_cell)

                if matched_key in editorial_rows:
                    editorial_table_issues.append(f"Line {idx}: duplicate editorial dimension '{matched_key}'")
                    if st in ("FAIL", "INVALID") or editorial_rows[matched_key]["status"] in ("FAIL", "INVALID"):
                        editorial_rows[matched_key]["status"] = "FAIL"
                else:
                    editorial_rows[matched_key] = {
                        "line": idx,
                        "dimension": dim_cell,
                        "status": st,
                        "reason": reason_cell,
                    }

                if st == "INVALID":
                    editorial_table_issues.append(
                        f"Line {idx}: invalid or ambiguous editorial status '{status_cell}' for '{matched_key}' "
                        "(expected single PASS, FAIL, or N/A)"
                    )
                elif len(reason_cell) < MIN_REASON_CHARS or reason_cell.lower() in {
                    "ok", "good", "pass", "fail", "n/a", "none", "tbd", "-",
                }:
                    editorial_table_issues.append(
                        f"Line {idx}: editorial dimension '{matched_key}' ({st}) lacks concrete reason & evidence"
                    )
            elif in_editorial_judgements_table:
                if len(cells) < 3:
                    editorial_table_issues.append(
                        f"Line {idx}: malformed row in Editorial Judgements table (found {len(cells)} column(s))"
                    )
                else:
                    status_cell = _clean_cell(cells[1])
                    st = _match_editorial_status(status_cell)
                    if st == "FAIL":
                        editorial_table_issues.append(
                            f"Line {idx}: failed editorial judgement row '{dim_cell}'"
                        )
                    elif st == "INVALID":
                        editorial_table_issues.append(
                            f"Line {idx}: invalid or ambiguous editorial status '{status_cell}' in row '{dim_cell}'"
                        )

        # Parse Section B Verification Report table rows
        if section == "B" and (stripped.startswith("|") or (has_unescaped_pipe and (in_sec_b_table or next_is_sep))):
            if _is_separator_row(stripped):
                in_sec_b_table = True
                continue
            cells = _split_table_row(stripped)
            cleaned_cells = [_clean_cell(c) for c in cells]

            if not in_sec_b_table:
                in_sec_b_table = True
                section_b_skip_aux_table = False
                header_status_indices = [
                    i for i, c in enumerate(cleaned_cells) if re.match(r"^(?:verification\s+)?status$", c, re.I)
                ]
                if len(header_status_indices) > 1:
                    section_b_has_status_table = True
                    section_b_invalid_rows.append(
                        f"Line {idx}: duplicate Status columns in Section B table (indices {header_status_indices})"
                    )
                    section_b_status_col = header_status_indices[0]
                    section_b_header_cols = len(cleaned_cells)
                    continue
                if len(header_status_indices) == 1:
                    section_b_has_status_table = True
                    section_b_status_col = header_status_indices[0]
                    section_b_header_cols = len(cleaned_cells)
                    continue
                # Auxiliary non-Status table (e.g., summary/corrective actions) after a valid Status table
                if section_b_has_status_table and next_is_sep:
                    section_b_skip_aux_table = True
                    continue

            if section_b_skip_aux_table:
                # Never allow blocking statuses (exact, qualified, delimited, negated, or FAIL) to hide in secondary Section B tables
                _aux_blk_lead = re.compile(
                    r"^(?:(?:\u26a0\ufe0f?|❌)\s*)?(NEEDS-LINK|LINK-UNCHECKED|SOURCE-MISMATCH|"
                    r"NEEDS-AUTHOR-CONFIRM|UNVERIFIED|CONTRADICTED|STALE-VERDICT|FAIL)\b",
                    re.I,
                )
                _aux_blk_delim = re.compile(
                    r"[/|]\s*(?:(?:\u26a0\ufe0f?|❌)\s*)?(NEEDS-LINK|LINK-UNCHECKED|SOURCE-MISMATCH|"
                    r"NEEDS-AUTHOR-CONFIRM|UNVERIFIED|CONTRADICTED|STALE-VERDICT|FAIL)\b",
                    re.I,
                )
                _aux_blk_neg = re.compile(r"^NOT\s+VERIFIED-", re.I)
                for c_cell in cleaned_cells:
                    m_aux_blk = (
                        EXACT_BLOCKING_STATUS_RE.match(c_cell)
                        or _aux_blk_lead.match(c_cell)
                        or _aux_blk_delim.search(c_cell)
                    )
                    if m_aux_blk:
                        blocking_hits.append(f"Line {idx}: {m_aux_blk.group(1).upper()}")
                    elif _aux_blk_neg.match(c_cell):
                        blocking_hits.append(f"Line {idx}: {c_cell}")
                continue

            section_b_data_rows += 1
            if section_b_header_cols is not None and len(cleaned_cells) != section_b_header_cols:
                section_b_invalid_rows.append(
                    f"Line {idx}: malformed Section B row (expected {section_b_header_cols} columns, found {len(cleaned_cells)})"
                )
                continue
            if section_b_status_col is not None:
                if section_b_status_col >= len(cleaned_cells):
                    section_b_invalid_rows.append(
                        f"Line {idx}: malformed Section B row (missing Status column at index {section_b_status_col})"
                    )
                    continue
                status_text = cleaned_cells[section_b_status_col]
            else:
                status_text = cleaned_cells[-1] if cleaned_cells else ""

            if not status_text:
                section_b_invalid_rows.append(f"Line {idx}: blank Section B Status cell")
                continue

            m_blk = EXACT_BLOCKING_STATUS_RE.match(status_text)
            if m_blk:
                blocking_hits.append(f"Line {idx}: {m_blk.group(1)}")
                continue

            if EXACT_VALID_STATUS_RE.match(status_text):
                continue

            section_b_invalid_rows.append(
                f"Line {idx}: unrecognised or ambiguous Section B Status '{status_text}'"
            )

    def resolve_verdict(matches: List[Tuple[int, str]], inline_ambig: bool) -> Tuple[str, bool]:
        if inline_ambig:
            return "AMBIGUOUS", True
        if not matches:
            return "UNKNOWN", False
        distinct = {v for _, v in matches}
        if len(distinct) > 1:
            return "AMBIGUOUS", True
        return matches[0][1], False

    final_verdict, final_ambig = resolve_verdict(final_matches, final_ambig_inline)
    evidence_verdict, evidence_ambig = resolve_verdict(evidence_matches, evidence_ambig_inline)
    editorial_verdict, editorial_ambig = resolve_verdict(editorial_matches, editorial_ambig_inline)

    return {
        "manifest": manifest,
        "manifest_error": manifest_error,
        "unclosed_fence_line": unclosed_fence_line,
        "final_verdict": final_verdict,
        "final_ambiguous": final_ambig,
        "final_matches": final_matches,
        "evidence_verdict": evidence_verdict,
        "evidence_ambiguous": evidence_ambig,
        "evidence_matches": evidence_matches,
        "editorial_verdict": editorial_verdict,
        "editorial_ambiguous": editorial_ambig,
        "editorial_matches": editorial_matches,
        "has_section_b": has_section_b,
        "section_b_data_rows": section_b_data_rows,
        "section_b_invalid_rows": section_b_invalid_rows,
        "blocking_hits": blocking_hits,
        "editorial_rows": editorial_rows,
        "editorial_table_issues": editorial_table_issues,
    }


def find_chrome_binary(override: str | None = None) -> str | None:
    if override is not None:
        p = Path(override)
        return str(p) if override and p.is_file() else None
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return str(c)
    return None


def _resolve_site_url_path(raw: str, url_path: str | None = None) -> str:
    clean = urllib.parse.unquote(_clean_local_asset_ref(raw))
    if not clean:
        return ""
    if clean.startswith("/"):
        return posixpath.normpath(clean)
    if url_path:
        base = url_path if url_path.endswith("/") else (url_path + "/")
        return posixpath.normpath(posixpath.join(base, clean))
    return posixpath.normpath("/" + clean.lstrip("./"))


def _figure_href_matches_src(href: str, src: str, url_path: str | None = None) -> bool:
    """Return True if href targets the exact same diagram asset or an explicit image full-size variant."""
    h_clean = _resolve_site_url_path(href, url_path)
    s_clean = _resolve_site_url_path(src, url_path)
    if not h_clean or not s_clean:
        return False
    if h_clean == s_clean:
        return True
    hp, sp = Path(urllib.parse.unquote(h_clean)), Path(urllib.parse.unquote(s_clean))
    if hp.parent != sp.parent:
        return False
    if hp.suffix.lower() not in IMAGE_EXTENSIONS:
        return False
    if hp.stem == sp.stem:
        return True
    return any(hp.stem == f"{sp.stem}{suffix}" for suffix in FULL_SIZE_STEM_SUFFIXES)


def infer_built_url_path(post_path: Path) -> str | None:
    text = post_path.read_text(encoding="utf-8")
    fm, _, _ = split_front_matter(text)
    m_file = re.match(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$", post_path.stem)
    if not m_file:
        return None
    y, mo, d, file_slug = m_file.groups()
    m_fm_date = re.search(r"^date:\s*['\"]?(\d{4})-(\d{2})-(\d{2})\b", fm, re.M)
    if m_fm_date:
        y, mo, d = m_fm_date.groups()
    m_slug = re.search(r"^slug:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.M)
    slug = m_slug.group(1).strip() if m_slug else re.sub(r"-{2,}", "-", file_slug)
    return f"/{y}/{mo}/{d}/{slug}/"


def _rel_display(path: Path, base: Path | None) -> str:
    if base is not None:
        try:
            return str(path.relative_to(base))
        except ValueError:
            pass
    return path.name


def _normalize_tokens(text: str) -> List[str]:
    norm = unicodedata.normalize("NFKC", text).lower()
    norm = (
        norm.replace("\u2212", "-")
        .replace("\u2264", "<=")
        .replace("\u2265", ">=")
        .replace("\u2260", "!=")
    )
    norm = re.sub(r"(?:^|(?<=[\s(\[{=,:;]))([+-])\s+(?=\d)", r"\1", norm)
    return re.findall(r"[+-]?\w+|[<>=!%]+", norm)


def _normalize_heading(text: str) -> str:
    return " ".join(_normalize_tokens(text))


_ALLOWED_ARTICLE_CHILD_CLASSES = {
    "article-header",
    "article-hero-image",
    "article-meta",
    "article-divider",
    "toc-container",
    "article-content",
    "explore-more",
    "share-section",
}


class _DOMContentExtractor(HTMLParser):
    """Extract ordered prose tokens, code-block tokens, headings, local images, and (href, text) links."""

    VOID_TAGS = {
        "img", "br", "hr", "meta", "link", "input", "source",
        "area", "base", "col", "embed", "param", "track", "wbr",
    }

    def __init__(self, scoped_to_article_content: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.scoped = scoped_to_article_content
        self.in_title_tag = False
        self.title_tag_parts: List[str] = []
        self.in_h1 = False
        self.h1_parts: List[str] = []

        self.has_primary_article = False
        self.in_primary_article = False
        self.article_depth = 0
        self.unexpected_article_children: List[str] = []

        self.has_hero_figure = False
        self.hero_figure_count = 0
        self.in_hero = False
        self.hero_depth = 0
        self.hero_imgs: List[str] = []
        self.hero_sources: List[str] = []
        self.hero_anchors: List[str] = []

        self.article_content_count = 0
        self.has_article_content = False
        self.in_content = not scoped_to_article_content
        self.content_depth = 0
        self.in_body = not scoped_to_article_content
        self.skip_depth = 0
        self._raw_skip_tag: str | None = None
        self.in_pre = False
        self.in_heading = False
        self.cur_heading: List[str] = []
        self.in_anchor = False
        self.cur_anchor_href = ""
        self.cur_anchor_text: List[str] = []

        self.prose_tokens: List[str] = []
        self.code_tokens: List[str] = []
        self.headings: List[str] = []
        self.local_imgs: List[str] = []
        self.links: List[Tuple[str, Tuple[str, ...]]] = []

    def _record_local_img(self, raw: str) -> None:
        clean = _clean_local_asset_ref(raw)
        if clean and _normalize_external_url(clean) is None and not clean.lower().startswith("data:"):
            self.local_imgs.append(clean)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str | None]]) -> None:
        t = tag.lower()
        if self._raw_skip_tag is not None:
            return
        if t in ("textarea", "xmp"):
            self._raw_skip_tag = t
            return
        am = {k.lower(): (v or "") for k, v in attrs}
        classes = set(am.get("class", "").split())

        if self.scoped:
            if t == "title":
                self.in_title_tag = True
            if t == "h1":
                self.in_h1 = True
            if t == "body":
                self.in_body = True
            if t == "article" and not self.has_primary_article:
                self.has_primary_article = True
                self.in_primary_article = True
                self.article_depth = 1
                return
            if self.in_primary_article:
                if self.article_depth == 1:
                    is_known = (
                        t in ("header", "footer", "hr", "nav")
                        or bool(classes & _ALLOWED_ARTICLE_CHILD_CLASSES)
                    )
                    if not is_known:
                        cls_str = "." + ".".join(sorted(classes)) if classes else ""
                        self.unexpected_article_children.append(f"<{t}{cls_str}>")
                if t not in self.VOID_TAGS:
                    self.article_depth += 1

            if t == "figure" and "article-hero-image" in classes:
                self.has_hero_figure = True
                self.hero_figure_count += 1
                self.in_hero = True
                self.hero_depth = 1
                return
            if t == "div" and "article-content" in classes:
                self.article_content_count += 1
                self.has_article_content = True
                self.in_content = True
                self.content_depth = 1
                return

            if self.in_hero:
                if t not in self.VOID_TAGS:
                    self.hero_depth += 1
                if t == "img":
                    if am.get("src"):
                        self.hero_imgs.append(_clean_local_asset_ref(am["src"]))
                    if am.get("srcset"):
                        parsed_ss = _parse_srcset_urls(am["srcset"])
                        if parsed_ss:
                            for up in parsed_ss:
                                self.hero_sources.append(_clean_local_asset_ref(up))
                        else:
                            self.hero_sources.append(am["srcset"].strip())
                elif t == "source" and am.get("srcset"):
                    for up in _parse_srcset_urls(am["srcset"]):
                        self.hero_sources.append(_clean_local_asset_ref(up))
                elif t in ("image", "use"):
                    href = am.get("href") or am.get("xlink:href") or ""
                    if href:
                        self.hero_imgs.append(_clean_local_asset_ref(href))
                elif t in ("a", "area"):
                    href = am.get("href") or am.get("xlink:href") or ""
                    if href:
                        self.hero_anchors.append(href.strip())
                return

        if not self.in_content:
            return

        if self.scoped and t not in self.VOID_TAGS:
            self.content_depth += 1
        if t in ("script", "style"):
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        if t == "pre":
            self.in_pre = True
        elif t in ("h2", "h3", "h4", "h5", "h6"):
            self.in_heading = True
            self.cur_heading = []
        elif t == "a":
            self.in_anchor = True
            self.cur_anchor_href = (am.get("href") or am.get("xlink:href") or "").strip()
            self.cur_anchor_text = []
        elif t == "area" and am.get("href"):
            self.links.append((am["href"].strip(), ()))
        elif t == "img":
            if am.get("src"):
                self._record_local_img(am["src"])
            if am.get("srcset"):
                for up in _parse_srcset_urls(am["srcset"]):
                    self._record_local_img(up)
        elif t == "source" and am.get("srcset"):
            for up in _parse_srcset_urls(am["srcset"]):
                self._record_local_img(up)
        elif t in ("image", "use"):
            href = am.get("href") or am.get("xlink:href") or ""
            if href:
                self._record_local_img(href)
        elif t == "object" and am.get("data"):
            self._record_local_img(am["data"])
        elif t == "embed" and am.get("src"):
            self._record_local_img(am["src"])
        elif t == "video" and am.get("poster"):
            self._record_local_img(am["poster"])
        elif t == "input" and am.get("type", "").lower() == "image" and am.get("src"):
            self._record_local_img(am["src"])

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._raw_skip_tag is not None:
            if t == self._raw_skip_tag:
                self._raw_skip_tag = None
            return
        if self.scoped:
            if t == "title":
                self.in_title_tag = False
            elif t == "h1":
                self.in_h1 = False
            elif t == "body":
                self.in_body = False
            if self.in_primary_article and t not in self.VOID_TAGS:
                self.article_depth -= 1
                if self.article_depth <= 0:
                    self.in_primary_article = False
            if self.in_hero and t not in self.VOID_TAGS:
                self.hero_depth -= 1
                if self.hero_depth <= 0:
                    self.in_hero = False
                return

        if not self.in_content:
            return

        if t in ("script", "style"):
            if self.skip_depth > 0:
                self.skip_depth -= 1
        elif self.skip_depth == 0:
            if t == "pre":
                self.in_pre = False
            elif t in ("h2", "h3", "h4", "h5", "h6") and self.in_heading:
                h = _normalize_heading("".join(self.cur_heading))
                if h:
                    self.headings.append(h)
                self.in_heading = False
            elif t == "a" and self.in_anchor:
                self.links.append((self.cur_anchor_href, tuple(_normalize_tokens("".join(self.cur_anchor_text)))))
                self.in_anchor = False

        if self.scoped and t not in self.VOID_TAGS:
            self.content_depth -= 1
            if self.content_depth <= 0:
                self.in_content = False

    def handle_data(self, data: str) -> None:
        if self.scoped:
            if self.in_title_tag:
                self.title_tag_parts.append(data)
            if self.in_h1:
                self.h1_parts.append(data)
        if not self.in_content or self.skip_depth > 0:
            return
        toks = _normalize_tokens(data)
        if self.in_pre:
            self.code_tokens.extend(toks)
        else:
            self.prose_tokens.extend(toks)
        if self.in_heading:
            self.cur_heading.append(data)
        if self.in_anchor:
            self.cur_anchor_text.append(data)


def _normalize_link_pair(href: str, text_toks: Tuple[str, ...]) -> Tuple[str, Tuple[str, ...]]:
    norm_ext = _normalize_external_url(href)
    if norm_ext is not None:
        return (norm_ext.rstrip("/"), text_toks)
    return (href.strip(), text_toks)


def _verify_built_html_matches_source(post_path: Path, built_index: Path, built_disp: str) -> List[str]:
    """Verify that built HTML strictly matches the reviewed Markdown source and revision.

    Renders the Markdown source with the repository's Kramdown GFM parser and compares ordered
    visible prose tokens, ordered `<pre><code>` tokens, ordered headings, ordered local images,
    ordered `(href, text)` links, title, hero `<figure>`, and `<article>` structure against `_site`.
    """
    errors: List[str] = []
    post_text = post_path.read_text(encoding="utf-8")
    fm, body, _ = split_front_matter(post_text)
    html_text = built_index.read_text(encoding="utf-8", errors="replace")

    site_dom = _DOMContentExtractor(scoped_to_article_content=True)
    site_dom.feed(html_text)
    site_dom.close()

    # 1. Title parity (reject mismatch or pages lacking both <h1> and <title>)
    m_title = re.search(r"^title:\s*(.+)$", fm, re.M)
    if m_title:
        raw_title = m_title.group(1).strip()
        if (raw_title.startswith('"') and raw_title.endswith('"')) or (
            raw_title.startswith("'") and raw_title.endswith("'")
        ):
            raw_title = raw_title[1:-1]
        exp_title_norm = _normalize_heading(raw_title)
        h1_norm = _normalize_heading("".join(site_dom.h1_parts))
        title_tag_norm = _normalize_heading("".join(site_dom.title_tag_parts))
        if exp_title_norm:
            if h1_norm and h1_norm != exp_title_norm:
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): built <h1> does not match post title in {built_disp}"
                )
            elif not h1_norm and title_tag_norm and not (
                title_tag_norm == exp_title_norm or title_tag_norm.startswith(exp_title_norm + " ")
            ):
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): built <title> does not match post title in {built_disp}"
                )
            elif not h1_norm and not title_tag_norm:
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): built HTML ({built_disp}) lacks both <h1> and <title> matching post title"
                )

    # 2. Hero figure & image parity (unconditional when front matter defines image:)
    m_hero = re.search(r"^image:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.M)
    if m_hero:
        exp_hero = _clean_local_asset_ref(m_hero.group(1).strip())
        if not site_dom.has_hero_figure or site_dom.hero_figure_count != 1:
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): front-matter hero image ({exp_hero}) requires exactly 1 figure.article-hero-image in {built_disp} (found {site_dom.hero_figure_count})"
            )
        else:
            if site_dom.hero_imgs != [exp_hero]:
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): built hero image(s) {site_dom.hero_imgs} do not exactly match front matter [{exp_hero}] in {built_disp}"
                )
            if site_dom.hero_anchors:
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): unexpected anchor(s) {site_dom.hero_anchors} inside hero figure in {built_disp}"
                )
            if exp_hero.endswith(".png"):
                exp_webp = exp_hero[:-4] + ".webp"
                if site_dom.hero_sources and site_dom.hero_sources != [exp_webp]:
                    errors.append(
                        f"STALE_BUILD (HTML_SOURCE_MISMATCH): built hero <source> {site_dom.hero_sources} does not match expected [{exp_webp}] in {built_disp}"
                    )
            elif site_dom.hero_sources:
                errors.append(
                    f"STALE_BUILD (HTML_SOURCE_MISMATCH): unexpected hero <source> {site_dom.hero_sources} for non-PNG hero {exp_hero} in {built_disp}"
                )

    # 3. Guard against injected sibling blocks outside .article-content inside <article>
    if not site_dom.has_article_content:
        errors.append(
            f"STALE_BUILD (HTML_SOURCE_MISMATCH): built HTML ({built_disp}) lacks <div class=\"article-content\">"
        )
        return errors
    if site_dom.article_content_count > 1:
        errors.append(
            f"STALE_BUILD (HTML_SOURCE_MISMATCH): built HTML ({built_disp}) contains {site_dom.article_content_count} .article-content blocks (expected 1)"
        )
    if site_dom.unexpected_article_children:
        errors.append(
            f"STALE_BUILD (HTML_SOURCE_MISMATCH): built <article> in {built_disp} contains unexpected sibling element(s) outside .article-content: {', '.join(site_dom.unexpected_article_children[:3])}"
        )

    # 4. Authoritative Kramdown GFM comparison (ordered prose, ordered code blocks, headings, images, links)
    rendered_src = _render_markdown_with_kramdown(body)
    if rendered_src is not None:
        src_dom = _DOMContentExtractor(scoped_to_article_content=False)
        src_dom.feed(rendered_src)
        src_dom.close()

        if src_dom.local_imgs != site_dom.local_imgs:
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): built local body images {site_dom.local_imgs} "
                f"do not match reviewed source {src_dom.local_imgs} in {built_disp}"
            )
        if src_dom.headings != site_dom.headings:
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): built headings in {built_disp} do not match reviewed source "
                f"(source={src_dom.headings[:3]}, built={site_dom.headings[:3]})"
            )
        src_links = [_normalize_link_pair(h, t) for h, t in src_dom.links]
        site_links = [_normalize_link_pair(h, t) for h, t in site_dom.links]
        if src_links != site_links:
            src_only = [x for x in src_links if x not in site_links][:2]
            site_only = [x for x in site_links if x not in src_links][:2]
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): built links in {built_disp} do not match reviewed source "
                f"(source_only={src_only}, built_only={site_only})"
            )
        if src_dom.prose_tokens != site_dom.prose_tokens:
            diff_pos = next(
                (i for i, (a, b) in enumerate(zip(src_dom.prose_tokens, site_dom.prose_tokens)) if a != b),
                min(len(src_dom.prose_tokens), len(site_dom.prose_tokens)),
            )
            src_snip = " ".join(src_dom.prose_tokens[max(0, diff_pos - 2) : diff_pos + 4])
            site_snip = " ".join(site_dom.prose_tokens[max(0, diff_pos - 2) : diff_pos + 4])
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): built prose in {built_disp} diverges from reviewed source "
                f"at token {diff_pos} (source='{src_snip}' vs built='{site_snip}'); "
                "run 'bundle exec jekyll build' before '--check-layout'"
            )
        if src_dom.code_tokens != site_dom.code_tokens:
            diff_pos = next(
                (i for i, (a, b) in enumerate(zip(src_dom.code_tokens, site_dom.code_tokens)) if a != b),
                min(len(src_dom.code_tokens), len(site_dom.code_tokens)),
            )
            src_snip = " ".join(src_dom.code_tokens[max(0, diff_pos - 2) : diff_pos + 4])
            site_snip = " ".join(site_dom.code_tokens[max(0, diff_pos - 2) : diff_pos + 4])
            errors.append(
                f"STALE_BUILD (HTML_SOURCE_MISMATCH): built code block(s) in {built_disp} diverge from reviewed source "
                f"at token {diff_pos} (source='{src_snip}' vs built='{site_snip}'); "
                "run 'bundle exec jekyll build' before '--check-layout'"
            )
        return errors

    # Fail closed if Ruby/Kramdown GFM is unavailable (never silently downgrade HTML identity verification)
    errors.append(
        "KRAMDOWN_UNAVAILABLE: Ruby/kramdown-parser-gfm renderer is unavailable; "
        "cannot verify source-to-rendered-HTML identity"
    )
    return errors


def check_built_layout(
    post_path: Path,
    site_dir: Path,
    repo_root: Path | None = None,
    built_url_path: str | None = None,
    viewports: Tuple[int, ...] = (320, 390, 1280),
    chrome_bin: str | None = None,
) -> Tuple[Dict, List[str], List[str]]:
    """Measure the actual built full page at phone (320, 390) and desktop (1280) widths.

    Verifies source-to-rendered-HTML identity, asset SHA-256 parity, and build freshness,
    checks ancestor visibility (`opacity: 0`, `overflow-x`/`overflow-y`), inspects both
    `figure.article-chart` and inline Markdown/HTML diagrams, and fails closed if Chrome
    cannot run.
    """
    errors: List[str] = []
    warnings: List[str] = []
    url_path = built_url_path or infer_built_url_path(post_path)
    if not url_path:
        errors.append("LAYOUT_CHECK_ERROR: could not infer built URL path from post filename")
        return {}, errors, warnings

    built_index = site_dir / url_path.strip("/") / "index.html"
    built_disp = _rel_display(built_index, repo_root or site_dir.parent)
    if not built_index.is_file():
        errors.append(f"LAYOUT_CHECK_ERROR: built HTML not found at {built_disp} (run 'bundle exec jekyll build' first)")
        return {}, errors, warnings

    # Stale-build guard 1: mtime + built-asset existence & SHA-256 parity
    built_mtime = built_index.stat().st_mtime
    if post_path.stat().st_mtime > built_mtime:
        errors.append(
            f"STALE_BUILD: built HTML ({built_disp}) is older than post source ({post_path.name}); "
            "run 'bundle exec jekyll build' before '--check-layout'"
        )
        return {"url_path": url_path, "stale_build": True}, errors, warnings
    if repo_root is not None:
        for ref, asset_path in find_referenced_assets(post_path, repo_root):
            if asset_path.is_file():
                if asset_path.stat().st_mtime > built_mtime:
                    errors.append(
                        f"STALE_BUILD: built HTML ({built_disp}) is older than referenced illustration ({ref}); "
                        "run 'bundle exec jekyll build' before '--check-layout'"
                    )
                    return {"url_path": url_path, "stale_build": True}, errors, warnings
                # Resolve ref relative to the built page's URL path (matching browser resolution)
                resolved_site_ref = urllib.parse.unquote(_resolve_site_url_path(ref, url_path))
                built_asset = site_dir / resolved_site_ref.lstrip("/")
                if not built_asset.is_file():
                    errors.append(
                        f"STALE_BUILD: referenced illustration ({ref}) missing from _site at {resolved_site_ref}; "
                        "run 'bundle exec jekyll build' before '--check-layout'"
                    )
                    return {"url_path": url_path, "stale_build": True}, errors, warnings
                if sha256_file(built_asset) != sha256_file(asset_path):
                    errors.append(
                        f"STALE_BUILD: built illustration ({ref}) in _site differs from source file; "
                        "run 'bundle exec jekyll build' before '--check-layout'"
                    )
                    return {"url_path": url_path, "stale_build": True}, errors, warnings

    # Stale-build guard 2: direct source-to-rendered-HTML identity verification
    identity_errs = _verify_built_html_matches_source(post_path, built_index, built_disp)
    if identity_errs:
        errors.extend(identity_errs)
        return {"url_path": url_path, "stale_build": True, "source_mismatch": True}, errors, warnings

    chrome = find_chrome_binary(chrome_bin)
    if not chrome:
        errors.append(
            "LAYOUT_CHECK_UNAVAILABLE: --check-layout was explicitly requested, "
            "but no usable headless Chrome/Chromium binary could be found"
        )
        return {"available": False, "url_path": url_path}, errors, warnings

    iframe_tags = "\n".join(
        f'<iframe id="f{w}" width="{w}" height="900" src="{url_path}"></iframe>' for w in viewports
    )
    ids_js = json.dumps([f"f{w}" for w in viewports])
    harness = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body {{ margin: 0; padding: 0; }}
iframe {{ border: 0; display: block; }}
</style></head><body>
{iframe_tags}
<pre id="out">PENDING</pre>
<script>
const ids = {ids_js};
let loaded = 0;
function isVisible(win, el) {{
  if (!el) return false;
  const r = el.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0) return false;
  let cur = el;
  while (cur && cur.nodeType === 1) {{
    const st = win.getComputedStyle(cur);
    if (st.display === "none" || st.visibility === "hidden" || st.visibility === "collapse") return false;
    if (parseFloat(st.opacity) === 0) return false;
    if (cur !== el) {{
      const clipsX = st.overflowX === "hidden" || st.overflowX === "clip";
      const clipsY = st.overflowY === "hidden" || st.overflowY === "clip";
      if (clipsX || clipsY) {{
        const ar = cur.getBoundingClientRect();
        if ((clipsX && ar.width <= 0) || (clipsY && ar.height <= 0)) return false;
      }}
    }}
    cur = cur.parentElement;
  }}
  return true;
}}
function isDiagramImg(img, inChartFigure) {{
  if (inChartFigure) return true;
  const raw = (img && img.getAttribute("src")) || "";
  const clean = raw.split("#")[0].split("?")[0].toLowerCase();
  return clean.includes("/assets/charts/") || clean.endsWith(".svg");
}}
function measure() {{
  const res = {{}};
  for (const id of ids) {{
    const f = document.getElementById(id);
    const d = f.contentDocument;
    const win = f.contentWindow;
    const de = d.documentElement;
    const cw = de.clientWidth;
    const sw = de.scrollWidth;
    const offenders = [];
    const root = d.querySelector(".article-content") || d.body;
    for (const el of root.querySelectorAll("*")) {{
      if (el.closest("pre")) continue;
      const r = el.getBoundingClientRect();
      if (r.right > cw + 1) {{
        offenders.push({{tag: el.tagName, right: Math.round(r.right), text: (el.textContent || "").trim().slice(0, 48)}});
      }}
    }}
    const seenImgs = new Set();
    const figs = [];
    function collectEntry(img, container, inChartFigure) {{
      const linkEls = [];
      const seenLinks = new Set();
      const wrapA = img ? img.closest("a[href]") : null;
      if (wrapA) {{
        seenLinks.add(wrapA);
        linkEls.push(wrapA);
      }}
      if (container) {{
        for (const a of container.querySelectorAll("a[href]")) {{
          if (!seenLinks.has(a)) {{
            seenLinks.add(a);
            linkEls.push(a);
          }}
        }}
      }}
      const links = linkEls.map(a => ({{
        href: a.getAttribute("href"),
        visible: isVisible(win, a),
      }}));
      const ir = img ? img.getBoundingClientRect() : null;
      figs.push({{
        src: img ? img.getAttribute("src") : null,
        wrapper: inChartFigure ? "figure.article-chart" : (container ? container.tagName.toLowerCase() : "inline"),
        requires_full_size_link: isDiagramImg(img, inChartFigure),
        img_loaded: Boolean(img && img.complete && img.naturalWidth > 0),
        img_visible: isVisible(win, img),
        links,
        alt_len: img ? (img.getAttribute("alt") || "").trim().length : 0,
        img_right: ir ? Math.round(ir.right) : 0,
        img_width: ir ? Math.round(ir.width) : 0,
        img_height: ir ? Math.round(ir.height) : 0,
      }});
    }}
    for (const fig of root.querySelectorAll("figure.article-chart")) {{
      const img = fig.querySelector("img");
      if (img) seenImgs.add(img);
      collectEntry(img, fig, true);
    }}
    for (const img of root.querySelectorAll("img")) {{
      if (seenImgs.has(img)) continue;
      seenImgs.add(img);
      const container = img.closest("figure") || img.closest("p") || img.parentElement;
      collectEntry(img, container, false);
    }}
    res[id] = {{clientWidth: cw, scrollWidth: sw, overflow: sw > cw, offenders: offenders.slice(0, 6), figures: figs}};
  }}
  document.getElementById("out").textContent = "LAYOUT_JSON:" + JSON.stringify(res);
}}
for (const id of ids) {{
  document.getElementById(id).addEventListener("load", () => {{
    loaded++;
    if (loaded === ids.length) setTimeout(measure, 150);
  }});
}}
</script></body></html>"""

    class _SiteHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(site_dir), **kwargs)

        def do_GET(self):
            if self.path == "/__layout_harness.html":
                payload = harness.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            super().do_GET()

        def log_message(self, format, *args):
            pass

    httpd = _ThreadingTCPServer(("127.0.0.1", 0), _SiteHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        "--virtual-time-budget=3000",
        "--dump-dom",
        f"http://127.0.0.1:{port}/__layout_harness.html",
    ]
    if platform.system() == "Linux":
        cmd.insert(2, "--no-sandbox")
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as exc:
        errors.append(f"LAYOUT_CHECK_UNAVAILABLE: failed to execute headless Chrome ({type(exc).__name__}: {exc})")
        return {"available": False, "url_path": url_path}, errors, warnings
    finally:
        httpd.shutdown()
        httpd.server_close()

    m = re.search(r"LAYOUT_JSON:(\{.*?\})</pre>", proc.stdout, re.S)
    if not m:
        errors.append(f"LAYOUT_CHECK_ERROR: Chrome harness did not return metrics (rc={proc.returncode})")
        return {"url_path": url_path}, errors, warnings

    metrics = json.loads(unescape(m.group(1)))
    checked_links: set[str] = set()
    for vp_key, info in metrics.items():
        cw = info["clientWidth"]
        sw = info["scrollWidth"]
        if sw > cw:
            sample = ", ".join(f"{o['tag']}@{o['right']}px" for o in info.get("offenders", [])[:3])
            errors.append(
                f"HORIZONTAL_OVERFLOW ({vp_key}): scrollWidth={sw} > clientWidth={cw}"
                + (f" ({sample})" if sample else "")
            )
        for fig in info.get("figures", []):
            src = fig.get("src") or "<unknown>"
            if not fig.get("img_loaded") or not fig.get("img_visible"):
                errors.append(
                    f"UNLOADED_FIGURE_IMAGE ({vp_key}): {src} failed to load or is not visibly rendered"
                )
            if fig.get("alt_len", 0) == 0:
                errors.append(f"MISSING_FIGURE_ALT ({vp_key}): {src}")
            if fig.get("img_right", 0) > cw + 1:
                errors.append(f"FIGURE_OVERFLOW ({vp_key}): {src} right={fig['img_right']} > clientWidth={cw}")

            if not fig.get("requires_full_size_link", True):
                continue

            links = fig.get("links") or []
            if not links:
                errors.append(f"MISSING_FIGURE_LINK ({vp_key}): {src} lacks an accessible full-size link")
                continue

            visible_links = [lnk for lnk in links if lnk.get("visible")]
            if not visible_links:
                errors.append(f"HIDDEN_FIGURE_LINK ({vp_key}): {src} full-size link is not visibly rendered")
                continue

            matched_path = False
            for lnk in visible_links:
                href = lnk.get("href") or ""
                if _normalize_external_url(href) is not None or href.lower().startswith(("data:", "mailto:", "#")):
                    continue
                resolved_href = _resolve_site_url_path(href, url_path)
                if resolved_href and resolved_href not in checked_links:
                    checked_links.add(resolved_href)
                    target = site_dir / urllib.parse.unquote(resolved_href).lstrip("/")
                    if not target.is_file():
                        errors.append(f"BROKEN_FIGURE_LINK: full-size target missing in _site: {href}")
                if _figure_href_matches_src(href, src, url_path=url_path):
                    matched_path = True
            if not matched_path:
                href_list = ", ".join(lnk.get("href") or "" for lnk in visible_links)
                errors.append(
                    f"MISMATCHED_FIGURE_LINK ({vp_key}): {src} has no visible full-size link matching this diagram (found: {href_list})"
                )

    return {"url_path": url_path, "viewports": metrics}, errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Editorial verification & revision-integrity checker.")
    parser.add_argument("post", help="Path to Markdown post file")
    parser.add_argument("--repo-root", default=None, help="Repository root for resolving /assets/... paths")
    parser.add_argument("--init-manifest", action="store_true", help="Print SHA-256 verification manifest block and exit")
    parser.add_argument("--manifest", help="Path to private editorial assessment containing verification-manifest block")
    parser.add_argument("--check-links", action="store_true", help="Perform HTTP checks on all external URLs")
    parser.add_argument("--check-layout", action="store_true", help="Measure built full page at 320/390/1280px for overflow, source parity, and diagram links")
    parser.add_argument("--require-publish", action="store_true", help="Fail closed unless all mandatory checks (--manifest, --check-links, --check-layout) passed with PUBLISH + PASS/PASS")
    parser.add_argument("--site-dir", default=None, help="Built Jekyll _site directory for --check-layout (defaults to <repo-root>/_site)")
    parser.add_argument("--built-path", default=None, help="Explicit URL path inside _site for --check-layout")
    parser.add_argument("--chrome-bin", default=None, help="Optional Chrome/Chromium binary path override for --check-layout")
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON report")
    args = parser.parse_args()

    post_path = Path(args.post).resolve()
    if not post_path.is_file():
        print(f"ERROR: Post not found: {post_path}", file=sys.stderr)
        return 2

    if args.repo_root:
        repo_root = Path(args.repo_root).resolve()
    else:
        repo_root = post_path.parent.parent if post_path.parent.name in ("_posts", "_review", "_drafts") else post_path.parent

    post_text = post_path.read_text(encoding="utf-8")
    _, post_body_only, _ = split_front_matter(post_text)
    kramdown_ok = _render_markdown_with_kramdown(post_body_only) is not None

    if args.init_manifest:
        if not kramdown_ok:
            print(
                "ERROR: KRAMDOWN_UNAVAILABLE: Ruby/kramdown-parser-gfm renderer is unavailable; "
                "cannot generate authoritative SHA-256 verification manifest",
                file=sys.stderr,
            )
            return 1
        current_manifest = build_manifest(post_path, repo_root)
        block = "<!-- verification-manifest\n" + json.dumps(current_manifest, indent=2) + "\n-->"
        print(block)
        return 0

    current_manifest = build_manifest(post_path, repo_root)

    errors: List[str] = []
    warnings: List[str] = []
    report: Dict = {
        "post": str(post_path),
        "current_manifest": current_manifest,
        "checks_completed": {
            "manifest": bool(args.manifest),
            "links": bool(args.check_links),
            "layout": bool(args.check_layout),
        },
        "link_checks": [],
        "errors": errors,
        "warnings": warnings,
    }

    # 1. Check private path leaks, unclosed code fences, and Kramdown availability
    if (args.check_links or args.check_layout or args.require_publish or args.manifest) and not kramdown_ok:
        errors.append(
            "KRAMDOWN_UNAVAILABLE: Ruby/kramdown-parser-gfm renderer is unavailable; "
            "cannot perform authoritative Kramdown link extraction, asset discovery, or HTML identity verification"
        )
    post_lines = post_text.splitlines()
    for idx, line in enumerate(post_lines, start=1):
        if PRIVATE_PATH_RE.search(line):
            errors.append(f"PRIVATE_PATH_LEAK: line {idx} contains local home directory path")
    unclosed_post_fence = _has_unclosed_fence(post_text)
    if unclosed_post_fence is not None:
        errors.append(f"UNCLOSED_CODE_FENCE: post has an unclosed fenced code block starting at line {unclosed_post_fence}")

    # 2. Check referenced assets exist
    for asset in current_manifest["assets"]:
        if not asset["exists"]:
            errors.append(f"MISSING_ASSET: referenced illustration does not exist: {asset['ref']}")

    # 3. Extract external URLs and optionally check HTTP resolution
    url_occ = extract_external_urls(post_path)
    report["url_occurrences"] = url_occ
    unique_urls = sorted({o["url"] for o in url_occ})

    if args.check_links:
        url_results = {u: check_url(u, timeout=args.timeout) for u in unique_urls}
        report["link_checks"] = list(url_results.values())
        for occ in url_occ:
            res = url_results[occ["url"]]
            if res["status"] == "BROKEN_HTTP":
                errors.append(
                    f"BROKEN_LINK ({res['http_code']}): line {occ['line']} ({occ['section']}) -> {occ['url']}"
                )
            elif res["status"] == "ACCESS_RESTRICTED":
                errors.append(
                    f"LINK_UNCHECKED (ACCESS_RESTRICTED {res['http_code']}): line {occ['line']} ({occ['section']}) -> {occ['url']}"
                )
            elif res["status"] == "NETWORK_ERROR":
                errors.append(
                    f"LINK_UNCHECKED (NETWORK_ERROR): line {occ['line']} ({occ['section']}) -> {occ['url']} ({res['error']})"
                )

    # 4. Verify private assessment manifest, unambiguous verdicts, Section B & Section A gates
    verdict = "NOT_ASSESSED"
    evidence_verdict = "UNKNOWN"
    editorial_verdict = "UNKNOWN"
    if args.manifest:
        assess_path = Path(args.manifest).resolve()
        if not assess_path.is_file():
            errors.append(f"MISSING_MANIFEST_FILE: {assess_path.name}")
        else:
            parsed = parse_assessment(assess_path)
            recorded = parsed["manifest"]
            verdict = parsed["final_verdict"]
            evidence_verdict = parsed["evidence_verdict"]
            editorial_verdict = parsed["editorial_verdict"]
            blocking_hits = parsed["blocking_hits"]
            editorial_rows = parsed["editorial_rows"]
            editorial_issues = parsed["editorial_table_issues"]
            sec_b_invalid = parsed["section_b_invalid_rows"]

            report["assessment_verdict"] = verdict
            report["evidence_verdict"] = evidence_verdict
            report["editorial_verdict"] = editorial_verdict
            report["blocking_status_hits"] = blocking_hits
            report["section_b_rows"] = parsed["section_b_data_rows"]
            report["section_b_invalid_rows"] = sec_b_invalid
            report["editorial_judgements"] = editorial_rows

            if parsed["unclosed_fence_line"] is not None:
                errors.append(
                    f"UNCLOSED_CODE_FENCE: assessment has an unclosed fenced code block starting at line {parsed['unclosed_fence_line']}"
                )
            if parsed["manifest_error"]:
                errors.append(parsed["manifest_error"])
            elif recorded is None:
                errors.append("MISSING_MANIFEST_BLOCK: assessment lacks <!-- verification-manifest ... --> JSON block")
            else:
                rec_post_sha = recorded.get("post", {}).get("sha256") if isinstance(recorded.get("post"), dict) else None
                cur_post_sha = current_manifest["post"]["sha256"]
                if rec_post_sha != cur_post_sha:
                    errors.append(
                        f"STALE_VERDICT (post modified after review): recorded={rec_post_sha} current={cur_post_sha}"
                    )
                raw_asset_list = recorded.get("assets", [])
                if not isinstance(raw_asset_list, list):
                    errors.append("INVALID_MANIFEST_JSON: 'assets' field in verification-manifest must be a JSON list")
                    raw_asset_list = []
                rec_assets: Dict[str, object] = {}
                for a_idx, a_entry in enumerate(raw_asset_list):
                    if not isinstance(a_entry, dict) or not isinstance(a_entry.get("ref"), str):
                        errors.append(
                            f"INVALID_MANIFEST_JSON: malformed asset entry at index {a_idx} (expected object with string 'ref')"
                        )
                        continue
                    if a_entry["ref"] in rec_assets:
                        errors.append(
                            f"INVALID_MANIFEST_JSON: duplicate asset ref '{a_entry['ref']}' in verification-manifest"
                        )
                        continue
                    rec_assets[a_entry["ref"]] = a_entry.get("sha256")
                cur_assets = {a["ref"]: a.get("sha256") for a in current_manifest["assets"]}
                for ref, sha in cur_assets.items():
                    if ref not in rec_assets:
                        errors.append(f"STALE_VERDICT (unhashed asset added after review): {ref}")
                    elif rec_assets[ref] != sha:
                        errors.append(
                            f"STALE_VERDICT (illustration modified after review): {ref} recorded={rec_assets[ref]} current={sha}"
                        )
                for ref in rec_assets:
                    if ref not in cur_assets:
                        errors.append(f"STALE_VERDICT (reviewed asset removed after review): {ref}")

            if parsed["final_ambiguous"]:
                errors.append(
                    f"AMBIGUOUS_VERDICT: conflicting or placeholder final recommendation found: {parsed['final_matches']}"
                )
            elif verdict == "UNKNOWN":
                errors.append(
                    "INVALID_VERDICT: assessment lacks a recognised Final recommendation / Verdict (PUBLISH or REVISE)"
                )

            if parsed["evidence_ambiguous"]:
                errors.append(
                    f"AMBIGUOUS_VERDICT: conflicting or placeholder Evidence verdict declaration: {parsed['evidence_matches']}"
                )
            elif evidence_verdict == "UNKNOWN" and parsed["evidence_matches"]:
                errors.append(
                    f"INVALID_VERDICT: unrecognised Evidence verdict declaration: {parsed['evidence_matches']}"
                )

            if parsed["editorial_ambiguous"]:
                errors.append(
                    f"AMBIGUOUS_VERDICT: conflicting or placeholder Editorial verdict declaration: {parsed['editorial_matches']}"
                )
            elif editorial_verdict == "UNKNOWN" and parsed["editorial_matches"]:
                errors.append(
                    f"INVALID_VERDICT: unrecognised Editorial verdict declaration: {parsed['editorial_matches']}"
                )

            if editorial_issues:
                if verdict == "PUBLISH":
                    errors.append(f"EDITORIAL_GATE_FAILED: {'; '.join(editorial_issues)}")
                else:
                    structural_issues = [
                        iss for iss in editorial_issues if "failed editorial judgement row" not in iss
                    ]
                    if structural_issues:
                        errors.append(f"EDITORIAL_GATE_FAILED: {'; '.join(structural_issues)}")

            if verdict == "PUBLISH":
                if not parsed["has_section_b"] or parsed["section_b_data_rows"] == 0:
                    errors.append(
                        "EVIDENCE_GATE_FAILED: PUBLISH requires Section B Verification Report with at least one evidence row"
                    )
                if blocking_hits:
                    errors.append(
                        f"BLOCKING_STATUS_IN_PUBLISH: assessment declares {verdict} despite Section B blocking rows: {', '.join(blocking_hits)}"
                    )
                if sec_b_invalid:
                    errors.append(
                        f"EVIDENCE_GATE_FAILED: invalid or blank Section B status cell(s): {'; '.join(sec_b_invalid)}"
                    )
                if evidence_verdict != "PASS":
                    errors.append(
                        f"EVIDENCE_GATE_FAILED: {verdict} requires explicit 'Evidence verdict: PASS' (found: {evidence_verdict})"
                    )
                if editorial_verdict != "PASS":
                    errors.append(
                        f"EDITORIAL_GATE_FAILED: {verdict} requires explicit 'Editorial verdict: PASS' (found: {editorial_verdict})"
                    )
                missing_dims = [k for k, _ in REQUIRED_EDITORIAL_DIMENSIONS if k not in editorial_rows]
                if missing_dims:
                    errors.append(
                        f"EDITORIAL_GATE_FAILED: Section A Editorial Judgements missing required dimension(s): {', '.join(missing_dims)}"
                    )
                failed_dims = [
                    f"{k} (line {row['line']})"
                    for k, row in editorial_rows.items()
                    if row["status"] == "FAIL"
                ]
                if failed_dims:
                    errors.append(
                        f"EDITORIAL_GATE_FAILED: {verdict} blocked by failed editorial dimension(s): {', '.join(failed_dims)}"
                    )

    # 5. Built full-page layout & source-identity check (320px, 390px, 1280px)
    if args.check_layout:
        site_dir = Path(args.site_dir).resolve() if args.site_dir else (repo_root / "_site")
        layout_rep, layout_errs, layout_warns = check_built_layout(
            post_path, site_dir, repo_root=repo_root, built_url_path=args.built_path, chrome_bin=args.chrome_bin
        )
        report["layout_check"] = layout_rep
        errors.extend(layout_errs)
        warnings.extend(layout_warns)

    # 6. Strict publication authorization contract:
    #    AUTHORIZED_FOR_PUBLISH requires manifest + --check-links + --check-layout all passing.
    missing_mandatory: List[str] = []
    if not args.check_links:
        missing_mandatory.append("--check-links")
    if not args.check_layout:
        missing_mandatory.append("--check-layout")
    report["missing_mandatory_checks"] = missing_mandatory

    if args.manifest:
        structural_publish_ok = (
            not errors
            and verdict == "PUBLISH"
            and evidence_verdict == "PASS"
            and editorial_verdict == "PASS"
        )
        pub_authorized = structural_publish_ok and not missing_mandatory
        if args.require_publish:
            if verdict == "REVISE":
                errors.append(
                    f"PUBLICATION_NOT_AUTHORIZED: assessment verdict is {verdict} "
                    "(requires PUBLISH with Evidence=PASS and Editorial=PASS)"
                )
            if missing_mandatory:
                errors.append(
                    f"INCOMPLETE_VERIFICATION: --require-publish requires completed mandatory checks "
                    f"(--check-links and --check-layout); omitted: {', '.join(missing_mandatory)}"
                )
            elif not pub_authorized and not errors:
                errors.append(
                    f"PUBLICATION_NOT_AUTHORIZED: assessment verdict is {verdict} "
                    "(requires PUBLISH with Evidence=PASS and Editorial=PASS)"
                )

        if errors:
            status = "FAILED"
            if verdict == "REVISE" and all(
                e.startswith(("PUBLICATION_NOT_AUTHORIZED:", "INCOMPLETE_VERIFICATION:")) for e in errors
            ):
                pub_status = "BLOCKED_REVISE"
            elif all(e.startswith("INCOMPLETE_VERIFICATION:") for e in errors):
                pub_status = "BLOCKED_INCOMPLETE"
            else:
                pub_status = "BLOCKED_INVALID"
        elif pub_authorized:
            status = "PASSED"
            pub_status = "AUTHORIZED_FOR_PUBLISH"
        elif verdict == "REVISE":
            status = "VALID_REVISE"
            pub_status = "BLOCKED_REVISE"
        elif structural_publish_ok and missing_mandatory:
            status = "PARTIAL_PASSED"
            pub_status = "NOT_AUTHORIZED_INCOMPLETE"
        else:
            status = "FAILED"
            pub_status = "BLOCKED_INVALID"
    else:
        pub_authorized = False
        if args.require_publish:
            errors.append(
                "INCOMPLETE_VERIFICATION: --require-publish requires --manifest, --check-links, and --check-layout with a valid PUBLISH assessment"
            )
        status = "FAILED" if errors else "PASSED"
        pub_status = (
            "BLOCKED_INCOMPLETE"
            if (errors and all(e.startswith("INCOMPLETE_VERIFICATION:") for e in errors))
            else ("BLOCKED_INVALID" if errors else "NOT_ASSESSED")
        )

    report["status"] = status
    report["publication_authorized"] = pub_authorized
    report["publication_status"] = pub_status

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"check-editorial-verification: {status} ({len(errors)} error(s), {len(warnings)} warning(s)) | "
            f"Publication: {pub_status}"
        )
        print(f"  Post SHA-256: {current_manifest['post']['sha256']}")
        for a in current_manifest["assets"]:
            print(f"  Asset {a['ref']}: {a['sha256'] or 'MISSING'}")
        if args.manifest and "assessment_verdict" in report:
            print(
                f"  Verdicts: Final={report['assessment_verdict']} | "
                f"Evidence={report.get('evidence_verdict', 'UNKNOWN')} | "
                f"Editorial={report.get('editorial_verdict', 'UNKNOWN')}"
            )
        if args.check_layout and "layout_check" in report and "viewports" in report["layout_check"]:
            for vp, info in report["layout_check"]["viewports"].items():
                print(
                    f"  Layout {vp}: clientWidth={info['clientWidth']} scrollWidth={info['scrollWidth']} "
                    f"overflow={info['overflow']} figures={len(info.get('figures', []))}"
                )
        if args.check_links:
            for r in report["link_checks"]:
                code = r["http_code"] if r["http_code"] is not None else "ERR"
                print(f"  URL [{r['status']} {code}] {r['url']} -> {r.get('title', '')}")
        for w in warnings:
            print(f"  WARNING: {w}")
        for e in errors:
            print(f"  ERROR: {e}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
