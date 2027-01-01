#!/usr/bin/env python3
"""Automated regression test suite for `scripts/check-editorial-verification.py` (v2.5.0).

Uses disposable temporary directories and a controlled local threaded HTTP server on 127.0.0.1
so tests never depend on external websites remaining broken or online and never require
private assessments or personal evidence records.

Preserves all 8 original v2.0.0 regression tests and covers v2.1.0–v2.5.0 controls:
- Strict unambiguous verdict parsing across all sections (including contradictory commentary & mixed valid+TBD)
- Complete Section B Status-cell matching restricted to the designated Status column (supporting `\\|` and bare pipe rows)
- Separate 6-dimension Editorial Judgements gate (including malformed/duplicate/non-canonical FAIL rejection)
- Blocking LINK_UNCHECKED for restricted HTTP 401/403/429 (distinct from BROKEN_LINK 404)
- Renderer-consistent Kramdown/HTML external link & illustration manifest extraction (including
  nested/reference-style images, separate full-size illustration targets, excluding fenced code
  blocks, CommonMark 4-space indented code blocks, exact inline code spans, and HTML comments)
- Real built-page 320/390/1280px layout & source-identity checks (source-to-HTML title, hero,
  body-image, heading, link, and prose parity; ancestor opacity/overflow visibility; Markdown
  inline charts; query/fragment links; STALE_BUILD mtime & asset SHA-256 guards; fail-closed Chrome)
- Strict publication-authorization contract: `AUTHORIZED_FOR_PUBLISH` / `publication_authorized=true`
  requires completed `--manifest`, `--check-links`, and `--check-layout` with zero errors; partial
  checks return `PARTIAL_PASSED` / `NOT_AUTHORIZED_INCOMPLETE`, `--require-publish` fails closed on
  incomplete runs (`INCOMPLETE_VERIFICATION`), and `VALID_REVISE` remains distinct without authorization.
"""
from __future__ import annotations

import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKER = REPO_ROOT / "scripts" / "check-editorial-verification.py"


class FixtureHandler(http.server.BaseHTTPRequestHandler):
    PAGES = {
        "/ok": (200, "<html><head><title>Valid Reference Doc</title></head><body>OK</body></html>"),
        "/redirect-ok": (302, "/ok"),
        "/redirect-broken": (302, "/missing-target"),
        "/forbidden": (403, "<html><head><title>Forbidden</title></head><body>403</body></html>"),
        "/unauth": (401, "<html><head><title>Unauthorized</title></head><body>401</body></html>"),
        "/ratelimited": (429, "<html><head><title>Too Many Requests</title></head><body>429</body></html>"),
    }

    def do_GET(self):
        entry = self.PAGES.get(self.path)
        if entry is None:
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><head><title>Not Found</title></head><body>404</body></html>")
            return
        code, payload = entry
        if code in (301, 302):
            self.send_response(code)
            self.send_header("Location", payload)
            self.end_headers()
            return
        self.send_response(code)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(payload.encode("utf-8"))

    def log_message(self, format, *args):
        pass


def run_checker(*extra_args: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(CHECKER), *extra_args, "--json"],
        capture_output=True,
        text=True,
    )
    return proc.returncode, json.loads(proc.stdout)


def make_post(tmpdir: Path, name: str, body: str, svg_text: str | None = None) -> tuple[Path, Path | None]:
    posts = tmpdir / "_posts"
    charts = tmpdir / "assets" / "charts"
    images = tmpdir / "assets" / "images"
    posts.mkdir(parents=True, exist_ok=True)
    charts.mkdir(parents=True, exist_ok=True)
    images.mkdir(parents=True, exist_ok=True)

    hero = images / "hero.svg"
    if not hero.exists():
        hero.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"></svg>', encoding="utf-8")

    chart = None
    chart_md = ""
    if svg_text is not None:
        chart = charts / f"{name}.svg"
        chart.write_text(svg_text, encoding="utf-8")
        chart_md = f"\n![Chart](/assets/charts/{name}.svg)\n"

    post = posts / f"2026-12-30-{name}.md"
    post.write_text(
        f"""---
layout: post
title: "Fixture {name}"
date: 2026-12-30
author: "Ouray Viney"
categories: ["Software Engineering"]
description: "Test fixture."
subtitle: "Test fixture subtitle."
slug: "{name}"
tags: [software-engineering, quality-engineering]
image: /assets/images/hero.svg
image_alt: "Simple test graphic."
image_caption: "Test fixture"
---

{body}
{chart_md}""",
        encoding="utf-8",
    )
    return post, chart


FULL_EDITORIAL_TABLE = """### Editorial Judgements

| Dimension | Status | Reason & Evidence |
|---|---|---|
| Practical reader usefulness | PASS | Provides a reproducible check and clear expected output for engineers. |
| Nearest existing capabilities checked | PASS | Verified and credited current documented controls before proposing changes. |
| Narrative payoff and pace | PASS | Leads with the core tension and lands on the concrete engineering decision. |
| Diagram readability and mobile access | PASS | Full-size SVG link, concise text takeaway, and short useful alt text verified. |
| Integrity of tested vs suggested steps | PASS | Tested historical commands separated explicitly from current-docs guidance. |
| Engineering discovery & practice coverage | PASS | Surfaces unexpected successes, failure modes, practical workarounds, and practice changes within observed evidence. |
"""


