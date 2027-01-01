#!/usr/bin/env python3
"""Automated regression test suite for `scripts/check-editorial-verification.py` (v2.4.0).

Uses disposable temporary directories and a controlled local threaded HTTP server on 127.0.0.1
so tests never depend on external websites remaining broken or online and never require
private assessments or personal evidence records.

Preserves all 8 original v2.0.0 regression tests and covers v2.1.0–v2.4.0 controls:
- Strict unambiguous verdict parsing across all sections (including contradictory commentary & mixed valid+TBD)
- Complete Section B Status-cell matching restricted to the designated Status column (supporting `\\|` and bare pipe rows)
- Separate 6-dimension Editorial Judgements gate (including malformed/duplicate/non-canonical FAIL rejection)
- Blocking LINK_UNCHECKED for restricted HTTP 401/403/429 (distinct from BROKEN_LINK 404)
- Complete Kramdown/HTML external link & illustration manifest extraction (single/multiline, excluding code blocks/spans)
- Real built-page 320/390/1280px layout checks (ancestor opacity/overflow visibility, Markdown inline charts,
  query/fragment links, STALE_BUILD mtime & asset SHA-256 guards, fail-closed missing Chrome)
- Unambiguous VALID_REVISE vs. AUTHORIZED_FOR_PUBLISH (`--require-publish`) and copy-paste-safe commands.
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
            p_lay, _ = make_post(td, "layout-demo", "Layout test post.\n", demo_svg)
            lay_html = site_dir / "2026" / "12" / "30" / "layout-demo" / "index.html"
            lay_html.parent.mkdir(parents=True, exist_ok=True)

            # 23. Missing Chrome when --check-layout explicitly requested -> MUST FAIL closed (rc=1); normal run without --check-layout stays rc=0
            lay_html.write_text("<!doctype html><html><body>OK</body></html>", encoding="utf-8")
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
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px;font-family:sans-serif}
img{max-width:100%;height:auto}
table{border-collapse:collapse}
</style></head><body><div class="article-content">
<table><tr><td>Scope</td><td><code>VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS</code></td></tr></table>
<figure class="article-chart"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "V22_built_page_overflow_and_missing_link_fails",
                rc == 1
                and any("HORIZONTAL_OVERFLOW (f320)" in e for e in rep["errors"])
                and any("HORIZONTAL_OVERFLOW (f390)" in e for e in rep["errors"])
                and any("MISSING_FIGURE_LINK" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:3]}",
            )

            # 25. Mismatched figure link targets (both unrelated /wrong-other.svg AND sibling-prefix /layout-demo-evidence.svg) -> MUST FAIL
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px;font-family:sans-serif}
img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<figure class="article-chart"><a href="/assets/charts/wrong-other.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>
<figure class="article-chart"><a href="/assets/charts/layout-demo-evidence.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart 2"></a></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            mismatches_320 = [e for e in rep["errors"] if "MISMATCHED_FIGURE_LINK (f320)" in e]
            check(
                "V22_mismatched_figure_link_target_fails",
                rc == 1
                and any("wrong-other.svg" in e for e in mismatches_320)
                and any("layout-demo-evidence.svg" in e for e in mismatches_320),
                f"rc={rc}, mismatches_320={len(mismatches_320)}",
            )

            # 26. Hidden figure link + unloaded broken image -> MUST FAIL
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px;font-family:sans-serif}
img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<figure class="article-chart"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"><a href="/assets/charts/layout-demo.svg" style="display:none">Hidden link</a></figure>
<figure class="article-chart"><a href="/assets/charts/does-not-exist.svg"><img src="/assets/charts/does-not-exist.svg" alt="Broken chart"></a></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "V22_hidden_link_and_unloaded_image_fail",
                rc == 1
                and any("HIDDEN_FIGURE_LINK" in e for e in rep["errors"])
                and any("UNLOADED_FIGURE_IMAGE" in e for e in rep["errors"]),
                f"rc={rc}, errors={rep['errors'][:3]}",
            )

            # 27. Clean positive control: wrapped table + visible matching figure link + loaded image -> MUST PASS
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px;font-family:sans-serif}
img{max-width:100%;height:auto}
table{border-collapse:collapse;width:100%}
</style></head><body><div class="article-content">
<table style="overflow-wrap:anywhere"><tr><td>Scope</td><td><code>VERY_LONG_UNBROKEN_CONFIGURATION_IDENTIFIER_VALUE_THAT_OVERFLOWS_390PX_VIEWPORTS</code></td></tr></table>
<figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc, rep = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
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
            p_prose, _ = make_post(td, "blocking-word-in-prose", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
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
            rc, rep = run_checker(str(p_prose), "--repo-root", str(td), "--manifest", str(a_prose), "--check-links")
            check(
                "PR1456_07_blocking_word_in_verified_claim_prose_passes",
                rc == 0 and not rep["errors"] and rep.get("publication_authorized") is True,
                f"rc={rc}, errors={rep['errors'][:2]}",
            )

            # 37. Thread #8: Ancestor opacity:0 hides figure and link -> MUST FAIL
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<div style="opacity:0"><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Hidden chart"></a></figure></div>
</div></body></html>""",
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
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<p><img src="/assets/charts/layout-demo.svg" alt="Markdown chart"></p>
</div></body></html>""",
                encoding="utf-8",
            )
            rc_md_fail, rep_md_fail = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            figs_md = len(rep_md_fail.get("layout_check", {}).get("viewports", {}).get("f320", {}).get("figures", []))
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<p><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Markdown chart"></a></p>
</div></body></html>""",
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
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<figure class="article-chart"><a href="/assets/charts/layout-demo.svg?v=2#details"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc_qf_ok, rep_qf_ok = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            lay_html.write_text(
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<figure class="article-chart"><a href="/assets/charts/wrong-other.svg?v=2#details"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>
</div></body></html>""",
                encoding="utf-8",
            )
            rc_qf_bad, rep_qf_bad = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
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
                """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;padding:12px}img{max-width:100%;height:auto}
