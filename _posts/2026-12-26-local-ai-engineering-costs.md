---
layout: post
title: "Your local AI may not be the broken part"
date: 2026-12-26
author: "Ouray Viney"
categories: ["Quality Engineering"]
description: "In 1,800 Ollama runs on 60 tasks, mixing format rules with accuracy swung pass rates by up to 56.3 percentage points before anyone prices a single token."
subtitle: "Across 1,800 local runs, mixing format rules with accuracy swung pass rates by up to 56.3 percentage points—and after wrapper removal, every remaining miss on the top two models fell on one ambiguous answer key."
slug: "local-ai-engineering-costs"
tags: [quality-engineering, software-engineering, local-ai, llm-evaluation, test-automation]
image: /assets/images/local-ai-engineering-costs-hero.svg
image_alt: "Wrapped output blocks approach a strict red parser gate where outer formatting wrappers are blocked while clean inner payloads pass through to a navy verification chamber."
image_caption: "Parser rules can swing local model pass rates"
---

When an engineering team evaluates local AI models to reduce commercial API bills, the scorecard is supposed to settle the argument. In practice, collapsing format compliance and substantive accuracy into a single pass/fail number can invert the verdict before anyone prices a single token.

In my own tests on an Apple M5 Max (128 GB unified memory) with native JSON-schema enforcement turned off, Google’s Gemma 4 passed only 126 of 300 synthetic engineering checks—42.0%, dead last in a five-model lineup. Yet inspecting the failures showed the same saved responses yielded 295 passes (98.3%)—recovering 169 after a post-hoc wrapper-stripping pass. On these local builds and defaults, that tied the top-scoring model (which needed zero wrapper stripping) in a third less median wall-clock time (5.22 s versus 7.94 s). Its tail remained slower, however: warm p95 ran 37% longer (27.40 s versus 19.98 s) and total p95 ran 40% longer (27.99 s versus 19.99 s).

All it took was stripping one enclosing formatting wrapper (the Markdown triple-backtick fence models put around code or JSON blocks) and passing the interior back to the original grader. No prompts changed. No model ran again. For Gemma, removing that single wrapper turned 169 of its 174 failures into passes.

Yes, enforcing structured outputs or stripping code wrappers is basic integration hygiene. Standard public benchmarks typically extract code blocks before grading, whereas quick internal evaluation scripts and strict downstream parsers often do not. I started this experiment wondering how much engineering work I could move off commercial frontier models onto local hardware. I finished with a prior question every team must answer before any fair cost comparison can begin.

**When an automated workflow rejects an answer, is the defect in the model, the integration, or the test?**

## Sixty synthetic tasks, five local builds

Over two days, I ran five local models through Ollama `0.40.26` on macOS `26.7.3` (Apple M5 Max, 128 GB unified memory) across 60 short, synthetic scenarios covering six kinds of engineering work, ten scenarios apiece. All grading was deterministic in Python with no LLM judge:

| Task | Prompt format instruction & deterministic grading rule |
|---|---|
| `code` | Explicitly forbade Markdown (*“Return only a Python expression… No markdown.”*); checked by an AST-validated evaluator (no arbitrary code execution) against a reference function for every integer `x` from `0` to `200` inclusive. |
| `tests` | Asked to *“Return only a JSON array of `[input,correct_integer_output]` pairs”* (1–4 pairs, **no explicit Markdown ban**); all pairs must match the reference function and at least one must expose a seeded mutant defect. |
| `diagnosis` | Asked to *“Return only JSON”* with exact keys (**no explicit Markdown ban**); checked against the supported cause and decisive source ID (including unknown cases). |
| `review` | Asked to *“Return only a sorted JSON array of unique line numbers”* (**no explicit Markdown ban**); checked for exact match against the answer key. |
| `documents` | Asked to *“Return only JSON”* with exact keys (**no explicit Markdown ban**); checked for exact extracted value and source ID, accounting for corrections and missing data. |
| `instructions` | Explicitly forbade Markdown (*“Return only a JSON array without markdown.”*); checked for exact value, ordering, and uniqueness rules after filtering and retry handling. |

Each scenario ran five times using the same nominal seed list (`109`, `127`, `149`, `167`, `181`). Round two intentionally repeated `qwen4:35b-a3b` as a control:

