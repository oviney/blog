#!/usr/bin/env python3
"""Automated regression test suite for `scripts/check-editorial-verification.py`.

Uses disposable temporary directories and a controlled local HTTP server on 127.0.0.1
so tests never depend on external websites remaining broken or online.

Preserves all 8 v2.0.0 regression tests and adds v2.1.0 coverage for:
- Missing, unrecognised, or ambiguous verdicts failing closed
- Formatted backtick/parenthetical PUBLISH headers parsing cleanly and still enforcing blockers
- Missing, failed, or unjustified N/A Section A Editorial Judgements failing even with green Section B
- Positive controls for an unrelated opinion essay (justified N/A), a complete technical review,
  and a properly structured REVISE assessment.
"""
from __future__ import annotations

import http.server
import json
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


def main() -> int:
    httpd = socketserver.TCPServer(("127.0.0.1", 0), FixtureHandler)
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

            # 3. Access-restricted 403 distinguished from broken 404
            p_403, _ = make_post(
                td,
                "restricted-403",
                f"See [Gated](http://127.0.0.1:{port}/forbidden).\n\n## References\n\n1. [Gated](http://127.0.0.1:{port}/forbidden)\n",
                svg_a,
            )
            rc, rep = run_checker(str(p_403), "--repo-root", str(td), "--check-links")
            check(
                "U02_distinguish_403_from_404",
                rc == 0 and any("ACCESS_RESTRICTED (403)" in w for w in rep["warnings"]) and not rep["errors"],
                f"rc={rc}, warnings={len(rep['warnings'])}",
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
            (site_dir / "assets" / "charts" / "layout-demo.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400">'
                '<rect width="960" height="400" fill="#f3efe4"/></svg>',
                encoding="utf-8",
            )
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
            p_lay, _ = make_post(td, "layout-demo", "Layout test post.\n", svg_a)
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
    finally:
        httpd.shutdown()

    print(f"\nSummary: {len(passed)} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
