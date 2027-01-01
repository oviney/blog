#!/usr/bin/env python3
"""Deterministic editorial verification and revision-integrity checker.

Enforces the machine-checkable controls defined in `.github/skills/editorial/SKILL.md` (v2.3.0):
  1. External URL extraction across body + `## References`, reporting exact line numbers.
  2. Live or local-fixture HTTP link checking (`--check-links`), distinguishing confirmed
     broken links (`4xx/5xx`) from access restrictions (`401/403/429`) and transient network errors.
  3. Private-path leak detection (flags local `/Users/...` or `/home/...` paths in published posts).
  4. SHA-256 revision-integrity binding (`--manifest <assessment.md>`) covering the article
     and every referenced illustration (front-matter `image:` + inline images), catching
     post-verdict edits to prose or SVGs (`STALE_VERDICT`).
  5. Strict, unambiguous verdict parsing: missing, unrecognised, template-placeholder
     (e.g., `PUBLISH / REVISE`, `PASS / FAIL`), or conflicting verdicts fail closed
     (`INVALID_VERDICT` / `AMBIGUOUS_VERDICT`) instead of silently clearing.
  6. Separate Evidence and Editorial judgement gates: `PUBLISH` requires BOTH:
     - Section B Verification Report present with >= 1 evidence row, every row carrying a
       single recognised non-blocking status (`VERIFIED-PUBLIC`, `VERIFIED-RECORDED`,
       `AUTHOR-CONFIRMED`, or `OPINION-BOUNDED` for proportional opinion writing), zero
       blank/unrecognised/blocking status cells, and explicit `Evidence verdict: PASS`.
     - Section A Editorial Judgements table with all 6 canonical dimensions, each carrying
       an exact single status (`PASS` or justified `N/A`, never `PASS / FAIL / N/A` or `FAIL`)
       plus concrete reason & evidence, and explicit `Editorial verdict: PASS`.

Uses Python 3 standard library only (zero external dependencies).
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from html import unescape
from pathlib import Path
from typing import Dict, List, Tuple

BLOCKING_TOKENS = [
    "NEEDS-LINK",
    "LINK-UNCHECKED",
    "SOURCE-MISMATCH",
    "NEEDS-AUTHOR-CONFIRM",
    "UNVERIFIED",
    "CONTRADICTED",
    "STALE-VERDICT",
]

VALID_NON_BLOCKING_STATUSES = [
    "VERIFIED-PUBLIC",
    "VERIFIED-RECORDED",
    "AUTHOR-CONFIRMED",
    "OPINION-BOUNDED",
]

REQUIRED_EDITORIAL_DIMENSIONS = [
    ("practical_usefulness", re.compile(r"practical\s+reader\s+usefulness", re.I)),
    ("nearest_capabilities", re.compile(r"nearest\s+existing\s+capabilities", re.I)),
    ("narrative_payoff", re.compile(r"narrative\s+payoff", re.I)),
    ("diagram_mobile_access", re.compile(r"diagram\s+readability", re.I)),
    ("tested_vs_suggested", re.compile(r"tested\s+vs\.?\s+suggested", re.I)),
    ("engineering_discovery", re.compile(r"engineering\s+discovery", re.I)),
]

MIN_REASON_CHARS = 15

PRIVATE_PATH_RE = re.compile(r"(?:file://)?/(?:Users|home)/[A-Za-z0-9._-]+/")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
IMG_MD_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
IMG_HTML_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)

# Header prefix matchers (capture full value after colon so template placeholders like "PUBLISH / REVISE" are caught)
FINAL_VERDICT_PREFIX_RE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*{0,2})(?:Final\s+recommendation|Editorial\s+recommendation|Verdict)"
    r"(?:\s*\([^)\n]*\))?\s*:?\s*(?:\*{0,2})\s*:\s*(.*)$",
    re.I,
)
FINAL_VERDICT_COLON_INSIDE_BOLD_RE = re.compile(
    r"^\s*(?:[-*]\s+)?\*{2}(?:Final\s+recommendation|Editorial\s+recommendation|Verdict)"
    r"(?:\s*\([^)\n]*\))?\s*:\s*\*{2}\s*(.*)$",
    re.I,
)
EVIDENCE_VERDICT_PREFIX_RE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*{0,2})Evidence\s+verdict(?:\s*\([^)\n]*\))?\s*:?\s*(?:\*{0,2})\s*:?\s*(.*)$",
    re.I,
)
EDITORIAL_VERDICT_PREFIX_RE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*{0,2})Editorial\s+(?:judgement\s+)?verdict(?:\s*\([^)\n]*\))?\s*:?\s*(?:\*{0,2})\s*:?\s*(.*)$",
    re.I,
)

EXACT_EDITORIAL_STATUS_RE = re.compile(
    r"^(?:[✅❌ℹ️⚠️]\s*)?(PASS|FAIL|N/A)$",
    re.I,
)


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


def find_referenced_assets(post_path: Path, repo_root: Path) -> List[Tuple[str, Path]]:
    text = post_path.read_text(encoding="utf-8")
    fm, body, _ = split_front_matter(text)
    raw_refs: List[str] = []

    m_img = re.search(r"^image:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.M)
    if m_img:
        raw_refs.append(m_img.group(1).strip())

    for m in IMG_MD_RE.finditer(body):
        raw_refs.append(m.group(1).strip())
    for m in IMG_HTML_RE.finditer(body):
        raw_refs.append(m.group(1).strip())

    seen = set()
    resolved: List[Tuple[str, Path]] = []
    for ref in raw_refs:
        if ref.startswith(("http://", "https://", "data:")):
            continue
        if ref in seen:
            continue
        seen.add(ref)
        if ref.startswith("/"):
            p = repo_root / ref.lstrip("/")
        else:
            p = (post_path.parent / ref).resolve()
        resolved.append((ref, p))
    return resolved


def extract_external_urls(post_path: Path) -> List[Dict]:
    lines = post_path.read_text(encoding="utf-8").splitlines()
    in_refs = False
    fm_seen = 0
    occurrences: List[Dict] = []
    for idx, line in enumerate(lines, start=1):
        if line.strip() == "---":
            fm_seen += 1
            continue
        if fm_seen < 2:
            continue
        if line.startswith("## References"):
            in_refs = True
        elif in_refs and line.startswith("## "):
            in_refs = False
        for m in MD_LINK_RE.finditer(line):
            url = m.group(1).rstrip(".,;:")
            occurrences.append({
                "line": idx,
                "section": "references" if in_refs else "body",
                "url": url,
            })
    return occurrences


def check_url(url: str, timeout: int = 15) -> Dict:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "viney-ca-editorial-verifier/2.1"},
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


def _parse_single_verdict_value(raw_val: str, allowed_tokens: Tuple[str, ...]) -> Tuple[str, bool]:
    """Parse a verdict value after the colon.

    Accepts a single unambiguous leading verdict token (optionally wrapped in markdown
    bold/backticks and optionally followed by parenthetical or dash commentary), while
    rejecting template placeholders like `PUBLISH / REVISE` or `PASS | FAIL` as ambiguous.
    """
    cleaned = _clean_cell(raw_val)
    # Strip trailing parenthetical gloss or em-dash/hyphen note only AFTER checking for slash/pipe choices
    # First check leading choice syntax e.g. "PUBLISH / REVISE" or "PASS | FAIL" or "PASS or FAIL"
    token_pat = "|".join(re.escape(t) for t in allowed_tokens)
    lead_m = re.match(rf"^\s*({token_pat})\b(.*)$", cleaned, re.I)
    if not lead_m:
        return "UNKNOWN", False
    first_tok = lead_m.group(1).upper()
    rest = lead_m.group(2)
    # If the remainder begins with a choice separator (/, |, or 'or') followed by another verdict token -> ambiguous
    if re.match(rf"^\s*(?:/|\||or\b)\s*({token_pat})\b", rest, re.I):
        return "AMBIGUOUS", True
    # Also reject if another distinct allowed token appears anywhere in the leading value before '(' or '—'
    head_before_note = re.split(r"[\(—–]", cleaned, maxsplit=1)[0]
    found_in_head = {m.group(1).upper() for m in re.finditer(rf"\b({token_pat})\b", head_before_note, re.I)}
    if len(found_in_head) > 1:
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
    m = re.search(
        r"<!--\s*verification-manifest\s*\n(.*?)\n\s*-->",
        text,
        re.S,
    )
    manifest = json.loads(m.group(1)) if m else None

    final_matches: List[Tuple[int, str]] = []
    evidence_matches: List[Tuple[int, str]] = []
    editorial_matches: List[Tuple[int, str]] = []
    final_ambig_inline = False
    evidence_ambig_inline = False
    editorial_ambig_inline = False

    has_section_b = False
    section_b_status_col: int | None = None
    section_b_data_rows = 0
    section_b_invalid_rows: List[str] = []
    blocking_hits: List[str] = []

    editorial_rows: Dict[str, Dict] = {}
    editorial_table_issues: List[str] = []

    section = "header"
    in_code_block = False
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        if re.match(r"^##\s+(?:Section A|Editorial Notes|Editorial Judgements)", line, re.I):
            section = "A"
            continue
        if re.match(r"^##\s+(?:Section B|Verification Report|Claim-Level Verification)", line, re.I):
            section = "B"
            has_section_b = True
            section_b_status_col = None
            continue
        if re.match(r"^##\s+(?:Section C|Revision Integrity)", line, re.I):
            section = "C"
            continue
        if re.match(r"^##\s+", line):
            section = "other"
            continue

        # Parse top-level / Section A verdict declarations (never from archived history sections)
        if section in ("header", "A"):
            fv = _extract_verdict_value(line, "final")
            if fv is not None:
                tok, is_amb = _parse_single_verdict_value(fv, ("PUBLISH", "REVISE", "APPROVE"))
                if is_amb:
                    final_ambig_inline = True
                    final_matches.append((idx, "AMBIGUOUS"))
                elif tok != "UNKNOWN":
                    final_matches.append((idx, tok))

            ev = _extract_verdict_value(line, "evidence")
            if ev is not None:
                tok, is_amb = _parse_single_verdict_value(ev, ("PASS", "FAIL"))
                if is_amb:
                    evidence_ambig_inline = True
                    evidence_matches.append((idx, "AMBIGUOUS"))
                elif tok != "UNKNOWN":
                    evidence_matches.append((idx, tok))

            edv = _extract_verdict_value(line, "editorial")
            if edv is not None:
                tok, is_amb = _parse_single_verdict_value(edv, ("PASS", "FAIL"))
                if is_amb:
                    editorial_ambig_inline = True
                    editorial_matches.append((idx, "AMBIGUOUS"))
                elif tok != "UNKNOWN":
                    editorial_matches.append((idx, tok))

        # Parse Section A Editorial Judgements table (exact single status cell only)
        if section == "A" and stripped.startswith("|") and not re.match(r"^\|\s*[-:]+", stripped):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cells) >= 3:
                dim_cell = _clean_cell(cells[0])
                status_cell = _clean_cell(cells[1])
                reason_cell = _clean_cell(cells[2])
                if re.match(r"^Dimension$", dim_cell, re.I):
                    continue
                for key, pat in REQUIRED_EDITORIAL_DIMENSIONS:
                    if pat.search(dim_cell):
                        sm = EXACT_EDITORIAL_STATUS_RE.match(status_cell)
                        st = sm.group(1).upper() if sm else "INVALID"
                        if key in editorial_rows:
                            editorial_table_issues.append(f"Line {idx}: duplicate editorial dimension '{key}'")
                        editorial_rows[key] = {
                            "line": idx,
                            "dimension": dim_cell,
                            "status": st,
                            "reason": reason_cell,
                        }
                        if st == "INVALID":
                            editorial_table_issues.append(
                                f"Line {idx}: invalid or ambiguous editorial status '{status_cell}' for '{key}' (expected single PASS, FAIL, or N/A)"
                            )
                        elif len(reason_cell) < MIN_REASON_CHARS or reason_cell.lower() in {
                            "ok", "good", "pass", "fail", "n/a", "none", "tbd", "-",
                        }:
                            editorial_table_issues.append(
                                f"Line {idx}: editorial dimension '{key}' ({st}) lacks concrete reason & evidence"
                            )
                        break

        # Parse Section B Verification Report table rows
        if section == "B" and stripped.startswith("|"):
            if re.match(r"^\|\s*[-:| ]+$", stripped):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            cleaned_cells = [_clean_cell(c) for c in cells]
            # Detect table header row & Status column index
            header_status_indices = [
                i for i, c in enumerate(cleaned_cells) if re.match(r"^Status$", c, re.I)
            ]
            if header_status_indices:
                section_b_status_col = header_status_indices[0]
                continue

            # Data row inside a Section B table
            section_b_data_rows += 1
            if section_b_status_col is not None and section_b_status_col < len(cleaned_cells):
                status_text = cleaned_cells[section_b_status_col]
            else:
                status_text = cleaned_cells[-1] if cleaned_cells else ""

            # Check for blocking tokens anywhere in the status cell (and full row as defense-in-depth)
            row_blocking = []
            for tok in BLOCKING_TOKENS:
                if re.search(rf"(?<![A-Z-]){re.escape(tok)}(?![A-Z-])", status_text) or re.search(
                    rf"(?<![A-Z-]){re.escape(tok)}(?![A-Z-])", line
                ):
                    row_blocking.append(tok)
                    blocking_hits.append(f"Line {idx}: {tok}")

            if not row_blocking:
                # Require an exact single recognised non-blocking status in the Status cell
                # (reject blank cells, TBD, or slash-separated template placeholders)
                matched_valid = [
                    st
                    for st in VALID_NON_BLOCKING_STATUSES
                    if re.search(rf"(?<![A-Z-]){re.escape(st)}(?![A-Z-])", status_text)
                ]
                has_choice_sep = bool(re.search(r"(?:/|\|)", status_text))
                if not status_text:
                    section_b_invalid_rows.append(f"Line {idx}: blank Section B Status cell")
                elif len(matched_valid) != 1 or has_choice_sep:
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
        "final_verdict": final_verdict,
        "final_ambiguous": final_ambig,
        "final_matches": final_matches,
        "evidence_verdict": evidence_verdict,
        "evidence_ambiguous": evidence_ambig,
        "editorial_verdict": editorial_verdict,
        "editorial_ambiguous": editorial_ambig,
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


def _figure_href_matches_src(href: str, src: str) -> bool:
    """Return True if href targets the exact same diagram asset or an explicit full-size variant."""
    h_clean = href.split("#", 1)[0].split("?", 1)[0]
    s_clean = src.split("#", 1)[0].split("?", 1)[0]
    if h_clean == s_clean:
        return True
    hp, sp = Path(h_clean), Path(s_clean)
    if hp.parent != sp.parent:
        return False
    if hp.stem == sp.stem:
        return True
    return any(hp.stem == f"{sp.stem}{suffix}" for suffix in FULL_SIZE_STEM_SUFFIXES)


def infer_built_url_path(post_path: Path) -> str | None:
    text = post_path.read_text(encoding="utf-8")
    fm, _, _ = split_front_matter(text)
    m_date = re.match(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$", post_path.stem)
    if not m_date:
        return None
    y, mo, d, file_slug = m_date.groups()
    m_slug = re.search(r"^slug:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.M)
    slug = m_slug.group(1).strip() if m_slug else file_slug
    return f"/{y}/{mo}/{d}/{slug}/"


def check_built_layout(
    post_path: Path,
    site_dir: Path,
    built_url_path: str | None = None,
    viewports: Tuple[int, ...] = (320, 390, 1280),
    chrome_bin: str | None = None,
) -> Tuple[Dict, List[str], List[str]]:
    """Measure the actual built full page at phone (320, 390) and desktop (1280) widths.

    Loads the real built page with its real local stylesheet inside same-origin iframes of
    exact width so headless Chrome's macOS minimum window width never distorts phone widths,
    while blocking all external network origins via --host-resolver-rules.
    Explicit --check-layout fails closed if Chrome/Chromium cannot run.
    """
    errors: List[str] = []
    warnings: List[str] = []
    url_path = built_url_path or infer_built_url_path(post_path)
    if not url_path:
        errors.append("LAYOUT_CHECK_ERROR: could not infer built URL path from post filename")
        return {}, errors, warnings

    built_index = site_dir / url_path.strip("/") / "index.html"
    if not built_index.is_file():
        errors.append(f"LAYOUT_CHECK_ERROR: built HTML not found at {built_index} (run jekyll build first)")
        return {}, errors, warnings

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
  const st = win.getComputedStyle(el);
  if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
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
    const figs = Array.from(root.querySelectorAll("figure.article-chart")).map(fig => {{
      const img = fig.querySelector("img");
      const links = Array.from(fig.querySelectorAll("a[href]")).map(a => ({{
        href: a.getAttribute("href"),
        visible: isVisible(win, a),
      }}));
      const ir = img ? img.getBoundingClientRect() : null;
      return {{
        src: img ? img.getAttribute("src") : null,
        img_loaded: Boolean(img && img.complete && img.naturalWidth > 0),
        img_visible: isVisible(win, img),
        links,
        alt_len: img ? (img.getAttribute("alt") || "").trim().length : 0,
        img_right: ir ? Math.round(ir.right) : 0,
        img_width: ir ? Math.round(ir.width) : 0,
        img_height: ir ? Math.round(ir.height) : 0,
      }};
    }});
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

    httpd = socketserver.TCPServer(("127.0.0.1", 0), _SiteHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        proc = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                "--virtual-time-budget=3000",
                "--dump-dom",
                f"http://127.0.0.1:{port}/__layout_harness.html",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as exc:
        errors.append(f"LAYOUT_CHECK_UNAVAILABLE: failed to execute headless Chrome ({type(exc).__name__}: {exc})")
        return {"available": False, "url_path": url_path}, errors, warnings
    finally:
        httpd.shutdown()

    m = re.search(r"LAYOUT_JSON:(\{.*?\})</pre>", proc.stdout, re.S)
    if not m:
        errors.append(f"LAYOUT_CHECK_ERROR: Chrome harness did not return metrics (rc={proc.returncode})")
        return {"url_path": url_path}, errors, warnings

    metrics = json.loads(m.group(1))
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
                if href.startswith("/") and href not in checked_links:
                    checked_links.add(href)
                    target = site_dir / href.lstrip("/")
                    if not target.is_file():
                        errors.append(f"BROKEN_FIGURE_LINK: full-size target missing in _site: {href}")
                if src.startswith("/") and href.startswith("/") and _figure_href_matches_src(href, src):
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
    parser.add_argument("--check-layout", action="store_true", help="Measure built full page at 320/390/1280px for overflow and figure links")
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

    current_manifest = build_manifest(post_path, repo_root)

    if args.init_manifest:
        block = "<!-- verification-manifest\n" + json.dumps(current_manifest, indent=2) + "\n-->"
        print(block)
        return 0

    errors: List[str] = []
    warnings: List[str] = []
    report: Dict = {
        "post": str(post_path),
        "current_manifest": current_manifest,
        "link_checks": [],
        "errors": errors,
        "warnings": warnings,
    }

    # 1. Check private path leaks in public post
    post_lines = post_path.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(post_lines, start=1):
        if PRIVATE_PATH_RE.search(line):
            errors.append(f"PRIVATE_PATH_LEAK: line {idx} contains local home directory path")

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
                warnings.append(
                    f"ACCESS_RESTRICTED ({res['http_code']}): line {occ['line']} ({occ['section']}) -> {occ['url']}"
                )
            elif res["status"] == "NETWORK_ERROR":
                errors.append(
                    f"LINK_UNCHECKED (NETWORK_ERROR): line {occ['line']} ({occ['section']}) -> {occ['url']} ({res['error']})"
                )

    # 4. Verify private assessment manifest, unambiguous verdicts, Section B & Section A gates
    if args.manifest:
        assess_path = Path(args.manifest).resolve()
        if not assess_path.is_file():
            errors.append(f"MISSING_MANIFEST_FILE: {assess_path}")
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

            if recorded is None:
                errors.append("MISSING_MANIFEST_BLOCK: assessment lacks <!-- verification-manifest ... --> JSON block")
            else:
                rec_post_sha = recorded.get("post", {}).get("sha256")
                cur_post_sha = current_manifest["post"]["sha256"]
                if rec_post_sha != cur_post_sha:
                    errors.append(
                        f"STALE_VERDICT (post modified after review): recorded={rec_post_sha} current={cur_post_sha}"
                    )
                rec_assets = {a["ref"]: a.get("sha256") for a in recorded.get("assets", [])}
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

            # Fail closed on missing, unrecognised, or ambiguous verdicts
            if parsed["final_ambiguous"]:
                errors.append(
                    f"AMBIGUOUS_VERDICT: conflicting or placeholder final recommendation found: {parsed['final_matches']}"
                )
            elif verdict == "UNKNOWN":
                errors.append(
                    "INVALID_VERDICT: assessment lacks a recognised Final recommendation / Verdict (PUBLISH or REVISE)"
                )

            if parsed["evidence_ambiguous"]:
                errors.append("AMBIGUOUS_VERDICT: conflicting or placeholder Evidence verdict declaration")
            if parsed["editorial_ambiguous"]:
                errors.append("AMBIGUOUS_VERDICT: conflicting or placeholder Editorial verdict declaration")

            # Enforce dual gate when claiming PUBLISH / APPROVE
            if verdict in ("PUBLISH", "APPROVE"):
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
                if editorial_issues:
                    errors.append(
                        f"EDITORIAL_GATE_FAILED: {'; '.join(editorial_issues)}"
                    )

            # 5. Built full-page layout check (320px, 390px, 1280px)
    if args.check_layout:
        site_dir = Path(args.site_dir).resolve() if args.site_dir else (repo_root / "_site")
        layout_rep, layout_errs, layout_warns = check_built_layout(
            post_path, site_dir, built_url_path=args.built_path, chrome_bin=args.chrome_bin
        )
        report["layout_check"] = layout_rep
        errors.extend(layout_errs)
        warnings.extend(layout_warns)

    status = "FAILED" if errors else "PASSED"
    report["status"] = status

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"check-editorial-verification: {status} ({len(errors)} error(s), {len(warnings)} warning(s))")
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