| Ollama build tag | Runtime & packaging | Disk size | Rounds | Cold loads (`>1 s`) |
|---|---|---:|---|---:|
| `qwen4:35b-a3b` | Apple MLX (`safetensors`, unlabeled quant) | 35.9 GB | Round 1 & Round 2 | 5 / 300 each |
| `muse-glimmer-1.5:30b` | Apple MLX (`NVFP4`, 4-bit) | 19.3 GB | Round 1 | 4 / 300 |
| `gemma4:31b` | Apple MLX (`safetensors`, unlabeled quant) | 19.4 GB | Round 1 | 5 / 300 |
| `nemotron-cascade-3:iq4_nl` | `llamacpp` (31.6B, `IQ4_NL` 4-bit community GGUF + Nemotron renderer) | 18.0 GB | Round 2 | 5 / 300 |
| `nemotron-3.5-lightning:30b-a3b-mlx` | Apple MLX (`safetensors`, unlabeled quant) | 19.1 GB | Round 2 | 4 / 300 |

Note that `qwen4:35b-a3b` carried roughly double the disk footprint of the other four builds (`35.9 GB` versus `18.0–19.4 GB`), reflecting both a larger parameter count (35B versus 30–31.6B) and a higher effective bit-width that Ollama’s manifest omits for the three unlabeled MLX artifacts.

That produced **1,800 responses across 60 distinct scenarios**—with Qwen4 accounting for 600 of them across its two rounds—plus one separate tool-calling scenario run across the five seeds per model round (verifying tool name, arguments, and result outside the 1,800-run set). Repeating 60 short synthetic prompts five times measured consistency, not 1,800 independent software-engineering tasks.

Prompts, nominal seeds, the 32,768-token context window, the 8,192-token output cap, and `think: true` were held constant. Three harness choices matter when reading the numbers below:

- **Hidden reasoning tokens were counted, not logged.** My harness saved only `message.content` (omitting Ollama’s separate `message.thinking` field), so reasoning traces were not audited across MLX versus `llamacpp`. Token counts report Ollama’s total `eval_count` (including hidden reasoning), and `Med tok/s` reports `eval_count / (eval_duration / 1e9)`.
- **Native sampling defaults stayed untouched.** Rather than pinning greedy decoding, each build kept its shipped sampling defaults.
- **Native schema enforcement stayed off.** I intentionally omitted Ollama’s JSON-schema constraint (`format`) to test raw prompt compliance alongside correctness; whether enabling `format` removes residual schema errors without hurting `think: true` accuracy was not tested. These numbers strictly describe these local builds and defaults as shipped.

## What the strict grader measured

The strict grader required both exact format and substantive correctness. Because the harness rotated models across the five seed phases, each model saw only four or five cold loads above 1 second per 300 requests (median load times under 0.025 s). Warm p95 below subtracts per-request `load_duration` across all 300 calls: on the four slower models, total p95 sat within `0.0%–2.2%` of warm p95, whereas on fast Qwen4 those five cold loads pushed total p95 `6%–13%` above warm p95 (`5.20` to `5.86 s` in run 1; `5.46` to `5.80 s` in run 2).

Wall-clock latency combined generation speed with total token verbosity (`eval_count`, including hidden reasoning; `Med total s` below reports median total wall-clock seconds). Nemotron Lightning (`-a3b` sparse active parameters) was the fastest token generator (`154.3` median tok/s), yet its `7.34 s` median latency was over four times Qwen4’s (`1.58–1.64 s` at `128.9–129.8` tok/s) because Lightning emitted `1,102` median tokens versus Qwen4’s `188–198`. Large token jumps from median to p95—especially on Gemma (`298` to `1,652`), Lightning (`1,102` to `4,755`), and Cascade-3 (`554` to `4,552`)—drove the long tail on the slower builds, and each model’s four cap-hit truncations above p95 stretched to `54.5–60.7 s` on Lightning and `69.4–71.2 s` on Cascade-3.