def get_manifest_block(tmpdir: Path, post: Path) -> str:
    proc = subprocess.run(
        [sys.executable, str(CHECKER), str(post), "--repo-root", str(tmpdir), "--init-manifest"],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def init_assessment(
    tmpdir: Path,
    post: Path,
    verdict: str = "PUBLISH",
    status_row: str = "✅ VERIFIED-PUBLIC",
    evidence_verdict: str = "PASS",
    editorial_verdict: str = "PASS",
    editorial_section: str = FULL_EDITORIAL_TABLE,
    verdict_header: str | None = None,
) -> Path:
    mf = get_manifest_block(tmpdir, post)
    header = verdict_header or (
        f"- **Evidence verdict:** `{evidence_verdict}`\n"
        f"- **Editorial verdict:** `{editorial_verdict}`\n"
        f"- **Final recommendation:** `{verdict}`\n"
    )
    assess = tmpdir / f"{post.stem}-assessment.md"
    assess.write_text(
        f"""# Private Editorial Assessment

{header}

## Section A — Editorial Notes

{editorial_section}

## Section B — Verification Report

| # | Claim | Status |
|---|---|---|
| 1 | Test claim | {status_row} |

## Section C — Revision Integrity Manifest

{mf}
""",
        encoding="utf-8",
    )
    return assess


def render_layout_html(
    title: str,
    body_html: str,
    hero_src: str = "/assets/images/hero.svg",
    extra_css: str = "",
) -> str:
    """Build a realistic Jekyll-like post HTML fixture matching `_layouts/post.html`."""
    return (
        f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title><style>\n'
        f'body{{margin:0;padding:12px;font-family:sans-serif}}\n'
        f'img{{max-width:100%;height:auto}}\n'
        f'pre{{overflow-x:auto;max-width:100%}}\n'
        f'{extra_css}\n'
        f'</style></head><body><article>'
        f'<header><h1>{title}</h1></header>'
        f'<figure class="article-hero-image"><img src="{hero_src}" alt="Simple test graphic."></figure>'
        f'<div class="article-content">{body_html}</div>'
        f'</article></body></html>'
    )


class _ThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    httpd = _ThreadingTCPServer(("127.0.0.1", 0), FixtureHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    failures = []
    passed = []

    def check(name: str, cond: bool, detail: str):
        if cond:
            passed.append(name)
            print(f"PASS  {name}: {detail}")
        else:
            failures.append((name, detail))
            print(f"FAIL  {name}: {detail}")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            svg_a = '<svg xmlns="http://www.w3.org/2000/svg"><text>WebUI /api/chat</text></svg>'
            svg_b = '<svg xmlns="http://www.w3.org/2000/svg"><text>3 models loaded</text></svg>'

            # ── Original 8 v2.0.0 regression tests (all preserved) ──

            # 1. Broken 404 link in BOTH body and references
            p1, _ = make_post(
                td,
                "broken-404",
                f"See [Missing](http://127.0.0.1:{port}/missing-guide).\n\n## References\n\n1. [Missing](http://127.0.0.1:{port}/missing-guide)\n",
                svg_a,
            )
            a1 = init_assessment(td, p1)
            rc, rep = run_checker(str(p1), "--repo-root", str(td), "--manifest", str(a1), "--check-links")
            broken_errs = [e for e in rep["errors"] if e.startswith("BROKEN_LINK (404)")]
            check("T01_broken_404_body_and_refs", rc == 1 and len(broken_errs) == 2, f"rc={rc}, broken={len(broken_errs)}")

            # 2. Redirect leading to 404
            p_redir_bad, _ = make_post(
                td,
                "redir-404",
                f"See [Moved](http://127.0.0.1:{port}/redirect-broken).\n\n## References\n\n1. [Moved](http://127.0.0.1:{port}/redirect-broken)\n",
                svg_a,
            )
            rc, rep = run_checker(str(p_redir_bad), "--repo-root", str(td), "--check-links")
            check("U01_redirect_to_404", rc == 1 and any("BROKEN_LINK (404)" in e for e in rep["errors"]), f"rc={rc}")

            # 3. Access-restricted 403 distinguished from broken 404 AND blocks clearance (v2.4.0 change:
            # previously passed with warning, contradicting SKILL.md's blocking LINK-UNCHECKED rule;
            # now fails closed with LINK_UNCHECKED (ACCESS_RESTRICTED 403) while NEVER reporting BROKEN_LINK).
            p_403, _ = make_post(
                td,
                "restricted-403",
                f"See [Gated](http://127.0.0.1:{port}/forbidden).\n\n## References\n\n1. [Gated](http://127.0.0.1:{port}/forbidden)\n",
                svg_a,
            )
            rc, rep = run_checker(str(p_403), "--repo-root", str(td), "--check-links")
            restricted_errs = [e for e in rep["errors"] if "LINK_UNCHECKED (ACCESS_RESTRICTED 403)" in e]
            broken_errs_403 = [e for e in rep["errors"] if "BROKEN_LINK" in e]
            check(
                "U02_distinguish_403_from_404",
                rc == 1
                and len(restricted_errs) == 2
                and not broken_errs_403
                and any(c["status"] == "ACCESS_RESTRICTED" and c["http_code"] == 403 for c in rep["link_checks"]),
                f"rc={rc}, restricted_errs={len(restricted_errs)}, broken={len(broken_errs_403)}",
            )

            # 4. T12: Post mutated AFTER PUBLISH verdict -> STALE_VERDICT
            p12, _ = make_post(td, "mutated-post", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a12 = init_assessment(td, p12, verdict="PUBLISH")
            p12.write_text(p12.read_text(encoding="utf-8") + "\nAdded unverified claim: 0 limits.\n", encoding="utf-8")
            rc, rep = run_checker(str(p12), "--repo-root", str(td), "--manifest", str(a12), "--check-links")
            check(
                "T12_post_mutation_after_verdict",
                rc == 1 and any("STALE_VERDICT (post modified" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 5. T13: Illustration SVG mutated AFTER PUBLISH verdict -> STALE_VERDICT
            p13, c13 = make_post(td, "mutated-svg", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a13 = init_assessment(td, p13, verdict="PUBLISH")
            assert c13 is not None
            c13.write_text(svg_b, encoding="utf-8")
            rc, rep = run_checker(str(p13), "--repo-root", str(td), "--manifest", str(a13), "--check-links")
            check(
                "T13_svg_mutation_after_verdict",
                rc == 1 and any("STALE_VERDICT (illustration modified" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 6. Blocking status in Section B while claiming PUBLISH -> blocked
            p_blk, _ = make_post(td, "blocking-status", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_blk = init_assessment(td, p_blk, verdict="PUBLISH", status_row="⚠️ SOURCE-MISMATCH")
            rc, rep = run_checker(str(p_blk), "--repo-root", str(td), "--manifest", str(a_blk), "--check-links")
            check(
                "U03_blocking_status_in_publish",
                rc == 1 and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 7. Private local path leak -> blocked
            p_leak, _ = make_post(td, "private-leak", "See /Users/alice/private/logs.txt.\n", svg_a)
            rc, rep = run_checker(str(p_leak), "--repo-root", str(td))
            check(
                "U04_private_path_leak",
                rc == 1 and any("PRIVATE_PATH_LEAK" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 8. Positive control: valid HTTP 200 + redirect-to-200 + intact manifest + dual gate PASS
            p_ok, _ = make_post(
                td,
                "clean-ok",
                f"Valid [Doc](http://127.0.0.1:{port}/ok) and [Redirect](http://127.0.0.1:{port}/redirect-ok).\n\n## References\n\n1. [Doc](http://127.0.0.1:{port}/ok)\n",
                svg_a,
            )
            a_ok = init_assessment(td, p_ok, verdict="PUBLISH", status_row="✅ VERIFIED-RECORDED")
            rc, rep = run_checker(str(p_ok), "--repo-root", str(td), "--manifest", str(a_ok), "--check-links")
            check(
                "T14_T15_clean_positive_control",
                rc == 0 and not rep["errors"] and rep["assessment_verdict"] == "PUBLISH",
                f"rc={rc}, verdict={rep['assessment_verdict']}",
            )

            # ── New v2.1.0 regression tests (editorial gate & strict verdict parsing) ──

            # 9. Missing editorial judgements table with green Section B -> MUST FAIL
            p_noed, _ = make_post(td, "missing-editorial", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_noed = init_assessment(td, p_noed, verdict="PUBLISH", editorial_section="Prose notes only, no table.")
            rc, rep = run_checker(str(p_noed), "--repo-root", str(td), "--manifest", str(a_noed), "--check-links")
            check(
                "V21_missing_editorial_checks_green_facts",
                rc == 1 and any("EDITORIAL_GATE_FAILED" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors']}",
            )

            # 10. Failed editorial dimension with green Section B -> MUST FAIL
            failed_table = FULL_EDITORIAL_TABLE.replace(
                "| Nearest existing capabilities checked | PASS |",
                "| Nearest existing capabilities checked | FAIL |",
            )
            p_faded, _ = make_post(td, "failed-editorial", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_faded = init_assessment(td, p_faded, verdict="PUBLISH", editorial_section=failed_table)
            rc, rep = run_checker(str(p_faded), "--repo-root", str(td), "--manifest", str(a_faded), "--check-links")
            check(
                "V21_failed_editorial_check_green_facts",
                rc == 1 and any("blocked by failed editorial dimension" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 11. Unjustified N/A (blank/trivial reason) -> MUST FAIL
            bad_na_table = FULL_EDITORIAL_TABLE.replace(
                "| Diagram readability and mobile access | PASS | Full-size SVG link, concise text takeaway, and short useful alt text verified. |",
                "| Diagram readability and mobile access | N/A | N/A |",
            )
            p_badna, _ = make_post(td, "unjustified-na", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_badna = init_assessment(td, p_badna, verdict="PUBLISH", editorial_section=bad_na_table)
            rc, rep = run_checker(str(p_badna), "--repo-root", str(td), "--manifest", str(a_badna), "--check-links")
            check(
                "V21_unjustified_na_blocked",
                rc == 1 and any("lacks concrete reason" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 12. Missing or unrecognised verdict -> MUST FAIL (never silently pass as UNKNOWN)
            p_unk, _ = make_post(td, "missing-verdict", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_unk = init_assessment(td, p_unk, verdict_header="Status: looks good to me\n")
            rc, rep = run_checker(str(p_unk), "--repo-root", str(td), "--manifest", str(a_unk), "--check-links")
            check(
                "V21_missing_or_unrecognised_verdict_fails",
                rc == 1 and rep["assessment_verdict"] == "UNKNOWN" and any("INVALID_VERDICT" in e for e in rep["errors"]),
                f"rc={rc}, verdict={rep['assessment_verdict']}",
            )

            # 13. Real-world reproduced bug: formatted backtick + parenthetical header MUST parse as PUBLISH and catch blockers
            p_fmt, _ = make_post(td, "formatted-verdict", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_fmt = init_assessment(
                td,
                p_fmt,
                status_row="❌ UNVERIFIED",
                verdict_header=(
                    "**Editorial recommendation (under `.github/skills/editorial/SKILL.md` v2.1.0):** **`PUBLISH`**\n"
                    "- **Evidence verdict:** `PASS`\n"
                    "- **Editorial verdict:** `PASS`\n"
                ),
            )
            rc, rep = run_checker(str(p_fmt), "--repo-root", str(td), "--manifest", str(a_fmt), "--check-links")
            check(
                "V21_formatted_backtick_verdict_parses_and_blocks",
                rc == 1
                and rep["assessment_verdict"] == "PUBLISH"
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep["errors"]),
                f"rc={rc}, verdict={rep['assessment_verdict']}",
            )

            # 14. Ambiguous / conflicting verdicts -> MUST FAIL
            p_amb, _ = make_post(td, "ambiguous-verdict", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_amb = init_assessment(
                td,
                p_amb,
                verdict_header="Final recommendation: **PUBLISH**\nVerdict: **REVISE**\n",
            )
            rc, rep = run_checker(str(p_amb), "--repo-root", str(td), "--manifest", str(a_amb), "--check-links")
            check(
                "V21_ambiguous_conflicting_verdict_fails",
                rc == 1 and rep["assessment_verdict"] == "AMBIGUOUS" and any("AMBIGUOUS_VERDICT" in e for e in rep["errors"]),
                f"rc={rc}, verdict={rep['assessment_verdict']}",
            )

            # 15. Positive control: unrelated opinion essay with justified N/A on non-applicable checks -> PASS
            opinion_table = """### Editorial Judgements

| Dimension | Status | Reason & Evidence |
|---|---|---|
| Practical reader usefulness | PASS | Clear leadership decision heuristic grounded in observable team trade-offs. |
| Nearest existing capabilities checked | N/A | Opinion essay on engineering culture; does not critique a tool or request product features. |
| Narrative payoff and pace | PASS | Opens with the core tension and resolves cleanly without repetitive framing. |
| Diagram readability and mobile access | N/A | Text-only essay with hero art only; no inline data or architecture diagrams. |
| Integrity of tested vs suggested steps | N/A | Non-procedural opinion essay containing no configuration or reproduction steps. |
| Engineering discovery & practice coverage | N/A | Non-empirical opinion essay with no underlying experiment records or technical trace evidence. |
"""
            p_op, _ = make_post(td, "opinion-essay", "A reflective essay on architecture reviews.\n", svg_text=None)
            a_op = init_assessment(
                td,
                p_op,
                verdict="PUBLISH",
                status_row="ℹ️ OPINION-BOUNDED",
                editorial_section=opinion_table,
            )
            rc, rep = run_checker(str(p_op), "--repo-root", str(td), "--manifest", str(a_op))
            check(
                "V21_opinion_essay_justified_na_passes",
                rc == 0 and rep["assessment_verdict"] == "PUBLISH" and rep["editorial_verdict"] == "PASS",
                f"rc={rc}, verdicts={rep['assessment_verdict']}/{rep['evidence_verdict']}/{rep['editorial_verdict']}",
            )

            # 16. Positive control: explicit REVISE assessment with failed editorial check & valid hashes -> parses cleanly
            p_rev, _ = make_post(td, "clean-revise", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_rev = init_assessment(
                td,
                p_rev,
                verdict="REVISE",
                evidence_verdict="PASS",
                editorial_verdict="FAIL",
                editorial_section=failed_table,
            )
            rc, rep = run_checker(str(p_rev), "--repo-root", str(td), "--manifest", str(a_rev), "--check-links")
            check(
                "V21_explicit_revise_parses_cleanly",
                rc == 0
                and rep["assessment_verdict"] == "REVISE"
                and rep["evidence_verdict"] == "PASS"
                and rep["editorial_verdict"] == "FAIL",
                f"rc={rc}, verdicts={rep['assessment_verdict']}/{rep['evidence_verdict']}/{rep['editorial_verdict']}",
            )

            # 17. Template placeholder Final recommendation: PUBLISH / REVISE -> MUST FAIL
            p_tpl_f, _ = make_post(td, "tpl-final", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_tpl_f = init_assessment(
                td,
                p_tpl_f,
                verdict_header=(
                    "- **Evidence verdict:** `PASS`\n"
                    "- **Editorial verdict:** `PASS`\n"
                    "- **Final recommendation:** `PUBLISH / REVISE`\n"
                ),
            )
            rc, rep = run_checker(str(p_tpl_f), "--repo-root", str(td), "--manifest", str(a_tpl_f), "--check-links")
            check(
                "V21_placeholder_final_publish_slash_revise_fails",
                rc == 1 and rep["assessment_verdict"] == "AMBIGUOUS" and any("AMBIGUOUS_VERDICT" in e for e in rep["errors"]),
                f"rc={rc}, verdict={rep['assessment_verdict']}",
            )

            # 18. Template placeholder Evidence verdict: PASS / FAIL & Editorial verdict: PASS / FAIL -> MUST FAIL
            p_tpl_ev, _ = make_post(td, "tpl-ev", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_tpl_ev = init_assessment(
                td,
                p_tpl_ev,
                verdict_header=(
                    "- **Evidence verdict:** `PASS / FAIL`\n"
                    "- **Editorial verdict:** `PASS / FAIL`\n"
                    "- **Final recommendation:** `PUBLISH`\n"
                ),
            )
            rc, rep = run_checker(str(p_tpl_ev), "--repo-root", str(td), "--manifest", str(a_tpl_ev), "--check-links")
            check(
                "V21_placeholder_evidence_and_editorial_pass_slash_fail_fails",
                rc == 1
                and rep["evidence_verdict"] == "AMBIGUOUS"
                and rep["editorial_verdict"] == "AMBIGUOUS"
                and any("AMBIGUOUS_VERDICT" in e for e in rep["errors"]),
                f"rc={rc}, ev={rep['evidence_verdict']}, ed={rep['editorial_verdict']}",
            )

            # 19. Section A status cell copied from template "PASS / FAIL / N/A" -> MUST FAIL
            tpl_ed_table = FULL_EDITORIAL_TABLE.replace(
                "| Practical reader usefulness | PASS |",
                "| Practical reader usefulness | PASS / FAIL / N/A |",
            )
            p_tpl_a, _ = make_post(td, "tpl-sec-a", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_tpl_a = init_assessment(td, p_tpl_a, verdict="PUBLISH", editorial_section=tpl_ed_table)
            rc, rep = run_checker(str(p_tpl_a), "--repo-root", str(td), "--manifest", str(a_tpl_a), "--check-links")
            check(
                "V21_template_section_a_status_cell_fails",
                rc == 1 and any("invalid or ambiguous editorial status" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 20. Missing Section B entirely while declaring PUBLISH -> MUST FAIL
            p_nob, _ = make_post(td, "missing-sec-b", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            mf_nob = get_manifest_block(td, p_nob)
            a_nob = td / "missing-sec-b-assessment.md"
            a_nob.write_text(
                f"""# Private Editorial Assessment

- **Evidence verdict:** `PASS`
- **Editorial verdict:** `PASS`
- **Final recommendation:** `PUBLISH`

## Section A — Editorial Notes

{FULL_EDITORIAL_TABLE}

## Section C — Revision Integrity Manifest

{mf_nob}
""",
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_nob), "--repo-root", str(td), "--manifest", str(a_nob), "--check-links")
            check(
                "V21_missing_section_b_fails",
                rc == 1 and any("requires Section B Verification Report" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 21. Section B with a blank Status cell while declaring PUBLISH -> MUST FAIL
            p_blank_b, _ = make_post(td, "blank-sec-b", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_blank_b = init_assessment(td, p_blank_b, verdict="PUBLISH", status_row="")
            rc, rep = run_checker(str(p_blank_b), "--repo-root", str(td), "--manifest", str(a_blank_b), "--check-links")
            check(
                "V21_blank_section_b_status_cell_fails",
                rc == 1 and any("blank Section B Status cell" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 22. Section B with an unrecognised / template status cell (e.g., "TBD" or "VERIFIED-PUBLIC / UNVERIFIED") -> MUST FAIL
            p_bad_b, _ = make_post(td, "bad-sec-b", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_bad_b = init_assessment(td, p_bad_b, verdict="PUBLISH", status_row="VERIFIED-PUBLIC / OK")
            rc, rep = run_checker(str(p_bad_b), "--repo-root", str(td), "--manifest", str(a_bad_b), "--check-links")
            check(
                "V21_ambiguous_section_b_status_cell_fails",
                rc == 1 and any("unrecognised or ambiguous Section B Status" in e for e in rep["errors"]),
                f"rc={rc}",
            )

            # 23–27. Real built-page layout checks at 320px, 390px, 1280px (overflow, figure link matching, visibility, unloaded img, missing Chrome)
            site_dir = td / "_site"
            (site_dir / "assets" / "charts").mkdir(parents=True, exist_ok=True)
            (site_dir / "assets" / "images").mkdir(parents=True, exist_ok=True)
            (site_dir / "assets" / "images" / "hero.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"></svg>',
                encoding="utf-8",
            )
            demo_svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#f3efe4"/></svg>'
            )
            (site_dir / "assets" / "charts" / "layout-demo.svg").write_text(demo_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "wrong-other.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#ffffff"/></svg>',
                encoding="utf-8",
            )
            (site_dir / "assets" / "charts" / "layout-demo-evidence.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#eeeeee"/></svg>',
                encoding="utf-8",
            )
            p_lay, _ = make_post(
                td,
                "layout-demo",
                "Layout test post.\n\n[![Demo chart](/assets/charts/layout-demo.svg)](/assets/charts/layout-demo.svg)\n",
                svg_text=None,
            )
            (td / "assets" / "charts" / "layout-demo.svg").write_text(demo_svg, encoding="utf-8")
            lay_html = site_dir / "2026" / "12" / "30" / "layout-demo" / "index.html"
            lay_html.parent.mkdir(parents=True, exist_ok=True)
            p_lay_tbl, _ = make_post(
                td,
                "layout-table-demo",
                "| Scope | Identifier |\n|---|---|\n| Local | `VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS` |\n",
                demo_svg,
            )
            (site_dir / "assets" / "charts" / "layout-table-demo.svg").write_text(demo_svg, encoding="utf-8")
            lay_tbl_html = site_dir / "2026" / "12" / "30" / "layout-table-demo" / "index.html"
            lay_tbl_html.parent.mkdir(parents=True, exist_ok=True)
            p_lay_tbl_ok, _ = make_post(
                td,
                "layout-table-ok",
                "| Scope | Identifier |\n|---|---|\n| Local | `VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS` |\n\n"
                "[![Demo chart](/assets/charts/layout-table-demo.svg)](/assets/charts/layout-table-demo.svg)\n",
                svg_text=None,
            )
            lay_tbl_ok_html = site_dir / "2026" / "12" / "30" / "layout-table-ok" / "index.html"
            lay_tbl_ok_html.parent.mkdir(parents=True, exist_ok=True)

            # 23. Missing Chrome when --check-layout explicitly requested -> MUST FAIL closed (rc=1); normal run without --check-layout stays rc=0
            lay_html.write_text(
                render_layout_html(
                    "Fixture layout-demo",
                    '<p>Layout test post.</p><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc_no_chrome, rep_no_chrome = run_checker(
                str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir), "--chrome-bin", "/nonexistent/chrome-binary"
            )
            rc_plain, rep_plain = run_checker(str(p_lay), "--repo-root", str(td))
            check(
                "V22_missing_chrome_fails_closed_when_requested",
                rc_no_chrome == 1
                and any("LAYOUT_CHECK_UNAVAILABLE" in e for e in rep_no_chrome["errors"])
                and rc_plain == 0,
                f"rc_layout={rc_no_chrome}, rc_plain={rc_plain}",
            )

            # 24. Overflow + missing figure link -> MUST FAIL
            lay_tbl_html.write_text(
                render_layout_html(
                    "Fixture layout-table-demo",
                    '<table><thead><tr><th>Scope</th><th>Identifier</th></tr></thead>'
                    '<tbody><tr><td>Local</td><td><code>VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS</code></td></tr></tbody></table>'
                    '<figure class="article-chart"><img src="/assets/charts/layout-table-demo.svg" alt="Demo chart"></figure>',
                    extra_css="table{border-collapse:collapse}",
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay_tbl), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "V22_built_page_overflow_and_missing_link_fails",
                rc == 1
                and any("HORIZONTAL_OVERFLOW (f320)" in e for e in rep["errors"])
                and any("HORIZONTAL_OVERFLOW (f390)" in e for e in rep["errors"])
                and any("MISSING_FIGURE_LINK" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:3]}",
            )

            # 25. Mismatched figure link targets (both unrelated /wrong-other.svg AND sibling-prefix /layout-demo-evidence.svg) -> MUST FAIL
            (td / "assets" / "charts" / "wrong-other.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#ffffff"/></svg>',
                encoding="utf-8",
            )
            (td / "assets" / "charts" / "layout-demo-evidence.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#eeeeee"/></svg>',
                encoding="utf-8",
            )
            p_mismatch, _ = make_post(
                td,
                "layout-mismatch",
                "Layout mismatch post.\n\n"
                "[![Demo chart](/assets/charts/layout-demo.svg)](/assets/charts/wrong-other.svg)\n\n"
                "[![Demo chart 2](/assets/charts/layout-demo.svg)](/assets/charts/layout-demo-evidence.svg)\n",
                svg_text=None,
            )
            mismatch_html = site_dir / "2026" / "12" / "30" / "layout-mismatch" / "index.html"
            mismatch_html.parent.mkdir(parents=True, exist_ok=True)
            mismatch_html.write_text(
                render_layout_html(
                    "Fixture layout-mismatch",
                    '<p>Layout mismatch post.</p>'
                    '<figure class="article-chart"><a href="/assets/charts/wrong-other.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>'
                    '<figure class="article-chart"><a href="/assets/charts/layout-demo-evidence.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart 2"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_mismatch), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            mismatches_320 = [e for e in rep["errors"] if "MISMATCHED_FIGURE_LINK (f320)" in e]
            check(
                "V22_mismatched_figure_link_target_fails",
                rc == 1
                and any("wrong-other.svg" in e for e in mismatches_320)
                and any("layout-demo-evidence.svg" in e for e in mismatches_320),
                f"rc={rc}, mismatches_320={len(mismatches_320)}",
            )

            # 26. Hidden figure link + unloaded corrupt image (present in both source & _site with matching SHA) -> MUST FAIL
            corrupt_svg = "not valid svg payload"
            (td / "assets" / "charts" / "corrupt-chart.svg").write_text(corrupt_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "corrupt-chart.svg").write_text(corrupt_svg, encoding="utf-8")
            p_unloaded, _ = make_post(
                td,
                "layout-unloaded",
                "Unloaded image test. [Hidden link](/assets/charts/layout-demo.svg)\n\n"
                "![Demo](/assets/charts/layout-demo.svg)\n\n"
                "[![Broken](/assets/charts/corrupt-chart.svg)](/assets/charts/corrupt-chart.svg)\n",
                svg_text=None,
            )
            unloaded_html = site_dir / "2026" / "12" / "30" / "layout-unloaded" / "index.html"
            unloaded_html.parent.mkdir(parents=True, exist_ok=True)
            unloaded_html.write_text(
                render_layout_html(
                    "Fixture layout-unloaded",
                    '<p>Unloaded image test.</p>'
                    '<figure class="article-chart"><img src="/assets/charts/layout-demo.svg" alt="Demo chart">'
                    '<a href="/assets/charts/layout-demo.svg" style="display:none">Hidden link</a></figure>'
                    '<figure class="article-chart"><a href="/assets/charts/corrupt-chart.svg">'
                    '<img src="/assets/charts/corrupt-chart.svg" alt="Broken chart"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_unloaded), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "V22_hidden_link_and_unloaded_image_fail",
                rc == 1
                and any("HIDDEN_FIGURE_LINK" in e for e in rep["errors"])
                and any("UNLOADED_FIGURE_IMAGE" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:3]}",
            )

            # 27. Clean positive control: wrapped table + visible matching figure link + loaded image -> MUST PASS
            lay_tbl_ok_html.write_text(
                render_layout_html(
                    "Fixture layout-table-ok",
                    '<table style="overflow-wrap:anywhere"><thead><tr><th>Scope</th><th>Identifier</th></tr></thead>'
                    '<tbody><tr><td>Local</td><td><code>VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS</code></td></tr></tbody></table>'
                    '<figure class="article-chart"><a href="/assets/charts/layout-table-demo.svg"><img src="/assets/charts/layout-table-demo.svg" alt="Demo chart"></a></figure>',
                    extra_css="table{border-collapse:collapse;width:100%}",
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay_tbl_ok), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            vps = rep.get("layout_check", {}).get("viewports", {})
            check(
                "V22_built_page_clean_320_390_1280_passes",
                rc == 0
                and not rep["errors"]
                and all(k in vps and not vps[k]["overflow"] for k in ("f320", "f390", "f1280")),
                f"rc={rc}, widths={[(k, vps.get(k, {}).get('scrollWidth'), vps.get(k, {}).get('clientWidth')) for k in ('f320', 'f390', 'f1280')]}",
            )

            # 28. v2.3.0: Assessment missing the 6th Engineering discovery dimension -> MUST FAIL
            five_dim_only = "\n".join(
                ln for ln in FULL_EDITORIAL_TABLE.splitlines() if "Engineering discovery" not in ln
            ) + "\n"
            p_nodisc, _ = make_post(td, "missing-discovery", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_nodisc = init_assessment(td, p_nodisc, verdict="PUBLISH", editorial_section=five_dim_only)
            rc, rep = run_checker(str(p_nodisc), "--repo-root", str(td), "--manifest", str(a_nodisc), "--check-links")
            check(
                "V23_missing_engineering_discovery_dimension_fails",
                rc == 1 and any("engineering_discovery" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:2]}",
            )

            # 29. v2.3.0: Failed Engineering discovery dimension with green Section B -> MUST FAIL
            failed_disc = FULL_EDITORIAL_TABLE.replace(
                "| Engineering discovery & practice coverage | PASS |",
                "| Engineering discovery & practice coverage | FAIL |",
            )
            p_fdisc, _ = make_post(td, "failed-discovery", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_fdisc = init_assessment(td, p_fdisc, verdict="PUBLISH", editorial_section=failed_disc)
            rc, rep = run_checker(str(p_fdisc), "--repo-root", str(td), "--manifest", str(a_fdisc), "--check-links")
            check(
                "V23_failed_engineering_discovery_dimension_blocks_publish",
                rc == 1 and any("engineering_discovery" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:2]}",
            )

            # ── PR #1456 / v2.4.0 remediation tests (Threads #1–#11, Codex A–E, Section 4) ──

            # 30. Thread #1, #11 & Codex E: Docs have no unsafe shell angle-bracket placeholders,
            # build comes before --check-layout, and dimension counts agree on 6.
            doc_files = [
                REPO_ROOT / "AGENTS.md",
                REPO_ROOT / ".github" / "skills" / "editorial" / "SKILL.md",
                REPO_ROOT / ".github" / "skills" / "jekyll-qa" / "SKILL.md",
            ]
            unsafe_angle_hits = []
            stale_dim_hits = []
            for df in doc_files:
                txt = df.read_text(encoding="utf-8")
                for ln_no, ln in enumerate(txt.splitlines(), start=1):
                    if "check-editorial-verification.py" in ln and re.search(r"<[^>\s]+>", ln):
                        unsafe_angle_hits.append(f"{df.name}:{ln_no}")
                    if re.search(r"\b(?:five\s+dimensions|5-dimension)\b", ln, re.I) and "2.1.0" not in ln:
                        stale_dim_hits.append(f"{df.name}:{ln_no}")
            ed_txt = (REPO_ROOT / ".github" / "skills" / "editorial" / "SKILL.md").read_text(encoding="utf-8")
            val_sec = ed_txt.split("## Validation", 1)[-1]
            build_pos = val_sec.find("bundle exec jekyll build")
            layout_pos = val_sec.find("--check-layout")
            build_before_layout = build_pos != -1 and layout_pos != -1 and build_pos < layout_pos
            check(
                "PR1456_01_11_E_docs_safe_commands_order_and_6_dims",
                not unsafe_angle_hits and not stale_dim_hits and build_before_layout,
                f"unsafe={unsafe_angle_hits}, stale_dims={stale_dim_hits}, build_before_layout={build_before_layout}",
            )

            # 31. Thread #2: Ambiguous choices where second option is unrecognised -> MUST FAIL
            ambig_cases = [
                ("PUBLISH / HOLD", "PASS", "PASS"),
                ("PUBLISH", "PASS / TBD", "PASS"),
                ("PUBLISH", "PASS", "PASS or UNKNOWN"),
            ]
            ambig_ok = True
            ambig_detail = []
            for idx_c, (fv, ev, edv) in enumerate(ambig_cases):
                p_c, _ = make_post(td, f"ambig-t2-{idx_c}", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
                a_c = init_assessment(
                    td,
                    p_c,
                    verdict_header=(
                        f"- **Evidence verdict:** `{ev}`\n"
                        f"- **Editorial verdict:** `{edv}`\n"
                        f"- **Final recommendation:** `{fv}`\n"
                    ),
                )
                rc_c, rep_c = run_checker(str(p_c), "--repo-root", str(td), "--manifest", str(a_c), "--check-links")
                ok_c = (
                    rc_c == 1
                    and any("AMBIGUOUS_VERDICT" in e for e in rep_c["errors"])
                    and rep_c.get("publication_authorized") is False
                )
                ambig_ok = ambig_ok and ok_c
                ambig_detail.append((fv, ev, edv, rc_c))
            check("PR1456_02_ambiguous_verdicts_with_unknown_alt_fail", ambig_ok, f"cases={ambig_detail}")

            # 32. Thread #3: Valid declaration followed by unrecognised/conflicting declaration -> MUST FAIL
            mixed_cases = [
                ("- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n- **Final recommendation:** `TBD`\n"),
                ("- **Evidence verdict:** `PASS`\n- **Evidence verdict:** `TBD`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n"),
                ("- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Editorial verdict:** `HOLD`\n- **Final recommendation:** `PUBLISH`\n"),
            ]
            mixed_ok = True
            mixed_rcs = []
            for idx_m, hdr_m in enumerate(mixed_cases):
                p_m, _ = make_post(td, f"mixed-t3-{idx_m}", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
                a_m = init_assessment(td, p_m, verdict_header=hdr_m)
                rc_m, rep_m = run_checker(str(p_m), "--repo-root", str(td), "--manifest", str(a_m), "--check-links")
                mixed_ok = mixed_ok and rc_m == 1 and any("AMBIGUOUS_VERDICT" in e for e in rep_m["errors"])
                mixed_rcs.append(rc_m)
            check("PR1456_03_mixed_valid_and_unrecognised_verdicts_fail", mixed_ok, f"rcs={mixed_rcs}")

            # 33. Thread #4: Complete Status cell match rejects NOT VERIFIED-PUBLIC, VERIFIED-PUBLIC or TBD, VERIFIED-RECORDED / UNKNOWN
            bad_statuses = ["NOT VERIFIED-PUBLIC", "VERIFIED-PUBLIC or TBD", "VERIFIED-RECORDED / UNKNOWN"]
            t4_ok = True
            t4_rcs = []
            for idx_s, st_bad in enumerate(bad_statuses):
                p_s, _ = make_post(td, f"bad-st-t4-{idx_s}", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
                a_s = init_assessment(td, p_s, verdict="PUBLISH", status_row=st_bad)
                rc_s, rep_s = run_checker(str(p_s), "--repo-root", str(td), "--manifest", str(a_s), "--check-links")
                t4_ok = t4_ok and rc_s == 1 and any("EVIDENCE_GATE_FAILED" in e for e in rep_s["errors"])
                t4_rcs.append((st_bad, rc_s))
            check("PR1456_04_exact_section_b_status_rejects_partial_negation", t4_ok, f"cases={t4_rcs}")

            # 34. Thread #5: Restricted HTTP 401/403/429 block PUBLISH clearance without misclassifying as BROKEN_LINK
            p_rest, _ = make_post(
                td,
                "restricted-all",
                (
                    f"[A](http://127.0.0.1:{port}/unauth) "
                    f"[B](http://127.0.0.1:{port}/forbidden) "
                    f"[C](http://127.0.0.1:{port}/ratelimited).\n"
                ),
                svg_a,
            )
            a_rest = init_assessment(td, p_rest, verdict="PUBLISH")
            rc, rep = run_checker(str(p_rest), "--repo-root", str(td), "--manifest", str(a_rest), "--check-links")
            has_all_3 = all(
                any(f"LINK_UNCHECKED (ACCESS_RESTRICTED {code})" in e for e in rep["errors"])
                for code in (401, 403, 429)
            )
            check(
                "PR1456_05_restricted_401_403_429_block_publish_distinct_from_404",
                rc == 1
                and has_all_3
                and not any("BROKEN_LINK" in e for e in rep["errors"])
                and rep.get("publication_authorized") is False,
                f"rc={rc}, errors={len(rep['errors'])}",
            )

            # 35. Thread #6: Titled MD link, autolink, HTML anchor, reference link checked; fenced/inline code excluded
            p_links, _ = make_post(
                td,
                "link-forms",
                (
                    f'Titled [Doc](http://127.0.0.1:{port}/missing-titled "Guide"), '
                    f'auto <http://127.0.0.1:{port}/missing-auto>, '
                    f'html <a href="http://127.0.0.1:{port}/missing-html">H</a>, '
                    f'ref [R][r1], inline `[Skip](http://127.0.0.1:{port}/inline-skip)`.\n\n'
                    f'[r1]: http://127.0.0.1:{port}/missing-ref "Ref"\n\n'
                    f'```markdown\n[Fenced](http://127.0.0.1:{port}/fenced-skip)\n'
                    f'<http://127.0.0.1:{port}/fenced-auto-skip>\n'
                    f'<a href="http://127.0.0.1:{port}/fenced-html-skip">X</a>\n```\n'
                ),
                svg_a,
            )
            rc, rep = run_checker(str(p_links), "--repo-root", str(td), "--check-links")
            extracted = {o["url"] for o in rep["url_occurrences"]}
            expected_urls = {
                f"http://127.0.0.1:{port}/missing-titled",
                f"http://127.0.0.1:{port}/missing-auto",
                f"http://127.0.0.1:{port}/missing-html",
                f"http://127.0.0.1:{port}/missing-ref",
            }
            # Positive control: all 4 forms pointing to /ok + fenced 404 -> MUST PASS
            p_links_ok, _ = make_post(
                td,
                "link-forms-ok",
                (
                    f'Titled [Doc](http://127.0.0.1:{port}/ok "Guide"), '
                    f'auto <http://127.0.0.1:{port}/ok>, '
                    f'html <a href="http://127.0.0.1:{port}/ok">H</a>.\n\n'
                    f'```bash\ncurl http://127.0.0.1:{port}/fenced-404\n```\n'
                ),
                svg_a,
            )
            rc_ok_l, rep_ok_l = run_checker(str(p_links_ok), "--repo-root", str(td), "--check-links")
            check(
                "PR1456_06_link_extraction_all_forms_and_code_exclusion",
                rc == 1 and extracted == expected_urls and rc_ok_l == 0 and not rep_ok_l["errors"],
                f"rc={rc}, found={len(extracted)}, rc_pos={rc_ok_l}",
            )

            # 36. Thread #7: Verified claim mentioning UNVERIFIED/CONTRADICTED in claim prose -> MUST PASS
            # Updated under v2.5.0 (Finding 2): partial run (--manifest + --check-links without --check-layout)
            # passes with PARTIAL_PASSED and publication_authorized=False; full run with --check-layout + --require-publish
            # authorizes publication.
            (td / "assets" / "charts" / "blocking-word-in-prose.svg").write_text(demo_svg, encoding="utf-8")
            p_prose, _ = make_post(
                td,
                "blocking-word-in-prose",
                f"Valid [Doc](http://127.0.0.1:{port}/ok).\n\n"
                "[![Chart](/assets/charts/blocking-word-in-prose.svg)](/assets/charts/blocking-word-in-prose.svg)\n",
                svg_text=None,
            )
            mf_prose = get_manifest_block(td, p_prose)
            a_prose = td / "blocking-word-prose-assess.md"
            a_prose.write_text(
                f"""# Private Editorial Assessment

- **Evidence verdict:** `PASS`
- **Editorial verdict:** `PASS`
- **Final recommendation:** `PUBLISH`

## Section A — Editorial Notes

{FULL_EDITORIAL_TABLE}

## Section B — Verification Report

| # | Claim & Location | Status | Notes |
|---|---|---|---|
| 1 | The checker emits UNVERIFIED and CONTRADICTED when evidence is missing | ✅ VERIFIED-PUBLIC | Mentions NEEDS-LINK in prose only |

## Section C — Revision Integrity Manifest

{mf_prose}
""",
                encoding="utf-8",
            )
            rc_part, rep_part = run_checker(str(p_prose), "--repo-root", str(td), "--manifest", str(a_prose), "--check-links")
            (site_dir / "assets" / "charts" / "blocking-word-in-prose.svg").write_text(demo_svg, encoding="utf-8")
            prose_html = site_dir / "2026" / "12" / "30" / "blocking-word-in-prose" / "index.html"
            prose_html.parent.mkdir(parents=True, exist_ok=True)
            prose_html.write_text(
                render_layout_html(
                    "Fixture blocking-word-in-prose",
                    f'<p>Valid <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/blocking-word-in-prose.svg"><img src="/assets/charts/blocking-word-in-prose.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(
                str(p_prose), "--repo-root", str(td), "--manifest", str(a_prose),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "PR1456_07_blocking_word_in_verified_claim_prose_passes",
                rc_part == 0
                and rep_part.get("status") == "PARTIAL_PASSED"
                and rep_part.get("publication_authorized") is False
                and rc == 0
                and not rep["errors"]
                and rep.get("publication_authorized") is True,
                f"rc_partial={rc_part}, rc_full={rc}, errors={rep['errors'][:2]}",
            )

            # 37. Thread #8: Ancestor opacity:0 hides figure and link -> MUST FAIL
            lay_html.write_text(
                render_layout_html(
                    "Fixture layout-demo",
                    '<p>Layout test post.</p>'
                    '<div style="opacity:0"><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Hidden chart"></a></figure></div>',
                ),
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "PR1456_08_ancestor_opacity_zero_detected",
                rc == 1
                and any("UNLOADED_FIGURE_IMAGE" in e for e in rep["errors"])
                and any("HIDDEN_FIGURE_LINK" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:3]}",
            )

            # 38. Thread #9 & Codex C: Markdown inline chart (p > img) discovered; missing link fails, linked passes
            p_md_unlinked, _ = make_post(td, "md-unlinked", "Layout test post.\n\n![Markdown chart](/assets/charts/layout-demo.svg)\n", svg_text=None)
            md_unlinked_html = site_dir / "2026" / "12" / "30" / "md-unlinked" / "index.html"
            md_unlinked_html.parent.mkdir(parents=True, exist_ok=True)
            md_unlinked_html.write_text(
                render_layout_html(
                    "Fixture md-unlinked",
                    '<p>Layout test post.</p><p><img src="/assets/charts/layout-demo.svg" alt="Markdown chart"></p>',
                ),
                encoding="utf-8",
            )
            rc_md_fail, rep_md_fail = run_checker(str(p_md_unlinked), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            figs_md = len(rep_md_fail.get("layout_check", {}).get("viewports", {}).get("f320", {}).get("figures", []))
            lay_html.write_text(
                render_layout_html(
                    "Fixture layout-demo",
                    '<p>Layout test post.</p><p><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Markdown chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_md_pass, rep_md_pass = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "PR1456_09_markdown_inline_chart_discovered_neg_and_pos",
                rc_md_fail == 1
                and figs_md == 1
                and any("MISSING_FIGURE_LINK" in e for e in rep_md_fail["errors"])
                and rc_md_pass == 0
                and not rep_md_pass["errors"],
                f"rc_fail={rc_md_fail}, figs={figs_md}, rc_pass={rc_md_pass}",
            )

            # 39. Thread #10: Valid href with ?query and #fragment passes; mismatched href with fragment still fails
            p_qf_ok, _ = make_post(
                td,
                "qf-ok",
                "Query fragment test.\n\n[![Demo chart](/assets/charts/layout-demo.svg)](/assets/charts/layout-demo.svg?v=2#details)\n",
                svg_text=None,
            )
            qf_ok_html = site_dir / "2026" / "12" / "30" / "qf-ok" / "index.html"
            qf_ok_html.parent.mkdir(parents=True, exist_ok=True)
            qf_ok_html.write_text(
                render_layout_html(
                    "Fixture qf-ok",
                    '<p>Query fragment test.</p><figure class="article-chart"><a href="/assets/charts/layout-demo.svg?v=2#details"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc_qf_ok, rep_qf_ok = run_checker(str(p_qf_ok), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            p_qf_bad, _ = make_post(
                td,
                "qf-bad",
                "Query fragment bad.\n\n[![Demo chart](/assets/charts/layout-demo.svg)](/assets/charts/wrong-other.svg?v=2#details)\n",
                svg_text=None,
            )
            qf_bad_html = site_dir / "2026" / "12" / "30" / "qf-bad" / "index.html"
            qf_bad_html.parent.mkdir(parents=True, exist_ok=True)
            qf_bad_html.write_text(
                render_layout_html(
                    "Fixture qf-bad",
                    '<p>Query fragment bad.</p><figure class="article-chart"><a href="/assets/charts/wrong-other.svg?v=2#details"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc_qf_bad, rep_qf_bad = run_checker(str(p_qf_bad), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "PR1456_10_figure_link_query_and_fragment_handling",
                rc_qf_ok == 0
                and not rep_qf_ok["errors"]
                and rc_qf_bad == 1
                and any("MISMATCHED_FIGURE_LINK" in e for e in rep_qf_bad["errors"]),
                f"rc_ok={rc_qf_ok}, rc_bad={rc_qf_bad}",
            )

            # 40. Thread #11: Stale built HTML older than post source -> MUST FAIL with STALE_BUILD
            lay_html.write_text(
                render_layout_html(
                    "Fixture layout-demo",
                    '<p>Layout test post.</p><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>',
                ),
                encoding="utf-8",
            )
            old_ts = p_lay.stat().st_mtime - 60
            os.utime(lay_html, (old_ts, old_ts))
            rc_stale, rep_stale = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            # Restore fresh mtime for clean follow-up
            fresh_ts = p_lay.stat().st_mtime + 10
            os.utime(lay_html, (fresh_ts, fresh_ts))
            check(
                "PR1456_11_stale_built_html_rejected",
                rc_stale == 1 and any("STALE_BUILD" in e for e in rep_stale["errors"]),
                f"rc={rc_stale}, errors={rep_stale['errors'][:2]}",
            )

            # 41. Codex A: Titled Markdown, angle-bracket MD, and HTML images included in SHA-256 manifest; fenced ignored
            (td / "assets" / "charts" / "titled-a.svg").write_text(svg_a, encoding="utf-8")
            (td / "assets" / "charts" / "angled-a.svg").write_text(svg_a, encoding="utf-8")
            (td / "assets" / "charts" / "html-a.svg").write_text(svg_a, encoding="utf-8")
            p_mfa, _ = make_post(
                td,
                "manifest-forms",
                (
                    '![Titled](/assets/charts/titled-a.svg "Chart Title")\n\n'
                    '![Angled](</assets/charts/angled-a.svg> "Angled Title")\n\n'
                    '<img src="/assets/charts/html-a.svg?v=1#top" alt="HTML Chart" />\n\n'
                    '```md\n![Fenced](/assets/charts/fenced-nonexistent.svg)\n```\n'
                ),
                svg_text=None,
            )
            a_mfa = init_assessment(td, p_mfa, verdict="PUBLISH")
            rc_mfa_ok, rep_mfa_ok = run_checker(str(p_mfa), "--repo-root", str(td), "--manifest", str(a_mfa))
            refs_mfa = {a["ref"] for a in rep_mfa_ok["current_manifest"]["assets"]}
            (td / "assets" / "charts" / "titled-a.svg").write_text(svg_b, encoding="utf-8")
            rc_mfa_mut, rep_mfa_mut = run_checker(str(p_mfa), "--repo-root", str(td), "--manifest", str(a_mfa))
            check(
                "PR1456_A_titled_and_html_images_in_manifest",
                rc_mfa_ok == 0
                and {"/assets/charts/titled-a.svg", "/assets/charts/angled-a.svg", "/assets/charts/html-a.svg"}.issubset(refs_mfa)
                and "/assets/charts/fenced-nonexistent.svg" not in refs_mfa
                and rc_mfa_mut == 1
                and any("STALE_VERDICT (illustration modified" in e for e in rep_mfa_mut["errors"]),
                f"rc_ok={rc_mfa_ok}, rc_mut={rc_mfa_mut}, refs={sorted(refs_mfa)}",
            )

            # 42. Codex B: Malformed 2-column duplicate FAIL row in Section A -> MUST FAIL (never silently ignored)
            malformed_sec_a = FULL_EDITORIAL_TABLE + "| Practical reader usefulness | FAIL |\n"
            p_mal, _ = make_post(td, "malformed-sec-a", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_mal = init_assessment(td, p_mal, verdict="PUBLISH", editorial_section=malformed_sec_a)
            rc_mal, rep_mal = run_checker(str(p_mal), "--repo-root", str(td), "--manifest", str(a_mal), "--check-links")
            check(
                "PR1456_B_malformed_duplicate_fail_row_blocks_publish",
                rc_mal == 1 and any("EDITORIAL_GATE_FAILED" in e for e in rep_mal["errors"]),
                f"rc={rc_mal}, errors={rep_mal['errors'][:2]}",
            )

            # 43. Section 4 & Finding 2: Valid REVISE never authorizes publication; --require-publish fails closed
            # on BOTH REVISE AND incomplete runs (omitting --check-layout), and only authorizes when all mandatory checks pass.
            (td / "assets" / "charts" / "clean-ok-full.svg").write_text(demo_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "clean-ok-full.svg").write_text(demo_svg, encoding="utf-8")
            p_ok_full, _ = make_post(
                td,
                "clean-ok-full",
                f"Valid [Doc](http://127.0.0.1:{port}/ok) and [Redirect](http://127.0.0.1:{port}/redirect-ok).\n\n"
                f"## References\n\n1. [Doc](http://127.0.0.1:{port}/ok)\n\n"
                "[![Chart](/assets/charts/clean-ok-full.svg)](/assets/charts/clean-ok-full.svg)\n",
                svg_text=None,
            )
            a_ok_full = init_assessment(td, p_ok_full, verdict="PUBLISH", status_row="✅ VERIFIED-RECORDED")
            ok_html = site_dir / "2026" / "12" / "30" / "clean-ok-full" / "index.html"
            ok_html.parent.mkdir(parents=True, exist_ok=True)
            ok_html.write_text(
                render_layout_html(
                    "Fixture clean-ok-full",
                    f'<p>Valid <a href="http://127.0.0.1:{port}/ok">Doc</a> and '
                    f'<a href="http://127.0.0.1:{port}/redirect-ok">Redirect</a>.</p>'
                    f'<h2>References</h2><ol><li><a href="http://127.0.0.1:{port}/ok">Doc</a></li></ol>'
                    '<p><a href="/assets/charts/clean-ok-full.svg"><img src="/assets/charts/clean-ok-full.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_rev_plain, rep_rev_plain = run_checker(str(p_rev), "--repo-root", str(td), "--manifest", str(a_rev), "--check-links")
            rc_rev_req, rep_rev_req = run_checker(
                str(p_rev), "--repo-root", str(td), "--manifest", str(a_rev), "--check-links", "--require-publish"
            )
            rc_pub_inc, rep_pub_inc = run_checker(
                str(p_ok_full), "--repo-root", str(td), "--manifest", str(a_ok_full), "--check-links", "--require-publish"
            )
            rc_pub_full, rep_pub_full = run_checker(
                str(p_ok_full), "--repo-root", str(td), "--manifest", str(a_ok_full),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "PR1456_S4_revise_never_authorizes_publish_and_require_publish_enforces",
                rc_rev_plain == 0
                and rep_rev_plain.get("status") == "VALID_REVISE"
                and rep_rev_plain.get("publication_authorized") is False
                and rep_rev_plain.get("publication_status") == "BLOCKED_REVISE"
                and rc_rev_req == 1
                and any("PUBLICATION_NOT_AUTHORIZED" in e for e in rep_rev_req["errors"])
                and rc_pub_inc == 1
                and rep_pub_inc.get("publication_authorized") is False
                and rep_pub_inc.get("publication_status") == "BLOCKED_INCOMPLETE"
                and any("INCOMPLETE_VERIFICATION" in e for e in rep_pub_inc["errors"])
                and rc_pub_full == 0
                and rep_pub_full.get("publication_authorized") is True
                and rep_pub_full.get("publication_status") == "AUTHORIZED_FOR_PUBLISH",
                f"rev_status={rep_rev_plain.get('status')}, rc_inc={rc_pub_inc}, rc_full={rc_pub_full}",
            )

            # 44. Thread #1: Copy-paste-safe documented command executes in sh without truncation
            cp_dir = td / "copypaste"
            (cp_dir / "path" / "to").mkdir(parents=True)
            (cp_dir / "_posts").mkdir()
            (cp_dir / "assets" / "images").mkdir(parents=True)
            (cp_dir / "assets" / "images" / "hero.svg").write_text(svg_a, encoding="utf-8")
            cp_post = cp_dir / "_posts" / "2026-12-30-sample.md"
            cp_post.write_text(
                f"---\nlayout: post\ntitle: \"CP\"\ndate: 2026-12-30\nslug: \"sample\"\nimage: /assets/images/hero.svg\n---\nSee [OK](http://127.0.0.1:{port}/ok).\n",
                encoding="utf-8",
            )
            cp_mf = get_manifest_block(cp_dir, cp_post)
            cp_assess = cp_dir / "path" / "to" / "private-assessment.md"
            cp_assess.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n## Section B — Verification Report\n| # | Claim | Status |\n|---|---|---|\n| 1 | OK | ✅ VERIFIED-PUBLIC |\n\n## Section C — Revision Integrity Manifest\n{cp_mf}\n",
                encoding="utf-8",
            )
            cp_html = cp_dir / "_site" / "2026" / "12" / "30" / "sample" / "index.html"
            cp_html.parent.mkdir(parents=True)
            (cp_dir / "_site" / "assets" / "images").mkdir(parents=True)
            (cp_dir / "_site" / "assets" / "images" / "hero.svg").write_text(svg_a, encoding="utf-8")
            cp_html.write_text(
                render_layout_html("CP", f'<p>See <a href="http://127.0.0.1:{port}/ok">OK</a>.</p>'),
                encoding="utf-8",
            )
            orig_size = cp_post.stat().st_size
            sh_proc = subprocess.run(
                [
                    "sh",
                    "-c",
                    f'python3 "{CHECKER}" --manifest path/to/private-assessment.md _posts/2026-12-30-sample.md --check-links --check-layout --require-publish',
                ],
                cwd=str(cp_dir),
                capture_output=True,
                text=True,
            )
            check(
                "PR1456_copy_paste_safe_documented_command_executes",
                sh_proc.returncode == 0 and cp_post.stat().st_size == orig_size and "AUTHORIZED_FOR_PUBLISH" in sh_proc.stdout,
                f"rc={sh_proc.returncode}, size_preserved={cp_post.stat().st_size == orig_size}",
            )

            # ── Independent adversarial review regression tests (HIGH #1–#5, MEDIUM #6–#13, MINOR #14/#18) ──

            # 45. ADV #1: Escaped pipes (`\|`) in Section B neither bypass blocking status nor false-reject prose
            (td / "assets" / "charts" / "escaped-pipe.svg").write_text(demo_svg, encoding="utf-8")
            p_ep, _ = make_post(
                td,
                "escaped-pipe",
                f"Valid [Doc](http://127.0.0.1:{port}/ok).\n\n"
                "[![Chart](/assets/charts/escaped-pipe.svg)](/assets/charts/escaped-pipe.svg)\n",
                svg_text=None,
            )
            (site_dir / "assets" / "charts" / "escaped-pipe.svg").write_text(demo_svg, encoding="utf-8")
            ep_html = site_dir / "2026" / "12" / "30" / "escaped-pipe" / "index.html"
            ep_html.parent.mkdir(parents=True, exist_ok=True)
            ep_html.write_text(
                render_layout_html(
                    "Fixture escaped-pipe",
                    f'<p>Valid <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/escaped-pipe.svg"><img src="/assets/charts/escaped-pipe.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            mf_ep = get_manifest_block(td, p_ep)
            a_ep_bypass = td / "ep-bypass.md"
            a_ep_bypass.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n| # | Claim | Status | Notes |\n|---|---|---|---|\n"
                f"| 1 | Foo \\| VERIFIED-PUBLIC | ❌ UNVERIFIED | hidden |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            a_ep_ok = td / "ep-ok.md"
            a_ep_ok.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n| # | Claim | Status | Notes |\n|---|---|---|---|\n"
                f"| 1 | Checks `PUBLISH \\| REVISE` | ✅ VERIFIED-PUBLIC | ok |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_ep_b, rep_ep_b = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_ep_bypass), "--check-links")
            rc_ep_part, rep_ep_part = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_ep_ok), "--check-links")
            rc_ep_ok, rep_ep_ok = run_checker(
                str(p_ep), "--repo-root", str(td), "--manifest", str(a_ep_ok),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "ADV_01_escaped_pipes_no_bypass_and_no_false_rejection",
                rc_ep_b == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_ep_b["errors"])
                and rc_ep_part == 0
                and rep_ep_part.get("publication_authorized") is False
                and rc_ep_ok == 0
                and rep_ep_ok.get("publication_authorized") is True,
                f"rc_bypass={rc_ep_b}, rc_partial={rc_ep_part}, rc_full={rc_ep_ok}",
            )

            # 46. ADV #2: Data row containing 'Status' and duplicate Status columns both fail closed
            a_st_row = td / "status-data-row.md"
            a_st_row.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n| # | Claim | Status |\n|---|---|---|\n"
                f"| 1 | Status | ❌ UNVERIFIED |\n| 2 | VERIFIED-PUBLIC | ❌ CONTRADICTED |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            a_dup_col = td / "dup-status-col.md"
            a_dup_col.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n| # | Claim | Status | Status |\n|---|---|---|---|\n"
                f"| 1 | Ok | ✅ VERIFIED-PUBLIC | ❌ CONTRADICTED |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_sr, rep_sr = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_st_row), "--check-links")
            rc_dc, rep_dc = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_dup_col), "--check-links")
            check(
                "ADV_02_status_data_row_and_duplicate_status_cols_fail",
                rc_sr == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_sr["errors"])
                and rc_dc == 1
                and any("duplicate Status columns" in e for e in rep_dc["errors"]),
                f"rc_status_row={rc_sr}, rc_dup_col={rc_dc}",
            )

            # 47. ADV #3: Multiline HTML/MD links & images, col-0 inline triple-backticks, and exact backtick run spans
            (td / "assets" / "charts" / "ml-img.svg").write_text(svg_a, encoding="utf-8")
            p_ml, _ = make_post(
                td,
                "multiline-and-backticks",
                (
                    f'<a\n  href="http://127.0.0.1:{port}/missing-ml-html">ml</a>\n\n'
                    f'[split\nlink](http://127.0.0.1:{port}/missing-ml-md)\n\n'
                    f'<img\n  src="/assets/charts/ml-img.svg"\n  alt="ml"\n/>\n\n'
                    f'```inline-fence-not-block``` followed by [after](http://127.0.0.1:{port}/missing-after-col0)\n\n'
                    f'`c1` and `c2` ``not-closed`` [real](http://127.0.0.1:{port}/missing-after-bt)\n'
                ),
                svg_text=None,
            )
            rc_ml, rep_ml = run_checker(str(p_ml), "--repo-root", str(td), "--check-links")
            ml_urls = {o["url"] for o in rep_ml["url_occurrences"]}
            ml_assets = {a["ref"] for a in rep_ml["current_manifest"]["assets"]}
            expected_ml = {
                f"http://127.0.0.1:{port}/missing-ml-html",
                f"http://127.0.0.1:{port}/missing-ml-md",
                f"http://127.0.0.1:{port}/missing-after-col0",
                f"http://127.0.0.1:{port}/missing-after-bt",
            }
            check(
                "ADV_03_multiline_links_images_and_col0_inline_backticks",
                rc_ml == 1 and ml_urls == expected_ml and "/assets/charts/ml-img.svg" in ml_assets,
                f"rc={rc_ml}, urls_found={len(ml_urls)}, has_ml_img={'/assets/charts/ml-img.svg' in ml_assets}",
            )

            # 48. ADV #4: Conflicting verdict declared in Section B fails closed as AMBIGUOUS_VERDICT
            a_secb_conf = td / "secb-conflict.md"
            a_secb_conf.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n- **Evidence verdict:** `FAIL`\n- **Final recommendation:** `REVISE`\n\n"
                f"| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_sbc, rep_sbc = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_secb_conf), "--check-links")
            check(
                "ADV_04_conflicting_verdict_in_section_b_fails",
                rc_sbc == 1 and any("AMBIGUOUS_VERDICT" in e for e in rep_sbc["errors"]),
                f"rc={rc_sbc}, verdicts={rep_sbc.get('assessment_verdict')}/{rep_sbc.get('evidence_verdict')}",
            )

            # 49. ADV #5: Pipe-table row without leading `|` in Section B is checked (not skipped)
            a_bare = td / "bare-pipe-row.md"
            a_bare.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A — Editorial Notes\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B — Verification Report\n| # | Claim | Status |\n|---|---|---|\n"
                f"| 1 | Ok | ✅ VERIFIED-PUBLIC |\n2 | Bad claim | ❌ UNVERIFIED\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_bare, rep_bare = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare), "--check-links")
            check(
                "ADV_05_bare_pipe_row_without_leading_pipe_detected",
                rc_bare == 1 and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_bare["errors"]),
                f"rc={rc_bare}, errors={rep_bare['errors'][:1]}",
            )

            # 50. ADV #6 & #7: Non-canonical emoji FAIL in Section A + contradictory commentary in verdict both fail
            non_canon_a = FULL_EDITORIAL_TABLE + "| Extra custom check | ❌ FAIL | This failed badly in testing. |\n"
            a_nc = init_assessment(td, p_ep, verdict="PUBLISH", editorial_section=non_canon_a)
            rc_nc, rep_nc = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_nc), "--check-links")
            a_comm = init_assessment(
                td,
                p_ep,
                verdict_header="- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH (or HOLD)`\n",
            )
            rc_cm, rep_cm = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_comm), "--check-links")
            check(
                "ADV_06_07_non_canonical_emoji_fail_and_contradictory_note",
                rc_nc == 1
                and any("failed editorial judgement row" in e for e in rep_nc["errors"])
                and rc_cm == 1
                and any("AMBIGUOUS_VERDICT" in e for e in rep_cm["errors"]),
                f"rc_non_canon={rc_nc}, rc_comment={rc_cm}",
            )

            # 51. ADV #8 & #9: Divergent built asset SHA triggers STALE_BUILD (with relative path) + single-axis overflow-x:hidden fails
            (td / "assets" / "charts" / "stale-asset-demo.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400"><rect width="960" height="400" fill="#111"/></svg>',
                encoding="utf-8",
            )
            (site_dir / "assets" / "charts" / "stale-asset-demo.svg").write_text(demo_svg, encoding="utf-8")
            p_sha_lay, _ = make_post(td, "sha-stale", "[![C](/assets/charts/stale-asset-demo.svg)](/assets/charts/stale-asset-demo.svg)\n", svg_text=None)
            sha_html = site_dir / "2026" / "12" / "30" / "sha-stale" / "index.html"
            sha_html.parent.mkdir(parents=True, exist_ok=True)
            sha_html.write_text(
                render_layout_html(
                    "Fixture sha-stale",
                    '<p><a href="/assets/charts/stale-asset-demo.svg"><img src="/assets/charts/stale-asset-demo.svg" alt="C"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_sha_stale, rep_sha_stale = run_checker(str(p_sha_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            # Single-axis overflow-x: hidden with width: 0
            lay_html.write_text(
                render_layout_html(
                    "Fixture layout-demo",
                    '<p>Layout test post.</p>'
                    '<div style="overflow-x:hidden;width:0"><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure></div>',
                ),
                encoding="utf-8",
            )
            rc_ox, rep_ox = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            no_abs_leak = not any("/Users/" in e or "/var/" in e for e in rep_sha_stale["errors"])
            check(
                "ADV_08_09_stale_asset_sha_relative_path_and_overflow_x_hidden",
                rc_sha_stale == 1
                and any("STALE_BUILD" in e for e in rep_sha_stale["errors"])
                and no_abs_leak
                and rc_ox == 1
                and any("UNLOADED_FIGURE_IMAGE" in e for e in rep_ox["errors"]),
                f"rc_sha_stale={rc_sha_stale}, no_abs_leak={no_abs_leak}, rc_ox={rc_ox}",
            )

            # 52. ADV #11 & #13: Malformed Section A on REVISE fails; corrupted/non-dict manifest JSON returns error without crashing
            bad_rev_a = FULL_EDITORIAL_TABLE.replace(
                "| Practical reader usefulness | PASS |",
                "| Practical reader usefulness | PASS / FAIL |",
            )
            a_bad_rev = init_assessment(
                td, p_ep, verdict="REVISE", evidence_verdict="PASS", editorial_verdict="FAIL", editorial_section=bad_rev_a
            )
            rc_br, rep_br = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bad_rev), "--check-links")
            a_bad_json = td / "bad-json-manifest.md"
            a_bad_json.write_text(
                "# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                "## Section C\n<!-- verification-manifest\n{broken json\n-->\n",
                encoding="utf-8",
            )
            rc_bj, rep_bj = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bad_json), "--check-links")
            check(
                "ADV_11_13_malformed_revise_sec_a_and_corrupt_manifest_json",
                rc_br == 1
                and any("EDITORIAL_GATE_FAILED" in e for e in rep_br["errors"])
                and rc_bj == 1
                and any("INVALID_MANIFEST_JSON" in e for e in rep_bj["errors"]),
                f"rc_bad_rev={rc_br}, rc_bad_json={rc_bj}",
            )

            # 53. ADV #14 & #18: Non-image same-stem link (.txt) rejected; bare \u2139 (without \ufe0f) accepted
            (site_dir / "assets" / "charts" / "layout-demo.txt").write_text("not an image", encoding="utf-8")
            p_txt_lnk, _ = make_post(
                td,
                "layout-txt-lnk",
                "Non-image target test.\n\n[![C](/assets/charts/layout-demo.svg)](/assets/charts/layout-demo.txt)\n",
                svg_text=None,
            )
            txt_lnk_html = site_dir / "2026" / "12" / "30" / "layout-txt-lnk" / "index.html"
            txt_lnk_html.parent.mkdir(parents=True, exist_ok=True)
            txt_lnk_html.write_text(
                render_layout_html(
                    "Fixture layout-txt-lnk",
                    '<p>Non-image target test.</p>'
                    '<figure class="article-chart"><a href="/assets/charts/layout-demo.txt"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc_txt_lnk, rep_txt_lnk = run_checker(str(p_txt_lnk), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            a_bare_em = init_assessment(td, p_ep, verdict="PUBLISH", status_row="\u2139 OPINION-BOUNDED")
            rc_be_part, rep_be_part = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare_em), "--check-links")
            rc_be, rep_be = run_checker(
                str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare_em),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "ADV_14_18_non_image_stem_rejected_and_bare_emoji_accepted",
                rc_txt_lnk == 1
                and any("MISMATCHED_FIGURE_LINK" in e for e in rep_txt_lnk["errors"])
                and rc_be_part == 0
                and rep_be_part.get("publication_authorized") is False
                and rc_be == 0
                and rep_be.get("publication_authorized") is True,
                f"rc_txt={rc_txt_lnk}, rc_bare_emoji={rc_be}",
            )

            # ── Round 2 independent adversarial review regression tests (54–59) ──

            # 54. R2 HIGH #1 & #2: Unescaped pipe column shift + double-backslash pipe (`\\|`) both fail closed
            a_shift = td / "r2-col-shift.md"
            a_shift.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status | Notes |\n|---|---|---|---|\n"
                f"| 1 | Compares `a | VERIFIED-PUBLIC` | ❌ UNVERIFIED | ok |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            a_dbl_bs = td / "r2-dbl-bs.md"
            a_dbl_bs.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status | Notes |\n|---|---|---|---|\n"
                f"| 1 | path C:\\\\| ❌ UNVERIFIED | ✅ VERIFIED-PUBLIC | ok |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_sh, rep_sh = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_shift), "--check-links")
            rc_db, rep_db = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_dbl_bs), "--check-links")
            check(
                "R2_01_col_shift_and_double_backslash_pipe_fail",
                rc_sh == 1
                and any("expected 4 columns" in e for e in rep_sh["errors"])
                and rc_db == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e or "expected 4 columns" in e for e in rep_db["errors"]),
                f"rc_shift={rc_sh}, rc_dbl_bs={rc_db}",
            )

            # 55. R2 HIGH #3: Bare-pipe GFM tables (no leading `|`) after blank line detected in Section A and Section B
            a_bare_b2 = td / "r2-bare-secb.md"
            a_bare_b2.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f"# | Claim | Status\n---|------|---\n2 | Broken | ❌ UNVERIFIED\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            a_bare_a2 = td / "r2-bare-seca.md"
            a_bare_a2.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n"
                f"Dimension | Status | Reason & Evidence\n---|---|---\n"
                f"Practical reader usefulness | FAIL | Actually fails reader usefulness badly.\n\n"
                f"## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_bb2, rep_bb2 = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare_b2), "--check-links")
            rc_ba2, rep_ba2 = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare_a2), "--check-links")
            check(
                "R2_02_bare_pipe_gfm_tables_after_blank_line_detected",
                rc_bb2 == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_bb2["errors"])
                and rc_ba2 == 1
                and any("EDITORIAL_GATE_FAILED" in e for e in rep_ba2["errors"]),
                f"rc_bare_b={rc_bb2}, rc_bare_a={rc_ba2}",
            )

            # 56. R2 HIGH #4: 4-space indented fences are NOT fences; unclosed fences fail closed in posts & assessments
            p_ind, _ = make_post(
                td, "indented-fence", f"    ```text\n\n[Broken](http://127.0.0.1:{port}/missing-ind)\n", svg_a
            )
            rc_ind, rep_ind = run_checker(str(p_ind), "--repo-root", str(td), "--check-links")
            p_unc, _ = make_post(td, "unclosed-fence", "```text\nunclosed block\n", svg_a)
            rc_unc, rep_unc = run_checker(str(p_unc), "--repo-root", str(td))
            a_unc = td / "r2-unclosed-assess.md"
            a_unc.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f"```text\n- **Final recommendation:** `REVISE`\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_aunc, rep_aunc = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_unc), "--check-links")
            check(
                "R2_03_indented_and_unclosed_fences_cannot_hide_evidence",
                rc_ind == 1
                and any("BROKEN_LINK (404)" in e for e in rep_ind["errors"])
                and rc_unc == 1
                and any("UNCLOSED_CODE_FENCE" in e for e in rep_unc["errors"])
                and rc_aunc == 1
                and any("UNCLOSED_CODE_FENCE" in e for e in rep_aunc["errors"]),
                f"rc_ind={rc_ind}, rc_unc={rc_unc}, rc_aunc={rc_aunc}",
            )

            # 57. R2 HIGH #5: Unhashable assets[].ref in manifest returns INVALID_MANIFEST_JSON without crashing
            a_unhash = td / "r2-unhashable-ref.md"
            a_unhash.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                '## Section C\n<!-- verification-manifest\n{"post": {"sha256": "abc"}, "assets": [{"ref": ["bad"], "sha256": "x"}]}\n-->\n',
                encoding="utf-8",
            )
            rc_uh, rep_uh = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_unhash))
            check(
                "R2_04_unhashable_manifest_asset_ref_no_crash",
                rc_uh == 1 and any("INVALID_MANIFEST_JSON" in e for e in rep_uh["errors"]),
                f"rc={rc_uh}",
            )

            # 58. R2 MEDIUM #1, #2, #3: Contradictory emoji `❌ PASS`, conditional commentary, and blockquoted conflicting verdict all fail
            bad_em_a = FULL_EDITORIAL_TABLE.replace(
                "| Practical reader usefulness | PASS |",
                "| Practical reader usefulness | ❌ PASS |",
            )
            a_bad_em = init_assessment(td, p_ep, verdict="PUBLISH", editorial_section=bad_em_a)
            rc_bem, rep_bem = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bad_em), "--check-links")
            a_cond = init_assessment(
                td,
                p_ep,
                verdict_header="- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH (conditional on fixing link)`\n",
            )
            rc_cnd, rep_cnd = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_cond), "--check-links")
            a_bq = init_assessment(
                td,
                p_ep,
                verdict_header="- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n> **Final recommendation:** `REVISE`\n",
            )
            rc_bq, rep_bq = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bq), "--check-links")
            check(
                "R2_05_contradictory_emoji_conditional_note_and_quoted_verdict",
                rc_bem == 1
                and any("EDITORIAL_GATE_FAILED" in e for e in rep_bem["errors"])
                and rc_cnd == 1
                and any("AMBIGUOUS_VERDICT" in e for e in rep_cnd["errors"])
                and rc_bq == 1
                and any("AMBIGUOUS_VERDICT" in e for e in rep_bq["errors"]),
                f"rc_emoji={rc_bem}, rc_cond={rc_cnd}, rc_bq={rc_bq}",
            )

            # 59. R2 MEDIUM #4 & #5: Missing built hero asset triggers STALE_BUILD; &amp; in query string unescaped cleanly
            p_amp, _ = make_post(
                td,
                "layout-amp",
                "Ampersand query test.\n\n[![C](/assets/charts/layout-demo.svg)](/assets/charts/layout-demo.svg?x=1&y=2)\n",
                svg_text=None,
            )
            amp_html = site_dir / "2026" / "12" / "30" / "layout-amp" / "index.html"
            amp_html.parent.mkdir(parents=True, exist_ok=True)
            amp_html.write_text(
                render_layout_html(
                    "Fixture layout-amp",
                    '<p>Ampersand query test.</p>'
                    '<figure class="article-chart"><a href="/assets/charts/layout-demo.svg?x=1&amp;y=2"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure>',
                ),
                encoding="utf-8",
            )
            rc_amp, rep_amp = run_checker(str(p_amp), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            amp_href = rep_amp.get("layout_check", {}).get("viewports", {}).get("f320", {}).get("figures", [{}])[0].get("links", [{}])[0].get("href", "")
            # Now remove hero.svg from _site and confirm STALE_BUILD fires even though index.html is fresh
            (site_dir / "assets" / "images" / "hero.svg").unlink()
            rc_mhero, rep_mhero = run_checker(str(p_amp), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            # Restore hero.svg in _site for subsequent layout tests
            (site_dir / "assets" / "images" / "hero.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"></svg>',
                encoding="utf-8",
            )
            check(
                "R2_06_unescaped_query_amp_and_missing_built_hero_stale",
                rc_amp == 0
                and amp_href == "/assets/charts/layout-demo.svg?x=1&y=2"
                and rc_mhero == 1
                and any("STALE_BUILD" in e for e in rep_mhero["errors"]),
                f"rc_amp={rc_amp}, amp_href={amp_href}, rc_mhero={rc_mhero}, amp_errs={rep_amp['errors'][:2]}",
            )

            # ── Round 3 independent adversarial review regression tests (60–62) ──

            # 60. R3 HIGH #1: Single-dash GFM separators (`-|-|-`, `| - | - | - |`) work for bare-pipe & leading-pipe tables
            a_sd_b = td / "r3-single-dash-secb.md"
            a_sd_b.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n| - | - | - |\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f"# | Claim | Status\n-|---|-\n2 | Bad | ❌ UNVERIFIED\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            a_sd_ok = td / "r3-single-dash-ok.md"
            a_sd_ok.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n| - | - | - |\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f"## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_sdb, rep_sdb = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_sd_b), "--check-links")
            rc_sd_part, rep_sd_part = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_sd_ok), "--check-links")
            rc_sdok, rep_sdok = run_checker(
                str(p_ep), "--repo-root", str(td), "--manifest", str(a_sd_ok),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "R3_01_single_dash_gfm_separators_neg_and_pos",
                rc_sdb == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_sdb["errors"])
                and rc_sd_part == 0
                and rep_sd_part.get("publication_authorized") is False
                and rc_sdok == 0
                and rep_sdok.get("publication_authorized") is True,
                f"rc_bypass={rc_sdb}, rc_partial={rc_sd_part}, rc_full={rc_sdok}",
            )

            # 61. R3 HIGH #2 & MEDIUM #4: Any trailing verdict qualifier fails closed; underscore bold `__Final recommendation:__` parsed
            qual_cases = [
                "- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH (not ready)`\n",
                "- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH — after fixing 404`\n",
                "- **Evidence verdict:** `PASS (2 links unchecked)`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n",
                "- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n__Final recommendation:__ `REVISE`\n",
            ]
            r3_q_rcs = []
            for q_i, q_hdr in enumerate(qual_cases):
                a_q = init_assessment(td, p_ep, verdict_header=q_hdr)
                rc_q, rep_q = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_q), "--check-links")
                r3_q_rcs.append((q_i, rc_q, any("AMBIGUOUS_VERDICT" in e for e in rep_q["errors"])))
            check(
                "R3_02_trailing_verdict_qualifiers_and_underscore_bold_fail",
                all(rc_q == 1 and has_amb for _, rc_q, has_amb in r3_q_rcs),
                f"cases={r3_q_rcs}",
            )

            # 62. R3 MEDIUM #1 & #2: Duplicate assets[].ref and fenced-vs-duplicate manifests fail closed
            a_dup_ref = td / "r3-dup-asset-ref.md"
            p_ep_sha = json.loads(mf_ep.split("\n", 1)[1].rsplit("\n", 1)[0])["post"]["sha256"]
            hero_sha = json.loads(mf_ep.split("\n", 1)[1].rsplit("\n", 1)[0])["assets"][0]["sha256"]
            a_dup_ref.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f'## Section C\n<!-- verification-manifest\n{{"post": {{"sha256": "{p_ep_sha}"}}, "assets": [{{"ref": "/assets/images/hero.svg", "sha256": "WRONG"}}, {{"ref": "/assets/images/hero.svg", "sha256": "{hero_sha}"}}]}}\n-->\n',
                encoding="utf-8",
            )
            a_fenced_mf = td / "r3-fenced-manifest.md"
            a_fenced_mf.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n```html\n{mf_ep}\n```\n{FULL_EDITORIAL_TABLE}\n## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f'## Section C\n<!-- verification-manifest\n{{"post": {{"sha256": "STALE_HASH"}}, "assets": []}}\n-->\n',
                encoding="utf-8",
            )
            rc_dr, rep_dr = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_dup_ref), "--check-links")
            rc_fm, rep_fm = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_fenced_mf), "--check-links")
            check(
                "R3_03_duplicate_asset_ref_and_fenced_manifest_blocked",
                rc_dr == 1
                and any("duplicate asset ref" in e for e in rep_dr["errors"])
                and rc_fm == 1
                and any("STALE_VERDICT" in e for e in rep_fm["errors"]),
                f"rc_dup_ref={rc_dr}, rc_fenced_mf={rc_fm}",
            )

            # ── Codex v2.5.0 independent findings regression tests (Findings 1–4, 63–72) ──

            # 63. Finding 1 (Case A): Separate full-size link target [![Chart](linked.svg)](linked-full.svg)
            # MUST be recorded in SHA-256 manifest and mutating ONLY linked-full.svg MUST return STALE_VERDICT.
            linked_svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#f3efe4"/><text x="20" y="40">Thumb</text></svg>'
            )
            linked_full_svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#f3efe4"/><text x="20" y="40">Full v1</text></svg>'
            )
            linked_full_v2 = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#f3efe4"/><text x="20" y="40">Full v2 mutated</text></svg>'
            )
            (td / "assets" / "charts" / "c1-linked.svg").write_text(linked_svg, encoding="utf-8")
            (td / "assets" / "charts" / "c1-linked-full.svg").write_text(linked_full_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-linked.svg").write_text(linked_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-linked-full.svg").write_text(linked_full_svg, encoding="utf-8")
            p_c1a, _ = make_post(
                td,
                "c1-linked",
                f"See [Doc](http://127.0.0.1:{port}/ok).\n\n"
                "[![Chart](/assets/charts/c1-linked.svg)](/assets/charts/c1-linked-full.svg)\n",
                svg_text=None,
            )
            a_c1a = init_assessment(td, p_c1a, verdict="PUBLISH")
            c1a_html = site_dir / "2026" / "12" / "30" / "c1-linked" / "index.html"
            c1a_html.parent.mkdir(parents=True, exist_ok=True)
            c1a_html.write_text(
                render_layout_html(
                    "Fixture c1-linked",
                    f'<p>See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/c1-linked-full.svg"><img src="/assets/charts/c1-linked.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_c1a_ok, rep_c1a_ok = run_checker(
                str(p_c1a), "--repo-root", str(td), "--manifest", str(a_c1a),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            c1a_refs = {a["ref"] for a in rep_c1a_ok["current_manifest"]["assets"]}
            # Now mutate ONLY the separate full-size target and rebuild _site
            (td / "assets" / "charts" / "c1-linked-full.svg").write_text(linked_full_v2, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-linked-full.svg").write_text(linked_full_v2, encoding="utf-8")
            os.utime(c1a_html, None)
            rc_c1a_mut, rep_c1a_mut = run_checker(
                str(p_c1a), "--repo-root", str(td), "--manifest", str(a_c1a),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "V25_F1A_separate_fullsize_target_in_manifest_and_stale_on_mutation",
                rc_c1a_ok == 0
                and rep_c1a_ok.get("publication_authorized") is True
                and {"/assets/charts/c1-linked.svg", "/assets/charts/c1-linked-full.svg"}.issubset(c1a_refs)
                and rc_c1a_mut == 1
                and rep_c1a_mut.get("publication_authorized") is False
                and any("STALE_VERDICT (illustration modified" in e and "c1-linked-full.svg" in e for e in rep_c1a_mut["errors"]),
                f"rc_ok={rc_c1a_ok}, rc_mut={rc_c1a_mut}, refs={sorted(c1a_refs)}",
            )

            # 64. Finding 1 (Case B): Nested reference-style image [![Chart][fig]](/assets/charts/c1-nested.svg)
            # plus shortcut reference image ![fig2] MUST be in manifest; mutating or removing invalidates assessment.
            (td / "assets" / "charts" / "c1-nested.svg").write_text(linked_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-nested.svg").write_text(linked_svg, encoding="utf-8")
            (td / "assets" / "charts" / "c1-shortcut.svg").write_text(linked_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-shortcut.svg").write_text(linked_svg, encoding="utf-8")
            p_c1b, _ = make_post(
                td,
                "c1-nested",
                f"See [Doc](http://127.0.0.1:{port}/ok).\n\n"
                "[![Chart][fig]](/assets/charts/c1-nested.svg)\n\n"
                "[![Shortcut][fig2]](/assets/charts/c1-shortcut.svg)\n\n"
                '[fig]: /assets/charts/c1-nested.svg "Chart"\n'
                '[fig2]: /assets/charts/c1-shortcut.svg "Shortcut"\n',
                svg_text=None,
            )
            a_c1b = init_assessment(td, p_c1b, verdict="PUBLISH")
            c1b_html = site_dir / "2026" / "12" / "30" / "c1-nested" / "index.html"
            c1b_html.parent.mkdir(parents=True, exist_ok=True)
            c1b_html.write_text(
                render_layout_html(
                    "Fixture c1-nested",
                    f'<p>See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/c1-nested.svg"><img src="/assets/charts/c1-nested.svg" alt="Chart" title="Chart"></a></p>'
                    '<p><a href="/assets/charts/c1-shortcut.svg"><img src="/assets/charts/c1-shortcut.svg" alt="Shortcut" title="Shortcut"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_c1b_ok, rep_c1b_ok = run_checker(
                str(p_c1b), "--repo-root", str(td), "--manifest", str(a_c1b),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            c1b_refs = {a["ref"] for a in rep_c1b_ok["current_manifest"]["assets"]}
            (td / "assets" / "charts" / "c1-nested.svg").write_text(linked_full_v2, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c1-nested.svg").write_text(linked_full_v2, encoding="utf-8")
            os.utime(c1b_html, None)
            rc_c1b_mut, rep_c1b_mut = run_checker(
                str(p_c1b), "--repo-root", str(td), "--manifest", str(a_c1b),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "V25_F1B_nested_reference_images_in_manifest_and_stale_on_mutation",
                rc_c1b_ok == 0
                and rep_c1b_ok.get("publication_authorized") is True
                and {"/assets/charts/c1-nested.svg", "/assets/charts/c1-shortcut.svg"}.issubset(c1b_refs)
                and rc_c1b_mut == 1
                and rep_c1b_mut.get("publication_authorized") is False
                and any("STALE_VERDICT (illustration modified" in e and "c1-nested.svg" in e for e in rep_c1b_mut["errors"]),
                f"rc_ok={rc_c1b_ok}, rc_mut={rc_c1b_mut}, refs={sorted(c1b_refs)}",
            )

            # 65. Finding 2 (Case A & B): --require-publish MUST fail closed when --check-layout OR --check-links
            # OR --manifest is omitted, and partial dev checks without --require-publish MUST NOT authorize publish.
            (td / "assets" / "charts" / "c2-unlinked.svg").write_text(demo_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "c2-unlinked.svg").write_text(demo_svg, encoding="utf-8")
            p_c2_lay, _ = make_post(
                td, "c2-unlinked", f"See [Doc](http://127.0.0.1:{port}/ok).\n\n![Chart](/assets/charts/c2-unlinked.svg)\n", svg_text=None
            )
            a_c2_lay = init_assessment(td, p_c2_lay, verdict="PUBLISH")
            c2_lay_html = site_dir / "2026" / "12" / "30" / "c2-unlinked" / "index.html"
            c2_lay_html.parent.mkdir(parents=True, exist_ok=True)
            c2_lay_html.write_text(
                render_layout_html(
                    "Fixture c2-unlinked",
                    f'<p>See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><img src="/assets/charts/c2-unlinked.svg" alt="Chart"></p>',
                ),
                encoding="utf-8",
            )
            p_c2_403, _ = make_post(
                td, "c2-403", f"See [Gated](http://127.0.0.1:{port}/forbidden).\n", svg_text=None
            )
            a_c2_403 = init_assessment(td, p_c2_403, verdict="PUBLISH")
            c2_403_html = site_dir / "2026" / "12" / "30" / "c2-403" / "index.html"
            c2_403_html.parent.mkdir(parents=True, exist_ok=True)
            c2_403_html.write_text(
                render_layout_html("Fixture c2-403", f'<p>See <a href="http://127.0.0.1:{port}/forbidden">Gated</a>.</p>'),
                encoding="utf-8",
            )
            # Omit --check-layout on unlinked chart
            rc_omit_lay, rep_omit_lay = run_checker(
                str(p_c2_lay), "--repo-root", str(td), "--manifest", str(a_c2_lay), "--check-links", "--require-publish"
            )
            # Omit --check-links on 403 link
            rc_omit_lnk, rep_omit_lnk = run_checker(
                str(p_c2_403), "--repo-root", str(td), "--manifest", str(a_c2_403),
                "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            # Omit --manifest with --require-publish
            rc_omit_mf, rep_omit_mf = run_checker(
                str(p_c2_lay), "--repo-root", str(td), "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            # Partial run without --require-publish -> rc=0 PARTIAL_PASSED, NEVER publication_authorized=True
            rc_partial_dev, rep_partial_dev = run_checker(
                str(p_c2_lay), "--repo-root", str(td), "--manifest", str(a_c2_lay), "--check-links"
            )
            check(
                "V25_F2_incomplete_verification_never_authorizes_publish",
                rc_omit_lay == 1
                and rep_omit_lay.get("publication_authorized") is False
                and rep_omit_lay.get("publication_status") == "BLOCKED_INCOMPLETE"
                and any("INCOMPLETE_VERIFICATION" in e for e in rep_omit_lay["errors"])
                and rc_omit_lnk == 1
                and rep_omit_lnk.get("publication_authorized") is False
                and rep_omit_lnk.get("publication_status") == "BLOCKED_INCOMPLETE"
                and any("INCOMPLETE_VERIFICATION" in e for e in rep_omit_lnk["errors"])
                and rc_omit_mf == 1
                and rep_omit_mf.get("publication_authorized") is False
                and any("INCOMPLETE_VERIFICATION" in e for e in rep_omit_mf["errors"])
                and rc_partial_dev == 0
                and rep_partial_dev.get("status") == "PARTIAL_PASSED"
                and rep_partial_dev.get("publication_authorized") is False
                and rep_partial_dev.get("publication_status") == "NOT_AUTHORIZED_INCOMPLETE",
                f"rc_omit_lay={rc_omit_lay}, rc_omit_lnk={rc_omit_lnk}, rc_omit_mf={rc_omit_mf}, partial={rep_partial_dev.get('publication_status')}",
            )

            # 66. Finding 3 (Negative A): Substituting another article's HTML at the expected URL with fresh timestamp -> STALE_BUILD
            p_c3_plain, _ = make_post(
                td, "c3-plain", f"Plain article without diagrams. See [Doc](http://127.0.0.1:{port}/ok).\n", svg_text=None
            )
            a_c3_plain = init_assessment(td, p_c3_plain, verdict="PUBLISH")
            c3_plain_html = site_dir / "2026" / "12" / "30" / "c3-plain" / "index.html"
            c3_plain_html.parent.mkdir(parents=True, exist_ok=True)
            plain_rendered = render_layout_html(
                "Fixture c3-plain",
                f'<p>Plain article without diagrams. See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>',
            )
            c3_plain_html.write_text(plain_rendered, encoding="utf-8")
            # Positive control first: genuinely diagram-free article passes with AUTHORIZED_FOR_PUBLISH
            rc_c3_plain, rep_c3_plain = run_checker(
                str(p_c3_plain), "--repo-root", str(td), "--manifest", str(a_c3_plain),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            # Substitute plain article HTML into c2-unlinked (which has an unlinked chart) with fresh timestamp
            c2_lay_html.write_text(plain_rendered, encoding="utf-8")
            os.utime(c2_lay_html, None)
            rc_c3_swap, rep_c3_swap = run_checker(
                str(p_c2_lay), "--repo-root", str(td), "--manifest", str(a_c2_lay),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "V25_F3A_cross_article_html_substitution_blocked_and_plain_passes",
                rc_c3_plain == 0
                and rep_c3_plain.get("publication_authorized") is True
                and rc_c3_swap == 1
                and rep_c3_swap.get("publication_authorized") is False
                and any("HTML_SOURCE_MISMATCH" in e for e in rep_c3_swap["errors"]),
                f"rc_plain={rc_c3_plain}, rc_swap={rc_c3_swap}, err={rep_c3_swap['errors'][:1]}",
            )

            # 67. Finding 3 (Negative B & C): Stale earlier revision of SAME article (same title, fresh timestamp,
            # changed prose/heading) AND swapped diagram in built HTML -> BOTH rejected with STALE_BUILD (HTML_SOURCE_MISMATCH).
            (td / "assets" / "charts" / "c3-same-rev.svg").write_text(demo_svg, encoding="utf-8")
            p_c3_same, _ = make_post(
                td,
                "c3-same-rev",
                f"## Revised Findings\n\nObserved latency fell after disabling cache warmups. See [Doc](http://127.0.0.1:{port}/ok).\n\n"
                "[![Chart](/assets/charts/c3-same-rev.svg)](/assets/charts/c3-same-rev.svg)\n",
                svg_text=None,
            )
            (site_dir / "assets" / "charts" / "c3-same-rev.svg").write_text(demo_svg, encoding="utf-8")
            a_c3_same = init_assessment(td, p_c3_same, verdict="PUBLISH")
            c3_same_html = site_dir / "2026" / "12" / "30" / "c3-same-rev" / "index.html"
            c3_same_html.parent.mkdir(parents=True, exist_ok=True)
            # Same title & matching diagram, but stale earlier heading + prose + fresh timestamp
            c3_same_html.write_text(
                render_layout_html(
                    "Fixture c3-same-rev",
                    f'<h2>Initial Draft</h2><p>Original benchmark numbers looked totally different before corrections. '
                    f'See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/c3-same-rev.svg"><img src="/assets/charts/c3-same-rev.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_c3_stale_prose, rep_c3_stale_prose = run_checker(
                str(p_c3_same), "--repo-root", str(td), "--manifest", str(a_c3_same),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            # Now match heading & prose, but swap diagram to wrong-other.svg (still linked to itself!)
            c3_same_html.write_text(
                render_layout_html(
                    "Fixture c3-same-rev",
                    f'<h2>Revised Findings</h2><p>Observed latency fell after disabling cache warmups. '
                    f'See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/wrong-other.svg"><img src="/assets/charts/wrong-other.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_c3_swap_img, rep_c3_swap_img = run_checker(
                str(p_c3_same), "--repo-root", str(td), "--manifest", str(a_c3_same),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            # Positive control: matching heading, typography (smart quotes / em-dash), and matching diagram -> PASS
            c3_same_html.write_text(
                render_layout_html(
                    "Fixture c3-same-rev",
                    f'<h2>Revised Findings</h2><p>Observed latency fell after disabling cache warmups. '
                    f'See <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    '<p><a href="/assets/charts/c3-same-rev.svg"><img src="/assets/charts/c3-same-rev.svg" alt="Chart"></a></p>',
                ),
                encoding="utf-8",
            )
            rc_c3_same_ok, rep_c3_same_ok = run_checker(
                str(p_c3_same), "--repo-root", str(td), "--manifest", str(a_c3_same),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "V25_F3B_same_article_stale_prose_and_swapped_diagram_blocked",
                rc_c3_stale_prose == 1
                and any("HTML_SOURCE_MISMATCH" in e for e in rep_c3_stale_prose["errors"])
                and rc_c3_swap_img == 1
                and any("HTML_SOURCE_MISMATCH" in e for e in rep_c3_swap_img["errors"])
                and rc_c3_same_ok == 0
                and rep_c3_same_ok.get("publication_authorized") is True,
                f"rc_stale_prose={rc_c3_stale_prose}, rc_swap_img={rc_c3_swap_img}, rc_ok={rc_c3_same_ok}",
            )

            # 68. Finding 4 (Positive & Negative): Indented 4-space code blocks & single/multiline HTML comments
            # produce ZERO false BROKEN_LINK errors, while genuine navigable links (including nested list links
            # and links immediately following a closed HTML comment) to the exact same 404 endpoint still FAIL.
            p_c4_ok, _ = make_post(
                td,
                "c4-nonlinks",
                (
                    f"Valid reference [Doc](http://127.0.0.1:{port}/ok).\n\n"
                    f"Example:\n\n"
                    f"    [indented-example](http://127.0.0.1:{port}/missing-f4)\n"
                    f"    <http://127.0.0.1:{port}/missing-f4-auto>\n\n"
                    f"<!-- [single-comment](http://127.0.0.1:{port}/missing-f4) -->\n\n"
                    f"<!--\n<a href=\"http://127.0.0.1:{port}/missing-f4\">multiline-comment</a>\n-->\n"
                ),
                svg_text=None,
            )
            a_c4_ok = init_assessment(td, p_c4_ok, verdict="PUBLISH")
            c4_ok_html = site_dir / "2026" / "12" / "30" / "c4-nonlinks" / "index.html"
            c4_ok_html.parent.mkdir(parents=True, exist_ok=True)
            c4_ok_html.write_text(
                render_layout_html(
                    "Fixture c4-nonlinks",
                    f'<p>Valid reference <a href="http://127.0.0.1:{port}/ok">Doc</a>.</p>'
                    f'<p>Example:</p>'
                    f'<pre><code>[indented-example](http://127.0.0.1:{port}/missing-f4)\n'
                    f'&lt;http://127.0.0.1:{port}/missing-f4-auto&gt;</code></pre>'
                    f'<!-- [single-comment](http://127.0.0.1:{port}/missing-f4) -->',
                ),
                encoding="utf-8",
            )
            rc_c4_ok, rep_c4_ok = run_checker(
                str(p_c4_ok), "--repo-root", str(td), "--manifest", str(a_c4_ok),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            c4_ok_urls = {o["url"] for o in rep_c4_ok["url_occurrences"]}
            # Paired negative control: nested list link (4-space indent inside list!) + link after closed comment
            p_c4_neg, _ = make_post(
                td,
                "c4-real-links",
                (
                    f"- Parent item\n"
                    f"    - [nested-list-broken](http://127.0.0.1:{port}/missing-f4-list)\n\n"
                    f"<!-- ok comment --> [after-comment-broken](http://127.0.0.1:{port}/missing-f4-after)\n"
                ),
                svg_text=None,
            )
            rc_c4_neg, rep_c4_neg = run_checker(str(p_c4_neg), "--repo-root", str(td), "--check-links")
            c4_neg_urls = {o["url"] for o in rep_c4_neg["url_occurrences"]}
            check(
                "V25_F4_indented_code_and_html_comments_ignored_while_real_links_fail",
                rc_c4_ok == 0
                and rep_c4_ok.get("publication_authorized") is True
                and c4_ok_urls == {f"http://127.0.0.1:{port}/ok"}
                and rc_c4_neg == 1
                and c4_neg_urls
                == {
                    f"http://127.0.0.1:{port}/missing-f4-list",
                    f"http://127.0.0.1:{port}/missing-f4-after",
                }
                and len([e for e in rep_c4_neg["errors"] if "BROKEN_LINK (404)" in e]) == 2,
                f"rc_ok={rc_c4_ok}, ok_urls={len(c4_ok_urls)}, rc_neg={rc_c4_neg}, neg_urls={len(c4_neg_urls)}",
            )

            # ── Round 4 independent adversarial review regression tests (69–73) ──

            # 69. R4 HIGH #1 & #2 & LOW #13: Nested full-size reference links, shortcut links, <img srcset>,
            # escaped backslash before image, wrapped ref labels, PNG .webp hero sibling, and non-image .csv exclusion.
            for nm in ("r4-thumb.svg", "r4-full.svg", "r4-s1.svg", "r4-s2.svg", "r4-wrapped.svg"):
                (td / "assets" / "charts" / nm).write_text(linked_svg, encoding="utf-8")
            (td / "assets" / "charts" / "r4-data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            (td / "assets" / "images" / "r4-hero.png").write_bytes(b"\x89PNG\r\n\x1a\nfake-png")
            (td / "assets" / "images" / "r4-hero.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
            p_r4_assets = td / "_posts" / "2026-12-30-r4-assets.md"
            p_r4_assets.write_text(
                '---\nlayout: post\ntitle: "R4 Assets"\ndate: 2026-12-30\nslug: "r4-assets"\n'
                'image: /assets/images/r4-hero.png\n---\n\n'
                '[![Chart](/assets/charts/r4-thumb.svg)][full]\n\n'
                '[![Chart][t]][full]\n\n'
                '[full]\n\n'
                '<img srcset="/assets/charts/r4-s1.svg 1x, /assets/charts/r4-s2.svg 2x" alt="srcset">\n\n'
                '\\\\![Chart][t]\n\n'
                '[![Wrap][my\n  fig]](/assets/charts/r4-full.svg)\n\n'
                '[Download CSV](/assets/charts/r4-data.csv)\n\n'
                '[t]: /assets/charts/r4-thumb.svg "Thumb"\n'
                '[full]: /assets/charts/r4-full.svg "Full"\n'
                '[my fig]: /assets/charts/r4-wrapped.svg "Wrap"\n',
                encoding="utf-8",
            )
            a_r4_assets = init_assessment(td, p_r4_assets, verdict="PUBLISH")
            rc_r4a_ok, rep_r4a_ok = run_checker(str(p_r4_assets), "--repo-root", str(td), "--manifest", str(a_r4_assets))
            r4a_refs = {a["ref"] for a in rep_r4a_ok["current_manifest"]["assets"]}
            # Mutate ONLY the .webp hero sibling -> STALE_VERDICT
            (td / "assets" / "images" / "r4-hero.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 MUTATED")
            rc_r4a_webp, rep_r4a_webp = run_checker(str(p_r4_assets), "--repo-root", str(td), "--manifest", str(a_r4_assets))
            expected_r4_refs = {
                "/assets/images/r4-hero.png",
                "/assets/images/r4-hero.webp",
                "/assets/charts/r4-thumb.svg",
                "/assets/charts/r4-full.svg",
                "/assets/charts/r4-s1.svg",
                "/assets/charts/r4-s2.svg",
                "/assets/charts/r4-wrapped.svg",
            }
            check(
                "R4_01_nested_ref_links_srcset_webp_hero_and_csv_exclusion",
                rc_r4a_ok == 0
                and expected_r4_refs.issubset(r4a_refs)
                and "/assets/charts/r4-data.csv" not in r4a_refs
                and rc_r4a_webp == 1
                and any("STALE_VERDICT" in e and "r4-hero.webp" in e for e in rep_r4a_webp["errors"]),
                f"rc_ok={rc_r4a_ok}, rc_webp_mut={rc_r4a_webp}, refs={sorted(r4a_refs)}",
            )

            # 70. R4 HIGH #3 & #4 & MEDIUM #9: Kramdown-exact HTML comments, list continuations, footnotes,
            # raw HTML blocks, blockquote indented code, stray backticks across paragraphs, and unused ref defs.
            p_r4_links_neg, _ = make_post(
                td,
                "r4-kramdown-neg",
                (
                    f'<a title="<!--" href="http://127.0.0.1:{port}/m-attr">attr</a>\n\n'
                    f'<!-- c\n\n    x\n    -->\n\n'
                    f'[after-indented-close](http://127.0.0.1:{port}/m-indclose)\n\n'
                    f'- item\n\n      code()\n\n    [list-cont](http://127.0.0.1:{port}/m-listcont)\n\n'
                    f'Claim.[^1]\n\n[^1]: [footnote](http://127.0.0.1:{port}/m-fn)\n\n'
                    f'<div>\n\n    <a href="http://127.0.0.1:{port}/m-rawhtml">html</a>\n\n</div>\n'
                ),
                svg_text=None,
            )
            rc_r4ln, rep_r4ln = run_checker(str(p_r4_links_neg), "--repo-root", str(td), "--check-links")
            r4ln_urls = {o["url"] for o in rep_r4ln["url_occurrences"]}
            # Separate posts for unclosed `<!--` and short `<!-->` so a later `-->` does not close them in Kramdown
            p_r4_unclosed, _ = make_post(
                td,
                "r4-kramdown-unclosed",
                f'Hello <!-- oops\n\n[after-unclosed](http://127.0.0.1:{port}/m-unclosed)\n',
                svg_text=None,
            )
            rc_r4uc, rep_r4uc = run_checker(str(p_r4_unclosed), "--repo-root", str(td), "--check-links")
            r4uc_urls = {o["url"] for o in rep_r4uc["url_occurrences"]}
            p_r4_short, _ = make_post(
                td,
                "r4-kramdown-short",
                f'<!--> [short](http://127.0.0.1:{port}/m-short)\n',
                svg_text=None,
            )
            rc_r4sh, rep_r4sh = run_checker(str(p_r4_short), "--repo-root", str(td), "--check-links")
            r4sh_urls = {o["url"] for o in rep_r4sh["url_occurrences"]}
            expected_r4_neg = {
                f"http://127.0.0.1:{port}/{s}"
                for s in ("m-attr", "m-indclose", "m-listcont", "m-fn", "m-rawhtml")
            }
            p_r4_links_pos, _ = make_post(
                td,
                "r4-kramdown-pos",
                (
                    f'Valid [Doc](http://127.0.0.1:{port}/ok).\n\n'
                    f'>     [bq-code](http://127.0.0.1:{port}/fp-bq)\n\n'
                    f'Stray ` tick in para 1.\n\n'
                    f'<!-- [commented](http://127.0.0.1:{port}/fp-comment) -->\n\n'
                    f'Another ` tick in para 3.\n\n'
                    f'[unused]: http://127.0.0.1:{port}/fp-unused\n'
                ),
                svg_text=None,
            )
            rc_r4lp, rep_r4lp = run_checker(str(p_r4_links_pos), "--repo-root", str(td), "--check-links")
            r4lp_urls = {o["url"] for o in rep_r4lp["url_occurrences"]}
            check(
                "R4_02_kramdown_exact_links_comments_list_cont_footnotes_and_no_fp",
                rc_r4ln == 1
                and expected_r4_neg.issubset(r4ln_urls)
                and rc_r4uc == 1
                and f"http://127.0.0.1:{port}/m-unclosed" in r4uc_urls
                and rc_r4sh == 1
                and f"http://127.0.0.1:{port}/m-short" in r4sh_urls
                and rc_r4lp == 0
                and r4lp_urls == {f"http://127.0.0.1:{port}/ok"},
                f"neg_found={len(r4ln_urls)}/5, unclosed={len(r4uc_urls)}/1, short={len(r4sh_urls)}/1, pos_rc={rc_r4lp}, pos_urls={len(r4lp_urls)}",
            )

            # 71. R4 HIGH #5 & MEDIUM #8: Strict ordered source-to-HTML identity catches factual token flip,
            # word-order swap, mutated <pre><code>, deleted/rogue hero, phish link, downgraded diagram link,
            # and injected sibling outside .article-content — while passing autolinks, `<` / `>`, footnotes, Liquid comments.
            filler = " ".join(f"word{i}" for i in range(180))
            (td / "assets" / "charts" / "r4-id.svg").write_text(demo_svg, encoding="utf-8")
            (td / "assets" / "charts" / "r4-id-full.svg").write_text(demo_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "r4-id.svg").write_text(demo_svg, encoding="utf-8")
            (site_dir / "assets" / "charts" / "r4-id-full.svg").write_text(demo_svg, encoding="utf-8")
            p_r4_id, _ = make_post(
                td,
                "r4-identity",
                (
                    f"System never failed under 500 ms load and always passed under 50 ms load. "
                    f"Latency < 50 ms and errors > 0 with <http://127.0.0.1:{port}/ok> and [Docs](http://127.0.0.1:{port}/ok).[^1]\n\n"
                    f"{{% comment %}}internal draft note{{% endcomment %}}\n\n"
                    f"```bash\necho dry-run\n```\n\n"
                    f"{filler}\n\n"
                    f"[![Chart](/assets/charts/r4-id.svg)](/assets/charts/r4-id-full.svg)\n\n"
                    f"[^1]: Footnote note.\n"
                ),
                svg_text=None,
            )
            a_r4_id = init_assessment(td, p_r4_id, verdict="PUBLISH")
            r4_id_html = site_dir / "2026" / "12" / "30" / "r4-identity" / "index.html"
            r4_id_html.parent.mkdir(parents=True, exist_ok=True)
            base_body_html = (
                f'<p>System never failed under 500 ms load and always passed under 50 ms load. '
                f'Latency &lt; 50 ms and errors &gt; 0 with <a href="http://127.0.0.1:{port}/ok">http://127.0.0.1:{port}/ok</a> '
                f'and <a href="http://127.0.0.1:{port}/ok">Docs</a>.<sup id="fnref:1"><a href="#fn:1" class="footnote">1</a></sup></p>'
                f'<pre><code>echo dry-run\n</code></pre>'
                f'<p>{filler}</p>'
                f'<p><a href="/assets/charts/r4-id-full.svg"><img src="/assets/charts/r4-id.svg" alt="Chart"></a></p>'
                f'<div class="footnotes"><ol><li id="fn:1"><p>Footnote note.<a href="#fnref:1" class="reversefootnote">&#8617;</a></p></li></ol></div>'
            )
            # Positive control (exact match including autolink, `<`/`>`, footnote, Liquid comment stripped)
            r4_id_html.write_text(render_layout_html("Fixture r4-identity", base_body_html), encoding="utf-8")
            rc_id_ok, rep_id_ok = run_checker(
                str(p_r4_id), "--repo-root", str(td), "--manifest", str(a_r4_id),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            tamper_cases = [
                ("factual_flip", render_layout_html("Fixture r4-identity", base_body_html.replace("never failed under 500", "always passed under 900"))),
                ("order_swap", render_layout_html("Fixture r4-identity", base_body_html.replace("never failed under 500 ms load and always passed under 50 ms load", "always failed under 50 ms load and never passed under 500 ms load"))),
                ("code_swap", render_layout_html("Fixture r4-identity", base_body_html.replace("echo dry-run", "rm -rf /"))),
                ("phish_link", render_layout_html("Fixture r4-identity", base_body_html.replace(f'href="http://127.0.0.1:{port}/ok">Docs', 'href="https://evil.example/phish">Docs'))),
                ("downgraded_diagram", render_layout_html("Fixture r4-identity", base_body_html.replace('href="/assets/charts/r4-id-full.svg"', 'href="/assets/charts/r4-id.svg"'))),
                ("missing_hero", render_layout_html("Fixture r4-identity", base_body_html).replace('<figure class="article-hero-image"><img src="/assets/images/hero.svg" alt="Simple test graphic."></figure>', "")),
                ("injected_sibling", render_layout_html("Fixture r4-identity", base_body_html).replace("</article>", '<div class="injected"><p>Stale unreviewed garbage</p></div></article>')),
            ]
            tamper_results = []
            for tname, thtml in tamper_cases:
                r4_id_html.write_text(thtml, encoding="utf-8")
                rc_t, rep_t = run_checker(
                    str(p_r4_id), "--repo-root", str(td), "--manifest", str(a_r4_id),
                    "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
                )
                tamper_results.append((tname, rc_t, any("HTML_SOURCE_MISMATCH" in e for e in rep_t["errors"])))
            check(
                "R4_03_strict_ordered_html_identity_blocks_all_7_tamper_modes",
                rc_id_ok == 0
                and rep_id_ok.get("publication_authorized") is True
                and all(rc_t == 1 and has_mm for _, rc_t, has_mm in tamper_results),
                f"rc_ok={rc_id_ok}, tampers={[(n, r, m) for n, r, m in tamper_results]}",
            )

            # 72. R4 MEDIUM #7: Relative asset path (../assets/charts/r4-rel.svg) missing in _site triggers STALE_BUILD
            (td / "assets" / "charts" / "r4-rel.svg").write_text(demo_svg, encoding="utf-8")
            p_r4_rel, _ = make_post(
                td, "r4-rel", "[![Rel](../assets/charts/r4-rel.svg)](../assets/charts/r4-rel.svg)\n", svg_text=None
            )
            r4_rel_html = site_dir / "2026" / "12" / "30" / "r4-rel" / "index.html"
            r4_rel_html.parent.mkdir(parents=True, exist_ok=True)
            r4_rel_html.write_text(
                render_layout_html("Fixture r4-rel", '<p><a href="../assets/charts/r4-rel.svg"><img src="../assets/charts/r4-rel.svg" alt="Rel"></a></p>'),
                encoding="utf-8",
            )
            rc_rel, rep_rel = run_checker(str(p_r4_rel), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "R4_04_relative_asset_missing_in_site_triggers_stale_build",
                rc_rel == 1 and any("STALE_BUILD" in e and "r4-rel.svg" in e for e in rep_rel["errors"]),
                f"rc={rc_rel}, errs={rep_rel['errors'][:1]}",
            )

            # 73. R4 MEDIUM #10 & LOW #11/#12: Second auxiliary non-Status table in Section B allowed,
            # Windows C:\Users\ path caught, undocumented APPROVE rejected, and BLOCKED_INVALID takes precedence over BLOCKED_INCOMPLETE.
            p_win, _ = make_post(td, "win-leak", "See C:\\Users\\alice\\secrets.txt.\n", svg_text=None)
            rc_win, rep_win = run_checker(str(p_win), "--repo-root", str(td))
            a_aux_b = td / "r4-aux-b.md"
            a_aux_b.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Verified | ✅ VERIFIED-PUBLIC |\n\n"
                f"### Corrective Actions Summary\n| Item | Action |\n|---|---|\n| 1 | None required |\n\n"
                f"## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_aux, rep_aux = run_checker(
                str(p_ep), "--repo-root", str(td), "--manifest", str(a_aux_b),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            a_approve = init_assessment(td, p_ep, verdict="APPROVE")
            rc_app, rep_app = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_approve), "--check-links")
            # Omitting --check-layout alongside a REAL broken link -> BLOCKED_INVALID (not BLOCKED_INCOMPLETE)
            rc_inv_prec, rep_inv_prec = run_checker(
                str(p1), "--repo-root", str(td), "--manifest", str(a1), "--check-links", "--require-publish"
            )
            check(
                "R4_05_aux_sec_b_win_path_reject_approve_and_blocked_invalid_precedence",
                rc_win == 1
                and any("PRIVATE_PATH_LEAK" in e for e in rep_win["errors"])
                and rc_aux == 0
                and rep_aux.get("publication_authorized") is True
                and rc_app == 1
                and rep_app.get("assessment_verdict") == "UNKNOWN"
                and rc_inv_prec == 1
                and rep_inv_prec.get("publication_status") == "BLOCKED_INVALID",
                f"rc_win={rc_win}, rc_aux={rc_aux}, rc_approve={rc_app}, inv_status={rep_inv_prec.get('publication_status')}",
            )

            # ── Round 5 independent adversarial review regression tests (74–77) ──

            # 74. R5 H1: Blocking status hidden inside secondary non-Status Section B table MUST block PUBLISH
            a_aux_hide = td / "r5-aux-hide.md"
            a_aux_hide.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Verified | ✅ VERIFIED-PUBLIC |\n\n"
                f"| # | Claim | Verification Result |\n|---|---|---|\n| 2 | Unchecked claim | ❌ UNVERIFIED |\n\n"
                f"## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_ah, rep_ah = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_aux_hide), "--check-links")
            check(
                "R5_H1_blocking_status_in_secondary_sec_b_table_blocked",
                rc_ah == 1 and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_ah["errors"]),
                f"rc={rc_ah}, errs={rep_ah['errors'][:1]}",
            )

            # 75. R5 H2 & M5: Mixed-case HTTP/Https schemes & protocol-relative // URLs are extracted and checked;
            # <textarea> raw-text links are ignored while <area href> & <svg><a xlink:href> are extracted.
            p_r5_urls, _ = make_post(
                td,
                "r5-urls",
                (
                    f'[UP](HTTP://127.0.0.1:{port}/m-up)\n\n'
                    f'[MX](Https://127.0.0.1:{port}/m-mx)\n\n'
                    f'<area href="http://127.0.0.1:{port}/m-area" />\n\n'
                    f'<svg><a xlink:href="http://127.0.0.1:{port}/m-svg"><text>x</text></a></svg>\n\n'
                    f'<textarea><a href="http://127.0.0.1:{port}/fp-textarea">ignore</a></textarea>\n'
                ),
                svg_text=None,
            )
            rc_r5u, rep_r5u = run_checker(str(p_r5_urls), "--repo-root", str(td), "--check-links")
            r5u_set = {o["url"] for o in rep_r5u["url_occurrences"]}
            p_r5_pr, _ = make_post(td, "r5-pr", f'[PR](//127.0.0.1:{port}/m-pr)\n', svg_text=None)
            _, rep_r5pr = run_checker(str(p_r5_pr), "--repo-root", str(td))
            r5pr_set = {o["url"] for o in rep_r5pr["url_occurrences"]}
            check(
                "R5_H2_M5_case_insensitive_schemes_protocol_relative_and_textarea_skip",
                rc_r5u == 1
                and r5u_set
                == {
                    f"http://127.0.0.1:{port}/m-up",
                    f"https://127.0.0.1:{port}/m-mx",
                    f"http://127.0.0.1:{port}/m-area",
                    f"http://127.0.0.1:{port}/m-svg",
                }
                and f"https://127.0.0.1:{port}/m-pr" in r5pr_set,
                f"rc={rc_r5u}, urls={len(r5u_set)}, pr={sorted(r5pr_set)}",
            )

            # 76. R5 M1 & M2: Sign flip (-5.0% -> +5.0%), comparator flip (< -> >), CJK swap, inline <svg><text> flip,
            # and rogue anchor inside hero figure ALL fail closed with HTML_SOURCE_MISMATCH.
            p_r5_m1, _ = make_post(
                td,
                "r5-signs-svg",
                'Delta -5.0% with latency < 50 ms and Status: 成功.\n\n<svg><text>PASS 100%</text></svg>\n',
                svg_text=None,
            )
            r5_m1_html = site_dir / "2026" / "12" / "30" / "r5-signs-svg" / "index.html"
            r5_m1_html.parent.mkdir(parents=True, exist_ok=True)
            m1_base = '<p>Delta -5.0% with latency &lt; 50 ms and Status: 成功.</p><svg><text>PASS 100%</text></svg>'
            r5_m1_html.write_text(render_layout_html("Fixture r5-signs-svg", m1_base), encoding="utf-8")
            rc_m1_ok, _ = run_checker(str(p_r5_m1), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            m1_tampers = [
                ("sign", render_layout_html("Fixture r5-signs-svg", m1_base.replace("-5.0%", "+5.0%"))),
                ("cmp", render_layout_html("Fixture r5-signs-svg", m1_base.replace("&lt; 50", "&gt; 50"))),
                ("cjk", render_layout_html("Fixture r5-signs-svg", m1_base.replace("成功", "失敗"))),
                ("svg", render_layout_html("Fixture r5-signs-svg", m1_base.replace("PASS 100%", "FAIL 0%"))),
                ("hero_a", render_layout_html("Fixture r5-signs-svg", m1_base).replace('<img src="/assets/images/hero.svg"', '<a href="https://evil.example"><img src="/assets/images/hero.svg"') .replace('Simple test graphic.">', 'Simple test graphic."></a>')),
            ]
            m1_res = []
            for nm, th in m1_tampers:
                r5_m1_html.write_text(th, encoding="utf-8")
                rc_t, rep_t = run_checker(str(p_r5_m1), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
                m1_res.append((nm, rc_t, any("HTML_SOURCE_MISMATCH" in e for e in rep_t["errors"])))
            check(
                "R5_M1_M2_signs_comparators_cjk_svg_text_and_hero_anchor_checked",
                rc_m1_ok == 0 and all(r == 1 and m for _, r, m in m1_res),
                f"rc_ok={rc_m1_ok}, tampers={m1_res}",
            )

            # 77. R5 M3, L1, L2 & H3: Percent-encoded asset path + data: URI in srcset, lowercase c:\users\ leak,
            # stale REVISE reports BLOCKED_INVALID (not BLOCKED_REVISE), and Kramdown runner active (no silent fallback).
            (td / "assets" / "charts" / "pct chart.svg").write_text(linked_svg, encoding="utf-8")
            (td / "assets" / "charts" / "r5-obj.svg").write_text(linked_svg, encoding="utf-8")
            p_r5_m3, _ = make_post(
                td,
                "r5-m3-assets",
                (
                    '![Pct](/assets/charts/pct%20chart.svg)\n\n'
                    '<img srcset="data:image/svg+xml;utf8,<svg/> 1x, /assets/charts/r4-s1.svg 2x" alt="x">\n\n'
                    '<object data="/assets/charts/r5-obj.svg" type="image/svg+xml"></object>\n'
                ),
                svg_text=None,
            )
            rc_m3, rep_m3 = run_checker(str(p_r5_m3), "--repo-root", str(td))
            m3_assets = {a["ref"]: a["exists"] for a in rep_m3["current_manifest"]["assets"]}
            p_win_lc, _ = make_post(td, "win-lc", "See c:\\users\\eve\\doc.txt.\n", svg_text=None)
            rc_wlc, rep_wlc = run_checker(str(p_win_lc), "--repo-root", str(td))
            # Mutate p_rev post after REVISE assessment -> BLOCKED_INVALID (not BLOCKED_REVISE)
            p_rev_mut, _ = make_post(td, "rev-mut", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
            a_rev_mut = init_assessment(
                td, p_rev_mut, verdict="REVISE", evidence_verdict="PASS", editorial_verdict="FAIL", editorial_section=failed_table
            )
            p_rev_mut.write_text(p_rev_mut.read_text(encoding="utf-8") + "\nMutated after REVISE.\n", encoding="utf-8")
            rc_rm, rep_rm = run_checker(str(p_rev_mut), "--repo-root", str(td), "--manifest", str(a_rev_mut), "--check-links")
            check(
                "R5_M3_L1_L2_pct_asset_data_srcset_object_lc_win_and_stale_revise",
                rc_m3 == 0
                and m3_assets.get("/assets/charts/pct%20chart.svg") is True
                and m3_assets.get("/assets/charts/r4-s1.svg") is True
                and m3_assets.get("/assets/charts/r5-obj.svg") is True
                and "<svg/>" not in m3_assets
                and rc_wlc == 1
                and any("PRIVATE_PATH_LEAK" in e for e in rep_wlc["errors"])
                and rc_rm == 1
                and rep_rm.get("publication_status") == "BLOCKED_INVALID",
                f"m3_ok={rc_m3}, wlc={rc_wlc}, stale_revise_status={rep_rm.get('publication_status')}",
            )

            # ── Round 6 independent verification regression tests (78–80) ──

            # 78. R6 HIGH #1: Qualified/delimited/negated blocking cells in secondary Section B tables &
            # `Verification Status` headers MUST block PUBLISH, while resolved-history prose stays allowed.
            aux_bypass_cases = [
                ("| # | Claim | Verification Status |\n|---|---|---|\n| 2 | Claim | UNVERIFIED (pending logs) |"),
                ("| # | Claim | Result |\n|---|---|---|\n| 2 | Claim | VERIFIED-PUBLIC / UNVERIFIED |"),
                ("| # | Claim | Result |\n|---|---|---|\n| 2 | Claim | NOT VERIFIED-PUBLIC |"),
                ("| # | Claim | Result |\n|---|---|---|\n| 2 | Claim | ❌ FAIL |"),
            ]
            r6_h1_rcs = []
            for bi, btbl in enumerate(aux_bypass_cases):
                a_b = td / f"r6-aux-bypass-{bi}.md"
                a_b.write_text(
                    f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                    f"## Section A\n{FULL_EDITORIAL_TABLE}\n"
                    f"## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                    f"{btbl}\n\n## Section C\n{mf_ep}\n",
                    encoding="utf-8",
                )
                rc_b, _ = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_b), "--check-links")
                r6_h1_rcs.append(rc_b)
            # Positive control: auxiliary note mentioning resolved history still passes
            a_hist = td / "r6-aux-hist.md"
            a_hist.write_text(
                f"# Assessment\n- **Evidence verdict:** `PASS`\n- **Editorial verdict:** `PASS`\n- **Final recommendation:** `PUBLISH`\n\n"
                f"## Section A\n{FULL_EDITORIAL_TABLE}\n"
                f"## Section B\n| # | Claim | Status |\n|---|---|---|\n| 1 | Ok | ✅ VERIFIED-PUBLIC |\n\n"
                f"| Item | Note |\n|---|---|\n| 1 | All prior UNVERIFIED items resolved |\n\n## Section C\n{mf_ep}\n",
                encoding="utf-8",
            )
            rc_hist, rep_hist = run_checker(
                str(p_ep), "--repo-root", str(td), "--manifest", str(a_hist),
                "--check-links", "--check-layout", "--site-dir", str(site_dir), "--require-publish"
            )
            check(
                "R6_H1_secondary_sec_b_non_exact_blocking_and_verification_status_blocked",
                all(r == 1 for r in r6_h1_rcs) and rc_hist == 0 and rep_hist.get("publication_authorized") is True,
                f"bypass_rcs={r6_h1_rcs}, hist_rc={rc_hist}",
            )

            # 79. R6 HIGH #2 & MED #2/#3: HTML5 comma-no-space srcset + data: URI with comma/spaces,
            # hero <a xlink:href> & <img srcset>, spaced signs (- 5.0% vs + 5.0%), and Unicode −/≤/≥.
            (td / "assets" / "charts" / "r6-a.svg").write_text(linked_svg, encoding="utf-8")
            (td / "assets" / "charts" / "r6-b.svg").write_text(linked_svg, encoding="utf-8")
            p_r6_ss, _ = make_post(
                td,
                "r6-srcset",
                (
                    '<img srcset="/assets/charts/r6-a.svg 1x,/assets/charts/r6-b.svg 2x" alt="ns">\n\n'
                    '<img srcset="data:image/svg+xml,<svg>a 1x, b</svg> 1x, /assets/charts/r4-s1.svg 2x" alt="data">\n\n'
                    '<img srcset="data:image/png;base64,iVBORw0KGgo=, /assets/charts/r4-s2.svg 2x" alt="b64-nodesc">\n'
                ),
                svg_text=None,
            )
            _, rep_ss = run_checker(str(p_r6_ss), "--repo-root", str(td))
            ss_refs = {a["ref"] for a in rep_ss["current_manifest"]["assets"]}
            # Spaced sign & Unicode comparator parity + hero xlink:href / srcset tamper checks
            p_r6_uni, _ = make_post(td, "r6-uni", "Change (- 5.0%) and value \u2264 50 with \u22123.\n", svg_text=None)
            r6_uni_html = site_dir / "2026" / "12" / "30" / "r6-uni" / "index.html"
            r6_uni_html.parent.mkdir(parents=True, exist_ok=True)
            uni_base = "<p>Change (- 5.0%) and value \u2264 50 with \u22123.</p>"
            r6_uni_html.write_text(render_layout_html("Fixture r6-uni", uni_base), encoding="utf-8")
            rc_u_ok, _ = run_checker(str(p_r6_uni), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            r6_tampers = [
                ("spaced_sign", render_layout_html("Fixture r6-uni", uni_base.replace("- 5.0%", "+ 5.0%"))),
                ("unicode_cmp", render_layout_html("Fixture r6-uni", uni_base.replace("\u2264", "\u2265"))),
                ("unicode_minus", render_layout_html("Fixture r6-uni", uni_base.replace("\u22123", "3"))),
                ("hero_xlink", render_layout_html("Fixture r6-uni", uni_base).replace('<img src="/assets/images/hero.svg"', '<svg><a xlink:href="https://evil.example"><text>x</text></a></svg><img src="/assets/images/hero.svg"')),
                ("hero_srcset", render_layout_html("Fixture r6-uni", uni_base).replace('<img src="/assets/images/hero.svg"', '<img src="/assets/images/hero.svg" srcset="data:image/png;base64,iVBORw0KGgo=, /evil.png 2x"')),
            ]
            r6_t_res = []
            for nm, th in r6_tampers:
                r6_uni_html.write_text(th, encoding="utf-8")
                rc_t, rep_t = run_checker(str(p_r6_uni), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
                r6_t_res.append((nm, rc_t, any("HTML_SOURCE_MISMATCH" in e for e in rep_t["errors"])))
            check(
                "R6_H2_M2_M3_srcset_comma_no_space_data_uri_unicode_signs_and_hero_xlink",
                {"/assets/charts/r6-a.svg", "/assets/charts/r6-b.svg", "/assets/charts/r4-s1.svg", "/assets/charts/r4-s2.svg"}.issubset(ss_refs)
                and not any("<svg>" in r or "iVBOR" in r for r in ss_refs)
                and rc_u_ok == 0
                and all(r == 1 and m for _, r, m in r6_t_res),
                f"ss_ok={len(ss_refs)}, uni_ok={rc_u_ok}, tampers={r6_t_res}",
            )

            # 80. R6 MED #1 (H3): Missing Ruby/Kramdown fails closed on BOTH --init-manifest and verification runs
            no_ruby_env = {"PATH": ""}
            proc_im = subprocess.run(
                [sys.executable, str(CHECKER), str(p_ep), "--repo-root", str(td), "--init-manifest"],
                capture_output=True, text=True, env=no_ruby_env,
            )
            proc_chk = subprocess.run(
                [sys.executable, str(CHECKER), str(p_ep), "--repo-root", str(td), "--manifest", str(a_ep_ok), "--check-links", "--json"],
                capture_output=True, text=True, env=no_ruby_env,
            )
            rep_no_kr = json.loads(proc_chk.stdout) if proc_chk.stdout.strip().startswith("{") else {}
            check(
                "R6_M1_kramdown_unavailable_fails_closed_init_and_verify",
                proc_im.returncode == 1
                and "KRAMDOWN_UNAVAILABLE" in proc_im.stderr
                and proc_chk.returncode == 1
                and any("KRAMDOWN_UNAVAILABLE" in e for e in rep_no_kr.get("errors", [])),
                f"rc_init={proc_im.returncode}, rc_chk={proc_chk.returncode}",
            )
    finally:
        httpd.shutdown()
        httpd.server_close()

    print(f"\nSummary: {len(passed)} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