</style></head><body><div class="article-content">
<figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="Demo chart"></a></figure>
</div></body></html>""",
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

            # 43. Section 4: Valid REVISE never signals publication approval; --require-publish fails closed on REVISE
            rc_rev_plain, rep_rev_plain = run_checker(str(p_rev), "--repo-root", str(td), "--manifest", str(a_rev), "--check-links")
            rc_rev_req, rep_rev_req = run_checker(
                str(p_rev), "--repo-root", str(td), "--manifest", str(a_rev), "--check-links", "--require-publish"
            )
            rc_pub_req, rep_pub_req = run_checker(
                str(p_ok), "--repo-root", str(td), "--manifest", str(a_ok), "--check-links", "--require-publish"
            )
            check(
                "PR1456_S4_revise_never_authorizes_publish_and_require_publish_enforces",
                rc_rev_plain == 0
                and rep_rev_plain.get("status") == "VALID_REVISE"
                and rep_rev_plain.get("publication_authorized") is False
                and rep_rev_plain.get("publication_status") == "BLOCKED_REVISE"
                and rc_rev_req == 1
                and any("PUBLICATION_NOT_AUTHORIZED" in e for e in rep_rev_req["errors"])
                and rc_pub_req == 0
                and rep_pub_req.get("publication_authorized") is True
                and rep_pub_req.get("publication_status") == "AUTHORIZED_FOR_PUBLISH",
                f"rev_status={rep_rev_plain.get('status')}, rev_auth={rep_rev_plain.get('publication_authorized')}, rc_rev_req={rc_rev_req}, rc_pub_req={rc_pub_req}",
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
            cp_html.write_text("<!doctype html><html><body><div class=\"article-content\"><p>OK</p></div></body></html>", encoding="utf-8")
            orig_size = cp_post.stat().st_size
            sh_proc = subprocess.run(
                [
                    "sh",
                    "-c",
                    f'python3 "{CHECKER}" --manifest path/to/private-assessment.md _posts/2026-12-30-sample.md --check-links --check-layout',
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
            p_ep, _ = make_post(td, "escaped-pipe", f"Valid [Doc](http://127.0.0.1:{port}/ok).\n", svg_a)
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
            rc_ep_ok, rep_ep_ok = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_ep_ok), "--check-links")
            check(
                "ADV_01_escaped_pipes_no_bypass_and_no_false_rejection",
                rc_ep_b == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_ep_b["errors"])
                and rc_ep_ok == 0
                and rep_ep_ok.get("publication_authorized") is True,
                f"rc_bypass={rc_ep_b}, rc_ok={rc_ep_ok}",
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
            p_sha_lay, _ = make_post(td, "sha-stale", "![Chart](/assets/charts/stale-asset-demo.svg)\n", svg_text=None)
            sha_html = site_dir / "2026" / "12" / "30" / "sha-stale" / "index.html"
            sha_html.parent.mkdir(parents=True, exist_ok=True)
            sha_html.write_text(
                '<!doctype html><html><body><div class="article-content"><p><a href="/assets/charts/stale-asset-demo.svg"><img src="/assets/charts/stale-asset-demo.svg" alt="C"></a></p></div></body></html>',
                encoding="utf-8",
            )
            rc_sha_stale, rep_sha_stale = run_checker(str(p_sha_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            # Single-axis overflow-x: hidden with width: 0
            lay_html.write_text(
                '<!doctype html><html><head><style>body{margin:0}img{max-width:100%;height:auto}</style></head><body><div class="article-content">'
                '<div style="overflow-x:hidden;width:0"><figure class="article-chart"><a href="/assets/charts/layout-demo.svg"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure></div>'
                '</div></body></html>',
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
            lay_html.write_text(
                '<!doctype html><html><head><style>body{margin:0}img{max-width:100%;height:auto}</style></head><body><div class="article-content">'
                '<figure class="article-chart"><a href="/assets/charts/layout-demo.txt"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure>'
                '</div></body></html>',
                encoding="utf-8",
            )
            rc_txt_lnk, rep_txt_lnk = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            a_bare_em = init_assessment(td, p_ep, verdict="PUBLISH", status_row="\u2139 OPINION-BOUNDED")
            rc_be, rep_be = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_bare_em), "--check-links")
            check(
                "ADV_14_18_non_image_stem_rejected_and_bare_emoji_accepted",
                rc_txt_lnk == 1
                and any("MISMATCHED_FIGURE_LINK" in e for e in rep_txt_lnk["errors"])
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
                td, "indented-fence", f"    ```text\n[Broken](http://127.0.0.1:{port}/missing-ind)\n", svg_a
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
            lay_html.write_text(
                '<!doctype html><html><head><style>body{margin:0}img{max-width:100%;height:auto}</style></head><body><div class="article-content">'
                '<figure class="article-chart"><a href="/assets/charts/layout-demo.svg?x=1&amp;y=2"><img src="/assets/charts/layout-demo.svg" alt="C"></a></figure>'
                '</div></body></html>',
                encoding="utf-8",
            )
            rc_amp, rep_amp = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            amp_href = rep_amp.get("layout_check", {}).get("viewports", {}).get("f320", {}).get("figures", [{}])[0].get("links", [{}])[0].get("href", "")
            # Now remove hero.svg from _site and confirm STALE_BUILD fires even though index.html is fresh
            (site_dir / "assets" / "images" / "hero.svg").unlink()
            rc_mhero, rep_mhero = run_checker(str(p_lay), "--repo-root", str(td), "--check-layout", "--site-dir", str(site_dir))
            check(
                "R2_06_unescaped_query_amp_and_missing_built_hero_stale",
                rc_amp == 0
                and amp_href == "/assets/charts/layout-demo.svg?x=1&y=2"
                and rc_mhero == 1
                and any("STALE_BUILD" in e for e in rep_mhero["errors"]),
                f"rc_amp={rc_amp}, amp_href={amp_href}, rc_mhero={rc_mhero}",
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
            rc_sdok, rep_sdok = run_checker(str(p_ep), "--repo-root", str(td), "--manifest", str(a_sd_ok), "--check-links")
            check(
                "R3_01_single_dash_gfm_separators_neg_and_pos",
                rc_sdb == 1
                and any("BLOCKING_STATUS_IN_PUBLISH" in e for e in rep_sdb["errors"])
                and rc_sdok == 0
                and rep_sdok.get("publication_authorized") is True,
                f"rc_bypass={rc_sdb}, rc_ok={rc_sdok}",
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
    finally:
        httpd.shutdown()
        httpd.server_close()

    print(f"\nSummary: {len(passed)} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