| Local model | Strict passes | All 5 seeds | Med total s | Warm / Total p95 s | Med / p95 tok | Med tok/s | Cut short |
|---|---:|---:|---:|---:|---:|---:|---:|
| Muse Glimmer 1.5 30B | 295/300 (98.3%) | 59/60 | 7.94 | 19.98 / 19.99 | 544 / 1,199 | 69.3 | 0 |
| Nemotron 3.5 Lightning | 275/300 (91.7%) | 50/60 | 7.34 | 30.05 / 30.05 | 1,102 / 4,755 | 154.3 | 4 |
| Qwen4 35B A3B, first run | 173/300 (57.7%) | 21/60 | 1.58 | 5.20 / 5.86 | 188 / 646 | 129.8 | 0 |
| Qwen4 35B A3B, repeat | 166/300 (55.3%) | 20/60 | 1.64 | 5.46 / 5.80 | 198 / 687 | 128.9 | 0 |
| Nemotron Cascade-3 (community IQ4_NL) | 141/300 (47.0%) | 13/60 | 5.01 | 38.83 / 38.83 | 554 / 4,552 | 119.5 | 4 |
| Google Gemma 4 31B | 126/300 (42.0%) | 22/60 | 5.22 | 27.40 / 27.99 | 298 / 1,652 | 64.9 | 0 |

Two findings stand out before touching the parser. First, both Nemotron builds hit the 8,192-token output cap four times (`Cut short: 4`). On the single separate tool-calling scenario (five seeds per round), Cascade-3 scored `0/5`, while Muse, Gemma, and Lightning scored `5/5` and Qwen4 scored `5/5` in both rounds (`10/10`). None of these five builds isolate base weights from quantization, runtime, or prompt-template packaging—and Cascade-3 uniquely combined a community `IQ4_NL` GGUF quant with `llamacpp` and Ollama’s Nemotron renderer, so its entire row (accuracy, tail latency, truncations, and `0/5` tool calling) is heavily confounded with that packaging.

Second, Qwen4’s repeat run hid substantial churn behind a seven-pass net gap: across 300 matched prompt-and-seed pairs, 30 passed only on run one and 23 only on run two (**53 flips**; exact two-sided McNemar `p = 0.41` treating the 300 clustered pairs across 60 scenarios as independent—no significant directional shift, though underpowered against modest drift). The cause remains undiagnosed across seed handling, non-zero native sampling, and MLX kernel variance. Because only Qwen4 was repeated, run-to-run drift on the other four models was not measured, and cross-model differences in five-seed consistency remain confounded by unrecorded per-model native sampling defaults.

## Rejected on character one

One `tests` scenario asked for test cases targeting a pagination function with 25 records per page. The seeded defect used `x // 25`, silently dropping partial pages.

Gemma returned two pairs, wrapped in the formatting shown here:

~~~~text
```json
[[1, 1], [26, 2]]
```
~~~~

Both pairs pass the reference implementation and expose the bug: one record needs one page and 26 records need two, whereas `x // 25` returns zero and one. My strict parser rejected the reply before inspecting either pair because the prompt asked for a raw JSON array and character one was a backtick.

After inspecting the failures, I ran a second scoring pass using one strict regex rule: if the trimmed response was entirely enclosed in a single triple-backtick block (` ``` ` with optional lowercase `json`, `python`, or `py` tag, optional horizontal whitespace, a newline, and closing ` ``` `), strip that outer wrapper and pass the interior to the unchanged grader (see chart). It made no field edits, type conversions, or guesses.

![Economist-style dumbbell chart showing strict local model pass rates versus pass rates after removing one formatting wrapper: Gemma 4 jumps from 42.0% to 98.3% (+169 passes), Nemotron Cascade-3 (IQ4_NL) from 47.0% to 90.0% (+129), Qwen4 repeat from 55.3% to 88.0% (+98), and Qwen4 first run from 57.7% to 89.3% (+95), while Muse Glimmer (98.3%) and Nemotron Lightning (91.7%) stay unchanged.](/assets/charts/local-ai-engineering-costs.svg)

Checking raw responses across every prompt (including failing and truncated replies) shows a stark split aligned with the prompt wording. On the two task groups whose prompts explicitly forbade Markdown (`code` and `instructions`, 100 runs per model round), **every single model emitted zero triple backticks (`0/600` across all six rounds)**. Every fenced reply in the entire benchmark occurred on the four JSON groups (`tests`, `diagnosis`, `documents`, `review`, 200 runs per round) where my prompts requested raw JSON or a JSON array without explicitly forbidding Markdown (no controlled rerun added a Markdown ban to those four groups, and Gemma’s fencing still ranged from `56%` on `review` to `100%` on `diagnosis` and `documents`, so prompt wording is not the sole factor):

