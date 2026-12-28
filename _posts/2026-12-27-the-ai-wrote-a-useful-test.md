---
layout: post
title: "The AI wrote a useful test. My software threw it away."
date: 2026-12-27
author: "Ouray Viney"
categories: ["Quality Engineering"]
rubric: "Engineering with AI"
description: "When a pagination bug hides the 26th customer, strict format checks can reject useful AI tests—and green pipelines can mask the wrong check."
subtitle: "What a hidden 26th customer taught me about testing AI tools, catching bad assumptions before code is written and pricing verified work."
slug: "the-ai-wrote-a-useful-test"
tags: [quality-engineering, software-engineering, ai, test-automation, engineering-leadership]
image: /assets/images/the-ai-wrote-a-useful-test-hero.svg
image_alt: "A panel with a top check badge and a bottom single-page indicator displays 25 navy customer request cards, separated by a red dashed truncation line from a dashed second page containing the lone red 26th request card with a navy stripe and alert badge, plus nine empty placeholder slots."
image_caption: "Page 1 of 1 hides the 26th record"
---

Imagine you’re looking through a list of 26 outstanding customer requests. The screen shows 25 at a time. At the bottom, it says “Page 1 of 1.”

You work through the list and go home. One customer is still waiting.

I used a simpler version of that problem in an experiment. I deliberately put a bug in a piece of code that calculated how many pages to display. It counted full pages and ignored the last page if it was only partly filled.

I asked a local AI model to come up with tests that would expose the bug.

It gave me two useful ones for that bug. One record needs one page. Twenty-six records need two. My broken code would give you zero and one.

My evaluation software marked the answer as a failure.

**If you were paying for every attempt, what would you do next?**

## I had two different questions hiding behind one score

The AI had put a few extra characters around the answer to make it display neatly on screen. My software expected the data on its own. It stopped reading at the first character.

Was the answer in the format I asked for? No.

Would those tests have caught the bug? Yes.

That distinction changes the next move. If I wanted to feed the answer straight into another system without changing the parser, I had a real integration problem to fix. If I wanted to know whether the model could design a useful test, I almost drew the wrong conclusion.

I saw how steep that penalty was when I looked across 300 saved responses from Google’s Gemma 4 31B (60 short synthetic engineering tasks repeated five times). My software had accepted 126 (42.0%) and rejected 174 (58.0%). When an entire trimmed reply was enclosed in one outer triple-backtick code fence (with no label, or a lowercase `json`, `python` or `py` label), I removed that wrapper and ran the exact same checks again. This time, 295 passed (98.3%).

That’s 169 more passes without asking the AI another question. All five remaining misses (1.7%) came from a single task where my own answer key turned out to be ambiguous.

Two setup choices in that experiment invited the wrapper: I had turned off the tool’s built-in structured-output constraint, and those prompts asked for raw data without explicitly forbidding Markdown. On the two different task types where I did forbid Markdown, none of the models added a wrapper across 600 runs (five models, with one repeated as a control for six rounds total)—though I did not rerun the other four task types with that ban, so prompt wording alone isn’t proven to explain the gap.

I also wrote that cleanup pass after inspecting the failures, so I would not ship it to production without freezing the rule—or testing structured outputs to verify they don’t hurt answer quality—and validating it against fresh, malformed replies.

![Horizontal stacked bar chart comparing Google Gemma 4 31B across 300 responses: under the strict check, 126 responses (42.0%) passed and 174 (58.0%) were rejected; after removing one outer formatting wrapper without rerunning the model, 169 rejected responses became passes for 295 total passes (98.3%), leaving 5 misses (1.7%) on one ambiguous answer key.](/assets/charts/the-ai-wrote-a-useful-test.svg)

There’s a temptation to celebrate the higher score. I’m more interested in the decision I might have made with the lower one. I could have ruled out a model or paid to try a more expensive one before I understood why the answers were being rejected.

Now turn that around. What if my software had accepted a bad test?

## Where I’d change the way we build software

Too many teams wait until the code is built to define what “working” means.

