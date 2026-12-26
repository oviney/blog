---
layout: post
title: "I Tested Five Local AI Models. Formatting Hid 169 Passes."
date: 2026-12-26
author: "Ouray Viney"
categories: ["Quality Engineering"]
description: "Across 1,800 local Ollama runs, removing one formatting wrapper recovered 169 passes, showing why output handling matters before spending more on AI."
subtitle: "Removing one extra formatting wrapper turned 169 rejected local model answers into passes, reframing AI spend around cost per verified engineering outcome."
slug: "local-ai-engineering-costs"
tags: [quality-engineering, software-engineering, local-ai, llm-evaluation, test-automation]
image: /assets/images/local-ai-engineering-costs-hero.svg
image_alt: "Wrapped output blocks approach a strict red parser gate where outer formatting wrappers are blocked while clean inner payloads pass through to a navy verification chamber."
image_caption: "Parser rules can swing local model pass rates"
---

Gemma 4 passed 126 of my 300 checks. Reviewing the failures turned up something a model leaderboard would have missed. I could get 295 passes out of the very same responses.

I removed one enclosing formatting wrapper (the triple backticks models put around code blocks) wherever it appeared and ran the grader again. No prompts changed. No model ran a second time. The extra 169 passes came from changing how my software handled the answers.

I started this experiment wondering how much of my engineering work I could move off commercial frontier models and run locally. I came away with a question I’d ask before approving more AI spend.

**When a workflow rejects an answer, how do we know another model call is worth paying for?**

## What I tested

Over two days, I ran five models through Ollama on an Apple M5 Max. I built 60 short, synthetic scenarios across six kinds of engineering work, with ten scenarios in each.

| Task | What a passing answer had to do |
|---|---|
| Code generation | Produce a Python integer expression that matched a reference implementation on every input from 0 through 200. |
| Test generation | Supply correct expected values and expose at least one deliberately introduced defect. |
| Defect diagnosis | Identify the supported cause and cite the decisive evidence, including when the cause was unknown. |
| Code review | Identify defective lines in a short snippet or return an empty list for correct code. |
| Document analysis | Extract the requested fact and its source, accounting for corrections and missing information. |
| Instruction following | Apply rules for filtering, ordering, and handling retries, then return the required structure. |

I ran each scenario five times with matched seeds. The first round covered Qwen, Muse, and Gemma. The second covered Qwen again, alongside Lightning and Cascade. That gave me **1,800 responses across 60 distinct scenarios**. Repetition helped me assess consistency. It didn’t give me 1,800 independent examples of engineering work.

I matched prompts, seeds, the 32,768-token context window, and the 8,192-token output limit. Reasoning was enabled. Each model used its native sampling defaults, and the local builds differed in implementation and quantization. The results describe the configurations I ran.

## What the first pass showed

The strict grader checked both the answer and its required format. Median times include model loading. Each row represents 300 responses.

| Local model | Strict passes | Pass rate | Median time |
|---|---:|---:|---:|
| Muse Glimmer 1.5 30B | 295 | 98.3% | 7.94 s |
| NVIDIA Nemotron 3.5 Lightning | 275 | 91.7% | 7.34 s |
| Qwen4 35B A3B, first run | 173 | 57.7% | 1.58 s |
| Qwen4 35B A3B, repeat | 166 | 55.3% | 1.64 s |
| NVIDIA Nemotron Cascade-3 | 141 | 47.0% | 5.01 s |
| Google Gemma 4 31B | 126 | 42.0% | 5.22 s |

Even the Qwen repeat deserves a closer look. Of the 300 matched prompt and seed pairs, 30 passed only on the first run and 23 only on the second. A net difference of seven passes hid 53 changes in outcome.

For an automated workflow, I’d want to know whether those changes affected low-risk formatting or a decision someone would act on.

## Why a correct test failed my grader

One scenario asked for test cases for a pagination function. A page holds 25 records. The implementation used `x // 25`, which drops any partial page.

Gemma returned the following two input and expected-output pairs, including the Markdown formatting shown here.

~~~~text
```json
[[1, 1], [26, 2]]
```
~~~~

One record needs one page. Twenty-six records need two. The faulty implementation returns zero and one respectively. Both tests expose the defect.