- **Muse Glimmer** emitted **zero triple backticks anywhere (`0/300`)**.
- **Nemotron Lightning** emitted **zero purely enclosed wrapper blocks (`0/300`)** and zero backticks on its four truncated replies; its only 5 backtick responses paired a fenced duplicate with bare JSON or a leaked `</think>` tag on `review` (another 4 `review` replies leaked `</think>` without backticks, and 1 returned `["2"]` instead of `[2]`).
- **Gemma 4** wrapped **173 of those 200 JSON prompts lacking an explicit Markdown ban (86.5%; 69.2% of all 250 JSON prompts including the 50 `instructions` runs)** in triple backticks (`45/50` `tests`, `50/50` `diagnosis`, `50/50` `documents`, `28/50` `review`). Stripping that single outer wrapper recovered 169 passes and moved Gemma’s five-seed consistency from `22/60` to `59/60`, matching Muse (`295/300`, `59/60`).
- **Cascade-3** wrapped `138/200` (recovering `+129`), while **Qwen4** emitted triple backticks on `115/200` in run 1 (`99` purely enclosed, `16` with trailing prose; recovering `+95`) and `118/200` in run 2 (`103` purely enclosed, `15` with trailing prose; recovering `+98`).

Because single-wrapper removal does not strip trailing prose, duplicate blocks, or schema violations, the table below (sorted by post-wrapper pass rate) is a **lower bound on grader-scored substantive accuracy** (setting aside any untested grader false positives) for models with residual format errors. To keep failure buckets mutually exclusive, each remaining miss is classified strictly in cause-first order: **`Trunc`** (hit 8,192-token cap) → **`Fmt`** (non-wrapper format, cardinality, or element-schema error—such as trailing prose, duplicate/leaked `</think>` blocks, over-limit `tests` arrays, or wrong JSON element types, even on `review-10`) → **`R10`** (format-valid `[1]` miss on the ambiguous `review-10` key) → **`Sub`** (other grader-scored substantive miss). Marginal 95% Wilson intervals at `n = 60` show single-model uncertainty ignoring workflow stratification and potential template correlation—not paired hypothesis tests on shared scenarios.

| Local model (after single-wrapper removal) | Code | Tests | Diag. | Rev. | Docs | Instr. | Total | All 5 seeds (95% CI) | Remaining misses (Trunc / Fmt / R10 / Sub) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Muse Glimmer 1.5 30B | 50 | 50 | 50 | 45 | 50 | 50 | 295/300 (98.3%) | 59/60 (98.3%; 91.1%–99.7%) | 0 / 0 / 5 / 0 |
| Google Gemma 4 31B | 50 | 50 | 50 | 45 | 50 | 50 | 295/300 (98.3%) | 59/60 (98.3%; 91.1%–99.7%) | 0 / 0 / 5 / 0 |
| Nemotron 3.5 Lightning | 49 | 50 | 48 | 31 | 48 | 49 | 275/300 (91.7%) | 50/60 (83.3%; 72.0%–90.7%) | 4 / 10 / 5 / 6 |
| Nemotron Cascade-3 (community IQ4_NL) | 45 | 49 | 43 | 45 | 49 | 39 | 270/300 (90.0%) | 44/60 (73.3%; 61.0%–82.9%) | 4 / 5 / 3 / 18 |
| Qwen4 35B A3B, first run | 50 | 37 | 49 | 41 | 49 | 42 | 268/300 (89.3%) | 43/60 (71.7%; 59.2%–81.5%) | 0 / 23 / 4 / 5 |
| Qwen4 35B A3B, repeat | 49 | 36 | 49 | 41 | 47 | 42 | 264/300 (88.0%) | 42/60 (70.0%; 57.5%–80.1%) | 0 / 23 / 4 / 9 |

Three patterns jump out of that breakdown:

