---
layout: post
title: "Local AI looks cheaper than it is"
date: 2026-12-26
author: "Ouray Viney"
categories: ["Quality Engineering"]
description: "Across 1,800 local Ollama runs, parsers, flawed tests, and review time drove real AI costs, making verified outcomes the metric that matters."
subtitle: "Running models on your own hardware eliminates API fees. The real bill hides in parsers, flawed tests, and human review."
slug: "local-ai-engineering-costs"
tags: [quality-engineering, software-engineering, local-ai, llm-evaluation, test-automation]
image: /assets/images/local-ai-engineering-costs-hero.svg
image_alt: "Wrapped output blocks approach a strict red parser gate where outer formatting wrappers are blocked while clean inner payloads pass through to a navy verification chamber."
image_caption: "Parser rules can swing local model pass rates"
---

Running AI models on your own hardware sounds like a tidy way to cut engineering bills: buy the machine once, skip the per-token invoices, and move routine work off commercial frontier models. The catch is that token fees are rarely the whole bill—and model leaderboards are a poor guide to what actually fails in production.

In my own tests, Google’s Gemma 4 passed only 126 of 300 engineering checks. On a standard scorecard, that looks like a model you quietly drop. Yet inspecting the failures turned up something no leaderboard would have caught: I could get 295 passes out of the very same responses.

All it took was stripping one enclosing formatting wrapper (the triple backticks models wrap around code blocks) and running the grader again. No prompts changed. No model ran a second time. The extra 169 passes came entirely from changing how my software handled the answers.

I started the experiment wanting to know how much engineering work I could move off commercial frontier models onto local hardware. I finished with a sharper question to ask before approving another dollar of AI spend.

**When an automated workflow rejects an answer, how do we know another model call is worth paying for?**

## Sixty tasks, five models

Over two days, I ran five local models through Ollama on an Apple M5 Max across 60 short, synthetic scenarios covering six kinds of engineering work, ten scenarios apiece.

| Task | What a passing answer had to do |
|---|---|
| Code generation | Produce a Python integer expression that matched a reference implementation on every input from 0 through 200. |
| Test generation | Supply correct expected values and expose at least one deliberately introduced defect. |
| Defect diagnosis | Identify the supported cause and cite the decisive evidence, including when the cause was unknown. |
| Code review | Identify defective lines in a short snippet or return an empty list for correct code. |
| Document analysis | Extract the requested fact and its source, accounting for corrections and missing information. |
| Instruction following | Apply rules for filtering, ordering, and handling retries, then return the required structure. |

Each scenario ran five times with matched seeds. The first round tested Qwen, Muse, and Gemma; the second tested Qwen again alongside Lightning and Cascade. That produced **1,800 responses across 60 distinct scenarios**. Repeating each prompt five times helped measure consistency, though it did not turn 60 synthetic problems into 1,800 independent examples of engineering work.

Prompts, seeds, the 32,768-token context window, and the 8,192-token output limit were held constant, with reasoning enabled. Each model kept its native sampling defaults, and the local builds differed in implementation and quantization. The numbers describe the exact configurations I ran.

## A deceptive leaderboard

The strict grader checked both the substance of an answer and its required format. Median times include model loading; each row covers 300 responses.

| Local model | Strict passes | Pass rate | Median time |
|---|---:|---:|---:|
| Muse Glimmer 1.5 30B | 295 | 98.3% | 7.94 s |
| NVIDIA Nemotron 3.5 Lightning | 275 | 91.7% | 7.34 s |
| Qwen4 35B A3B, first run | 173 | 57.7% | 1.58 s |
| Qwen4 35B A3B, repeat | 166 | 55.3% | 1.64 s |
| NVIDIA Nemotron Cascade-3 | 141 | 47.0% | 5.01 s |
| Google Gemma 4 31B | 126 | 42.0% | 5.22 s |

Even the Qwen repeat hid more churn than its headline score suggested. Across 300 matched prompt-and-seed pairs, 30 passed only on the first run and 23 only on the second. A neat seven-pass gap concealed 53 flips in outcome. In an automated workflow, the distinction matters: did those flips alter harmless formatting or a decision an engineer would act on?

## Rejected on the first character

One test-generation scenario asked for test cases targeting a pagination function with 25 records per page. The buggy implementation used `x // 25`, silently dropping any partial page.

Gemma returned two input and expected-output pairs, wrapped in the formatting shown here:

~~~~text
```json
[[1, 1], [26, 2]]
```
~~~~

Both tests work. One record requires one page; 26 records require two. The faulty implementation returns zero and one, so either test exposes the bug.

My parser threw the response out before checking either case. The prompt asked for a raw JSON array, and the very first character was a backtick.

