---
layout: post
title: "The Hidden Cost of Flaky Tests"
date: 2026-07-24
last_modified_at: 2026-12-06
author: Ouray Viney
categories: ["Quality Engineering", "Test Automation", "Software Engineering"]
description: "Flaky tests consume engineering time and make failures harder to trust. What published case studies can and cannot tell us."
image: /assets/images/green-light-red-ledger-flaky-tests-are-engineering-s-costliest-invisible-tax-hero.svg
image_alt: "An engineer raises a triumphant fist while pressing a green tick button, as a severed pipeline pours red coins into a floor drain behind them"
image_caption: "The build is green; the budget drains"
tags: [flaky-tests, continuous-integration, test-automation, developer-productivity]
subtitle: "What a green build hides: the payroll cost of tests that lie"
---

When a CI failure is dismissed as “probably flaky”, a genuine regression can go unnoticed. Flaky tests also waste engineering time and weaken trust in feedback. Retries can reduce disruption, but teams still need to investigate recurring failures and fix their causes.

## The Payroll Cost of Phantom Failures

Flaky tests consume engineering time when teams investigate failures that are difficult to reproduce. Their costs include delayed feedback, repeated runs and reduced confidence in the pipeline. Measure those effects in the repository where they occur.

## A Signal-to-Noise Catastrophe

In a [2016 account](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html), Google reported that about 84% of observed transitions from passing to failing involved a flaky test. That observation concerns the transitions and infrastructure Google studied at the time; it is not the probability that any red build at another organisation is a false alarm. Flaky failures can erode trust in a test suite, but teams need their own data to establish the size and cause of the problem. A failing test can also expose a genuine regression, so investigation remains necessary.

## The Arithmetic of Investigation

Automatic retries can reduce disruption, but they can also conceal instability. Record retry outcomes and investigate recurring failures; a passing retry does not prove that the original failure was harmless.

## Asynchronous Roots, Concentrated Fixes

Flaky failures may share an underlying cause, such as an unstable dependency or shared environment. Group related failures during investigation and confirm the cause before applying a fix.

For the broader maintenance cost, see [Test Automation’s Dirty Secret](/2026/04/05/the-hidden-technical-debt-of-test-automation/).

## References

1. Google Testing Blog, [Flaky Tests at Google and How We Mitigate Them](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html), 2016.

## Correction

**Correction (December 6th 2026):** This article has been substantially revised since it was published on July 24th 2026. The original version contained errors of fact and attribution serious enough that most of its argument had to be withdrawn rather than amended.

The original credited one cited paper to an author of a different paper, and gave another a title that does not exist. It stated the cost of an automatic test rerun in dollars where the source gives cents, an error of a hundredfold, and carried the resulting ratio through the argument. It attributed a root-cause statistic to a study that reports no such finding and in fact disputes it. It hardened Google's "involve a flaky test" into "caused by", and Atlassian's "as much as 21%, in the past" into a flat present-tense claim. It included a chart whose "genuine defect" shares appear in no source, having been produced by subtracting the flaky-test share from 100, and that chart has been removed.

The original also argued that automatic retries are "an anaesthetic, not a cure" while citing a paper whose authors drew the opposite conclusion from the same evidence, and shifted their own effort towards automatic reruns because of it.

Every claim that could not be verified against a primary source has been removed. The article is correspondingly shorter and its title has changed; the web address is unchanged. We regret the errors.