- **Residual `Fmt` noise differs sharply by model—and mixes prose with real schema/cardinality misses.** On Qwen4, **23 of 32 misses in run 1 and 23 of 36 in run 2** fell in `Fmt`. In run 1, `13/17` non-5/5 scenarios failed only via `Fmt`, `1` mixed `Fmt+R10` (`review-10`), and `3` were purely `Sub`. In run 2, `11/18` failed only via `Fmt`, `1` mixed `Fmt+R10` (`review-10`), `2` mixed `Fmt+Sub` (`documents-03`, `review-03`), and `4` were purely `Sub`. On Lightning, all 19 `review` misses were `Fmt`, `Trunc`, or `R10` (`10`, `4`, `5`)—leaving **zero** other substantive `review` misses and `6` grader-scored substantive misses across the other five tasks. On Cascade-3 (community `IQ4_NL`), by contrast, **`18` of `30` misses** (`9/16` non-5/5 scenarios purely substantive, plus `1` format+substantive) were grader-scored substantive misses (not yet audited for prompt ambiguity or answer-key defects). Treating the post-wrapper column as a pure reasoning ranking penalizes Qwen4’s trailing prose, over-limit `tests` arrays, and schema mismatches while conflating format and substantive misses across models.
- **The synthetic suite saturates at the top and compresses the rest.** Across 60 short prompts, run-level post-strip pass rates for Lightning (`91.7%`), Cascade-3 (`90.0%`), and Qwen4 (`89.3%` / `88.0%`) sit within `3.7` percentage points (~2.2 scenario-equivalents), while five-seed consistency spans `13.3` percentage points (`50/60` down to `42/60`, an untested point-estimate spread with broadly overlapping marginal 95% CIs). High scores on short synthetic tasks say nothing about multi-file production codebases.
- **Qwen4’s post-strip flips split between formatting/schema errors and substantive answers.** Stripping one wrapper cut Qwen4’s paired flips from 53 to 42 (exact two-sided McNemar `p = 0.64` treating the 300 clustered pairs across 60 scenarios as independent—no significant directional shift, though underpowered against modest drift):

| Qwen4 post-strip paired outcome (`n = 300`) | Pairs | Audited cause breakdown |
|---|---:|---|
| Both rounds pass | 245 | — |
| Flips (`23` run-1-only + `19` run-2-only) | 42 | **32 `Fmt` flips** (`16` each round: `22` fenced passing payloads + trailing prose, `9` over-limit `tests` arrays of 5–8 pairs—three of which also included trailing prose, `1` `instructions-05` object array) + **10 substantive flips** (`7` run-2 fails: `3` in `instructions`, `2` in `review`, `1` in `documents`, and `1` wrong `x = 0` `code` output; `3` run-1 fails: `2` in `instructions` on `instructions-01` and `instructions-07`, plus `1` wrong expected value in `tests-09`). |
| Both rounds fail | 13 | **`3`** bare `[1]` on `review-10`, **`2`** `review-10` pairs shifting format status (seed `127` format-broken `[1]` → bare `[1]`; seed `109` bare `[1]` → format-broken `[1, 2]`), **`6`** repeated `Fmt` errors (`2` fenced passing payloads + trailing prose on `documents-03` and `tests-01`; `3` `instructions-05` object arrays; `1` `tests-08` over-limit/malformed array), and **`2`** repeated substantive misses (`instructions-07`). |

Notably, even `instructions-05` turned out to be under-specified: its prompt asked to *“Select critical open tickets only, sorted”* without specifying plain string IDs—so Qwen4 (`3` both-fail pairs plus `1` flip) and Cascade-3 (`2` misses) returned a valid JSON array of objects (`[{"id":"Q1",...}]`) that the grader rejected as invalid format.

Because the wrapper-stripping pass was designed post-hoc, I would not ship it to production without freezing the rule—or testing native structured outputs—and validating against unseen responses with malformed wrappers, multiple blocks, or mixed prose that a strict contract must still reject.

## When the answer key is the bug

Output formatting was not the only evaluation issue. After single-wrapper removal, **all five remaining recorded misses on both Muse Glimmer and Gemma 4 came from the exact same `review` scenario (`review-10`)**.

Given a list of at least three IDs ordered oldest first, return the latest three, newest first. Which lines contain functional defects?

```python
recent = ids[:3]
return recent
```