After reviewing the failures, I added a second scoring pass that stripped a single enclosing formatting wrapper and handed the interior straight back to the original grader (see chart). It made no field edits, type conversions, or guesses about intent.

![Economist-style dumbbell chart showing strict local model pass rates versus pass rates after removing one formatting wrapper: Gemma 4 jumps from 42.0% to 98.3% (+169 passes), Cascade-3 from 47.0% to 90.0% (+129), Qwen4 repeat from 55.3% to 88.0% (+98), and Qwen4 first run from 57.7% to 89.3% (+95), while Muse Glimmer (98.3%) and Nemotron Lightning (91.7%) stay unchanged.](/assets/charts/local-ai-engineering-costs.svg)

| Local model | Strict | After wrapper removal | Additional passes |
|---|---:|---:|---:|
| Muse Glimmer | 98.3% | 98.3% | 0 |
| Nemotron Lightning | 91.7% | 91.7% | 0 |
| Qwen4, first run | 57.7% | 89.3% | 95 |
| Qwen4, repeat | 55.3% | 88.0% | 98 |
| Nemotron Cascade-3 | 47.0% | 90.0% | 129 |
| Gemma 4 | 42.0% | 98.3% | 169 |

Both columns belong on the ledger. If a downstream system strictly requires raw JSON, Gemma broke that contract 169 times on otherwise sound answers. If I own the receiving system, I can choose to strip that wrapper while still enforcing every schema and semantic check inside it.

Because I designed that rule after seeing the failures, I would not trust it in production until it is frozen and tested on unseen responses—including malformed payloads that must still be rejected.

## When the answer key is the bug

Integration code was not the only flaw in the harness. All five of Muse’s failures came from a single code-review question.

Given a list of at least three IDs ordered oldest first, return the latest three, newest first. Which lines contain functional defects?

```python
recent = ids[:3]
return recent
```

My answer key expected `[1, 2]`. Muse returned `[1]` on all five runs.

I had assumed line one would slice the last three IDs and line two would reverse them. Then I tested a one-line fix:

```python
recent = ids[:-4:-1]
return recent
```

It worked for every list length I checked, from 3 through 101. Line two did not need to change at all.

Because the prompt asked only for line numbers, I wrote and verified the fix myself; I had no proof Muse would have generated that exact slice. I left the original score untouched and documented the ambiguity. **My answer key had quietly turned one implementation preference into a hard requirement**—the exact test-design defect I would flag in a product team’s code review, sitting inside my own evaluation harness.

## Five minutes on a real design

Synthetic tests only go so far, so I next handed Muse a real adjudication task: a proposed engineering design, 24 acceptance criteria, relevant source excerpts, and two anonymized reviews from commercial frontier models. Its job was to judge which findings the evidence actually supported.

Muse ran for 5 minutes and 27 seconds and recommended four amendments. One sharpened a distinction that regularly derails automated quality checks: if a scanner cannot read the configuration controlling whether a test runs, should it report the test as absent?

Calling it “absent” sends an engineer hunting for a missing test. Calling it “unknown” and naming the unreadable configuration tells the engineer what evidence to fetch. One word sends the same scan down two very different paths.

That local adjudication consumed zero additional GitHub Copilot credits. Still, the two frontier reviews were already inputs to the step, and I did not measure what a commercial model would have cost for the same adjudication—or whether the local pass saved anyone time.

## The case against running locally

The tasks that are cheapest to verify are often the ones teams spend the least on anyway. Some can be solved more reliably with ordinary code. Harder, ambiguous engineering decisions may still demand a frontier model and an experienced engineer.

Worse, a “free” local step can quietly raise total cost. Add a local review, wait five minutes, inspect the output, and escalate the same question to a frontier model anyway, and the workflow is now both slower and more expensive. Owning the hardware does not erase operating costs or the engineering time spent maintaining the evaluation harness.

That is why the right metric is **cost per verified engineering outcome**.

For test generation, an output counts only when the test passes against the correct implementation, catches the target defect, and meets the team’s acceptance criteria. Every failed attempt, retry, escalation, and minute of human review goes into the numerator. Only accepted work goes into the denominator.

A fair comparison between local and commercial models belongs on the same unseen engineering tasks, grouped by risk, with acceptance rules frozen upfront and identical output handling on both sides. Otherwise a team can easily credit a local model for a parser fix that would have improved either option.

## Pricing verified work

This experiment did not prove a dollar saving. It proved something more immediately useful: **169 rejected answers already met every substantive check without another inference call**.

Before paying for retries or escalating to a pricier model, teams should know whether the failure lives in the model’s answer, the integration layer, or the test grading it.

The business question for any engineering leader is plain. **With the same budget and the same quality bar, how much more verified work can we deliver?**