We can carry that habit straight into AI-assisted development. We ask AI to write the story, generate the code, produce the tests and summarize the results. Even if we speed up every step, the same assumption can travel through all four unchallenged.

Take that list of customer requests. Imagine the story says, “Display 25 requests per page.” A developer could build it, a test could confirm that 25 rows appear and a manager could see a green check mark.

The 26th customer could still be waiting.

I’d bring AI into the conversation while the team is deciding what to build. Here’s a question you can try on a real piece of work.

> How could we meet every acceptance criterion in this story and still let the customer down? Give me one example, then tell me what we’d need to check to catch it.

The team decides whether the risk is real. For our example, I’d want us to agree that someone paging through a fixed list of 26 requests sees all 26, each exactly once.

That changes what we build, what we test and what we can confidently say about the result.

## What would convince you the problem was fixed?

A developer can check the page calculation in isolation. Try 1, 24, 25, 26, 50 and 51 requests (and agree upfront on whether zero requests means zero pages or one empty page). For 1, 24 and 25, the answer should be one page; for 26 and 50, two; for 51, three.

A quality engineer might ask a question that takes us a step further. What if the second page opens, but an unstable sort order without a unique tie-breaker makes it repeat a request we already saw on page one?

Now the page count is right. Even the total number of rows across both pages is right. The 26th request is still missing.

A test with tied sort keys alone can still pass by accident on a small, freshly loaded database or a stable in-memory sort. Check that the query specifies a unique tie-breaker (such as the request ID), or force row order to shift between page fetches, then confirm every request ID we put into the system comes back across both pages—none missing, none duplicated and no extras. (An off-by-one offset fails differently—for instance, repeating row 25 for 27 rows in total—and the same ID check catches it.) We also need to verify that the person using the screen can actually reach the second page.

Each check answers a different question. That matters when something fails. The team has a much better idea where to start looking.

It also gives the engineering manager a better question to ask at the demo.

**“Can you show me how we’d know if one customer’s request disappeared?”**

## What should we be paying for?

Suppose a team tells me AI cut the time to write a test from 30 minutes to five.

I’d want to know what happened to the other 25 minutes.

If the engineer spent them correcting the answer, getting it into the right format and finding out why the check rejected the output, we’ve moved the work around. If the engineer used them to uncover the duplicate request on page two, we may have bought something more valuable than a time saving.

Those are hypothetical examples. My experiment measured how five local models performed across 60 short synthetic engineering scenarios (1,800 responses in total, with one model repeated as a control). It didn’t measure time or cost savings on a delivery team.

For a senior manager looking across several teams, I’d pick one task of similar difficulty and risk that they have in common and agree on what counts as finished. For a generated test, I’d want evidence that it catches the defect, passes after the fix and runs automatically and reliably when the relevant code changes.

For a VP deciding whether to expand the investment, I’d run a like-for-like pilot comparing the cost of getting that result with and without AI (or comparing local against commercial AI) on work of similar difficulty and risk—without pooling trivial checks and high-risk defects in the same bucket. Include tools, compute or amortized hardware; failed attempts, retries and escalations; the loaded cost of people’s time spent reviewing and correcting the work; and the ongoing cost of maintaining the evaluation harness and keeping the checks running.

Divide that total cost by the number of results that meet the agreed standard. That’s what I mean by **cost per verified engineering outcome**. In this example, the outcome is a working check that warns the team if the defect comes back. Counting how many tests we generated tells us very little about that.

## Try it at your next backlog discussion

Pick one story your team is about to start. Ask how every acceptance criterion could pass while a customer still loses out. Let AI offer an example. Have the team challenge it.

If the example holds up, agree on the smallest check that would expose the problem. At the demo, show what happens when that check encounters the defect—using the pre-fix failure or a deliberate fault.

You can try this with the tools and meetings you already have.

I started out trying to decide which AI model was worth using. The question I’d take back to a delivery team is much simpler.

**Who’s our 26th customer, and how would we know we missed them?**

---

*For the full experiment—including the results across 1,800 responses, the ambiguous answer key and the limits of the cost comparison—read [Your local AI may not be the broken part](/2026/12/26/local-ai-engineering-costs/).*