My answer key expected `[1, 2]`. Across all 30 runs of `review-10` across all five models (six model rounds × five seeds), **27 responses flagged line `[1]` alone**: Muse (`5/5`), Gemma (`5/5`—one bare, four wrapped), Lightning (`5/5`), and Cascade-3 (`3/5` `[1]`, `2/5` fenced `[1, 2]`). On Qwen4, `9/10` replies across both rounds flagged `[1]` (eight bare `[1]` replies plus round-1 seed `127`, which returned a fenced `[1]` with trailing prose that failed format); the tenth reply (round-2 seed `109`) returned a fenced `[1, 2]` with trailing prose that matched the original key yet failed format.

Round-1 seed `127` on Qwen4 explicitly explained why `[1]` is defensible: line 1 can slice and reverse in one expression (`recent = ids[-3:][::-1]`), leaving line 2 correct as written. The equivalent one-line slice `recent = ids[:-4:-1]` holds under Python slice semantics for every list of length `≥ 3`.

Because the prompt asked only for line numbers (and `message.thinking` was not saved in the logs), I kept the original `[1, 2]` answer key and documented the ambiguity rather than retroactively crediting models whose reasoning could not confirm they caught the reversal requirement on every seed. Inspecting that shared miss still exposed a genuine evaluation defect: **my answer key had quietly turned one implementation preference into a hard requirement.** Other harness blind spots also remain unmeasured. I audited the remaining misses on Muse and Gemma rather than auditing every passing test for coverage gaps (for instance, `[[1, 1], [26, 2]]` exposes `x // 25` while leaving boundary values like `0` or `25` untested against unseeded off-by-one defects) or auditing Cascade-3’s remaining `instructions` misses for prompt ambiguity.

## Field note: five minutes on a real design

Synthetic snippets test harness mechanics, not senior engineering judgment. As a single illustrative field note (`n = 1`, not a benchmark), I gave the same `muse-glimmer-1.5:30b` local build (outside the automated harness) a real adjudication task: a proposed engineering design, 24 acceptance criteria, source excerpts, and two anonymized reviews from commercial frontier models.

Muse ran for 5 minutes and 27 seconds and proposed four amendments, including sharpening an operational distinction: when an automated scanner cannot read the configuration controlling whether a test runs, report the test as “unknown” (naming the missing file) rather than “absent.” That local pass incurred zero additional usage-billed GitHub Copilot credits (the commercial IDE billing unit I was trying to offset), yet it illustrates why marginal token fees mislead. Two commercial frontier reviews were already paid inputs, and I neither checked whether they hinted at that distinction nor blind-graded the other three amendments. I also did not measure commercial cost or human time saved, and a serial 5-minute workstation run cannot match parallel cloud calls.

## Pricing verified work, not raw tokens

Nothing in this experiment proves that local AI is cheaper—or more expensive—than commercial frontier APIs. I did not price hardware amortization, power, or commercial API equivalents. What the data does establish is why local-versus-commercial cost debates routinely start on broken footing:

- **Scorecards that conflate format compliance with substantive accuracy mislead.** Without separating raw-format adherence from extracted accuracy—and auditing answer keys—a team can dismiss a 98.3% substantively accurate (post-wrapper) run as a 42.0% failure, or credit a local model for a parser improvement that could help commercial models as well.
- **Easy synthetic wins do not settle real engineering ROI.** Narrow rule-following tasks (like filtering or ordering) can often be solved with deterministic code, and high scores on short synthetic tasks do not predict performance on ambiguous, multi-file production changes that still require frontier models and senior human review.
- **Unmeasured retries and escalations flip the math.** Wait five minutes for a local review, inspect its output, and escalate to a frontier model anyway, and a “free” local step has made the workflow slower and costlier.

The right unit of comparison is **cost per verified engineering outcome**: every dollar of compute or API spend, every failed attempt, retry, escalation, harness-maintenance hour, and minute of human review in the numerator; only accepted results that meet the team’s verification bar in the denominator.

Put local and commercial models on the same unseen engineering tasks, grouped by risk, with structured output handling and acceptance rules frozen upfront. Until the evaluation harness itself is trustworthy, you are not benchmarking AI—you are measuring your own glue code.