My parser rejected the response before it checked either test. The prompt required a raw JSON array, and the first character was a backtick.

After inspecting the failures, I added a second scoring pass. It removed a single enclosing formatting wrapper and submitted the contents to the original grader. It made no field edits, type conversions, or guesses about the intended answer.

| Local model | Strict | After wrapper removal | Additional passes |
|---|---:|---:|---:|
| Muse Glimmer | 98.3% | 98.3% | 0 |
| Nemotron Lightning | 91.7% | 91.7% | 0 |
| Qwen4, first run | 57.7% | 89.3% | 95 |
| Qwen4, repeat | 55.3% | 88.0% | 98 |
| Nemotron Cascade-3 | 47.0% | 90.0% | 129 |
| Gemma 4 | 42.0% | 98.3% | 169 |

I kept both scores. If the receiving system requires raw JSON, Gemma failed that requirement 169 times on answers that otherwise passed. If I control the receiving system, I can decide whether to support that wrapper and still validate everything inside it.

I designed the second pass after seeing the failures. Before relying on it in production, I’d freeze the rule and test it on fresh examples, including malformed responses that must still be rejected.

## Then I found a problem in my answer key

All five of Muse’s failures came from one code review question.

Given a list of at least three IDs ordered oldest first, return the latest three, newest first. Which lines contain functional defects?

```python
recent = ids[:3]
return recent
```

My answer key expected `[1, 2]`. Muse returned `[1]` on all five runs.

I’d assumed the first line would select the last three IDs and the second would reverse them. Then I tested a one-line fix.

```python
recent = ids[:-4:-1]
return recent
```

It worked for every list length I checked, from 3 through 101. The second line could stay exactly as written.

The prompt asked Muse for line numbers only. I wrote and verified the fix. Muse’s answer was defensible, but I had no evidence it would have generated that implementation. I kept the original score and documented the ambiguity.

**My answer key had turned one implementation choice into a requirement.** That’s a test design defect I’d flag in a product team’s code review. It was sitting in my own evaluation harness.

## What happened on a real design review

I next gave Muse a proposed engineering design, 24 acceptance criteria, relevant source excerpts, and two anonymized reviews from commercial frontier models. Its job was to decide which findings the evidence supported.

Muse took 5 minutes and 27 seconds and recommended four amendments. One addressed a distinction that matters in automated quality assessments. If a scanner can’t read the configuration that determines whether a test runs, should it report that the test is absent?

Reporting “absent” sends an engineer looking for a missing test. Reporting “unknown” and naming the missing configuration tells the engineer what evidence to retrieve. The same scan can send someone down two very different paths.

The local adjudication used zero additional GitHub Copilot credits. The two earlier reviews were still inputs to that decision. I didn’t measure what a commercial model would have cost to perform the same adjudication, or whether the local review saved anyone time.

## The strongest argument against running locally

The tasks I can verify cheaply may also be the ones I spend the least on. Some are simple enough to solve with ordinary code. The difficult work may still need a frontier model and an experienced engineer.

If I add a local review, wait five minutes, check its output, and then escalate the same question anyway, I may have made the workflow slower and more expensive. Owning the hardware doesn’t eliminate operating costs or the time spent maintaining the evaluation harness.

That’s why I’d measure **cost per verified engineering outcome**.

For test generation, I’d count a result only when the test passes against the correct implementation, catches the target defect, and meets the team’s acceptance criteria. I’d include the cost of every failed attempt, retry, escalation, and minute of human review in the numerator. Only accepted results go in the denominator.

I’d compare local and commercial models on the same unseen engineering tasks, grouped by risk, with the acceptance rules fixed in advance. I’d give both workflows the same output handling. Otherwise, I might credit the local model for a parser improvement that would help either one.

## Where the business value starts

This experiment didn’t establish a dollar saving. It established that **169 rejected answers could pass the same substantive checks without another inference call**.

That gives me a concrete place to start. Before paying for a retry or escalating to a more expensive model, find out whether the failure is in the answer, the integration, or the test itself.

The business question I’d put to an engineering team is simple. **With the same budget and the same quality bar, how much more verified work can we deliver?**
