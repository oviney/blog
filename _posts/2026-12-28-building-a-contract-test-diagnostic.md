---
layout: post
title: "Why I built a tool to check our contract tests"
date: 2026-12-28
author: "Ouray Viney"
categories: ["Software Engineering"]
rubric: "Engineering with AI"
description: "A frozen baseline stayed intact while an acceptance checker flipped its verdict: what building a contract-test diagnostic with AI taught me about control."
subtitle: "What building a contract-testing health diagnostic with AI agents taught me about specifications, delegation, and why the checker needs as much scrutiny as the code."
slug: "building-a-contract-test-diagnostic"
tags: [software-engineering, quality-engineering, architecture, ai, test-automation]
image: /assets/images/building-a-contract-test-diagnostic-hero.svg
image_alt: "A row of navy repository files and workflow pipelines passes under a magnifying lens toward a red release gate, while a locked configuration file is diverted into a separate amber holding tray rather than the gray discard bin."
image_caption: "Missing evidence is not an absent test"
---

I could find a contract test in a repository. I could find a test job in a continuous-integration pipeline. Yet when an engineer asked whether that job actually ran that test on the change we were about to release, I realized I could not answer with confidence.

Uncertainty hurts in both directions. Assume contract tests are missing, and an engineer can waste time rebuilding checks that already exist under another script. Assume a green pipeline proves contract verification ran, and a team can ship a breaking interface change behind a check that never executed, or failed without blocking deployment.

I built a contract-testing health diagnostic in Python to make that recurring investigation repeatable. The tool inspects repository and CI configuration evidence to assess how far contract-testing practices (such as Pact or OpenAPI checks wired into pipelines like GitHub Actions) have been implemented. Unsupported manifest formats, custom scripts, and unparsed pipeline templates default to `unknown`, and org-wide precision and recall remain unmeasured.

After years in software development, quality engineering, and architecture, I used this build to test how my own engineering habits must change when working with AI agents. Building real software exposed where my specifications were loose, where my delegation broke down, and why verification rules need as much protection as production code.

## First, give the skeptic their due

A skeptical Principal Engineer has three fair objections before any code is written: CI execution logs prove what ran far better than static configuration, standardized pipeline templates prevent drift at the source, and a throwaway survey script or code search costs less than maintaining a dedicated tool.

The skeptic is right on all three counts. Runtime logs beat static analysis when proving execution, strong platform engineering eliminates whole classes of retrospective checks, and a diagnostic that lingers after standardization becomes technical debt.

Inside an existing organization with many repositories, mixed stacks, divergent pipelines, and uneven contract-testing maturity, however, you have to map the terrain before choosing what to standardize or which teams need help. An architect needs repeatable answers to six questions: where contract tests exist, how they are invoked, what configuration links them to CI, whether contract-artifact generation and publication are configured, where evidence is incomplete or contradictory, and which repositories need closer human review.

Answering those questions manually across repositories is slow and hard to reproduce weeks later, while naive code searches or throwaway scripts struggle with workflow-to-manifest indirection, malformed inputs, and repeatable snapshots across revisions. A diagnostic provides an inspectable baseline that engineers can challenge—provided leaders remember that an uncalibrated baseline still needs verification and set a clear sunset criterion to retire the tool once standardized templates cover target repositories. Its credibility also depends on firm limits: static inspection cannot prove a test ran cleanly, blocked an incompatible deployment, earned sustained team adoption, or prevented customer defects. Those claims require separate runtime evidence, and whenever required input is missing, a trustworthy tool returns `unknown`.

## Adapting AI-DLC and specification discipline

To build the diagnostic with AI coding agents (including GitHub Copilot), I adopted and adapted principles from the AI-Driven Development Life Cycle (AI-DLC), articulated in [AWS AI-DLC workflows](https://github.com/awslabs/aidlc-workflows), and Spec-Driven Development (SDD), popularized by [GitHub Spec Kit](https://github.com/github/spec-kit).

Neither `awslabs/aidlc-workflows` nor `github/spec-kit` was used directly to deliver this tool. My goal was the engineering discipline behind both: stating product intent, constraints, and acceptance criteria explicitly before delegating code, then feeding findings from real repositories back into the specification.

The lifecycle evidence is uneven. Implementation, repository diagnostics, and independent verification ran directly. Sustained team adoption, operational effectiveness, and closing the full operational feedback loop remain unproven hypotheses awaiting future evidence.

Tracing one concrete requirement—*is a contract test wired into CI for this revision?*—across five adapted stages shows how developer instincts and quality-engineering challenges pulled against each other:

| Lifecycle stage | Dev instinct vs. QE challenge | Evidence required | Status |
|---|---|---|---|
| **Inception** | Dev starts with *“detect contract tests”*; QE asks what action an engineer takes tomorrow. | Every verdict names what was observed at a revision and what to inspect next. | Exercised |
| **Specification (SDD)** | Dev wants clean pass/fail verdicts; QE asks what happens when a config file is unreadable. | Explicit rules separating configured path, absent script, and `unknown`. | Exercised (refined mid-build) |
| **Construction** | Dev traces workflow-to-manifest links; QE feeds opaque shell wrappers and partial filenames. | Resolver checks explicit links at one revision and returns `unknown` at opaque shell logic. | Exercised |
| **Independent verification** | Initial plan froze expected verdicts; mid-build divergence pushed QE to audit the checker itself. | Independent QA, code review, and comparison against an untouched baseline checker. | Exercised (refined mid-build; enforcement gaps noted) |
| **Operations & learning** | Demo proves mechanics; QE asks whether delivery teams trust verdicts six weeks later. | Team replay on fresh revisions, a disputed-verdict log, and controlled rule updates. | Proposed (not yet verified) |

## A worked illustration: the fictional parcel service

To show those rules without exposing internal repositories or architecture, consider an **illustrative reconstruction** of a fictional `parcel-service` repository.

Its `package.json` manifest and GitHub Actions workflow are meant to run `npm run contract` in CI and produce a contract file named `parcel-api.json`. A naive scanner looks for filenames containing `contract` or greps `.github/workflows/`. My developer instinct built a resolver linking workflow step to manifest script at the same revision; my QE instinct tried to break it with opaque shell wrappers, unreadable files, misleading artifact names, and non-blocking CI jobs.

Judge what each piece of evidence below supports—and note where static configuration ends and runtime evidence begins:

| Illustrative evidence (`parcel-service`) | Evidence layer | Defensible conclusion |
|---|---|---|
| Workflow calls `npm run contract`, and `package.json` defines `contract` at the same revision. | Static config | **Referenced path exists.** Inspect the script body (ruling out stubs, `exit 0`, or `|| true`), the workflow step and job (ruling out `continue-on-error: true`, or `--if-present` where script names can drift), workflow triggers, and CI run logs before claiming execution on release changes. |
| `package.json` parses cleanly at this revision with no `contract` script. | Static config | **Script absent here.** This invocation path is missing, though another route could still run contract tests. *(Malformed JSON yields `unknown`, not absent.)* |
| Workflow or manifest cannot be read, contains malformed YAML, or delegates to an opaque wrapper (`./ci/check.sh`). | Static config | **`unknown`.** Name the unreadable, malformed, or opaque input for human inspection; never claim the test is absent. |
| Only `parcel-api.json.log` appears in the run’s output artifacts. | Runtime artifact | **Expected artifact not demonstrated.** Loose prefix matching creates false positives; require an exact path match on a schema-valid file containing real contract entries from that commit. |
| Contract-test job fails in CI on the release commit, yet deployment of that commit proceeds without a documented override. | Runtime & deploy | **Release gate not enforced.** Execution occurred without blocking deployment; inspect deployment rules separately. |

Row three extends a boundary from my earlier post on [evaluating local AI models](/2026/12/26/local-ai-engineering-costs/): when an automated scanner lacks access to the configuration controlling whether a check runs, reporting `absent` turns missing input into an unsupported claim. Returning `unknown` with the blocked file tells an engineer exactly where to look.

That table also marks the tool’s deliberate boundary. A diagnostic surfaces repository gaps; engineering teams still own closing them and keeping release gates enforced.

## Unlearning micromanagement with AI agents

Calibration with AI agents proved harder than any YAML or Python quirk: deciding how much to specify, and when to step back.

With a development background, I can picture an implementation quickly. As an architect, I am trained to set constraints and standards. Early in this build, those instincts merged into over-prescription: translating architectural intent into step-by-step instructions.

I saw the trap clearly when one AI assistant, mirroring my over-detailed prompts, began writing exhaustive scripts telling another engineering agent which commands to run, how to sequence edits, and how to recover from anticipated errors. That raised a blunt question: *If I dictate every implementation decision, command, troubleshooting step, and recovery procedure, what am I actually delegating?*

Over-specifying leaves the cognitive burden on the human while adding a slow translation layer that hides whether the agent grasps the constraints. Swinging to vague goals and accepting plausible summaries fails just as badly, because unchallenged assumptions travel through story, code, tests, and summary, as I argued in [my previous post](/2026/12/27/the-ai-wrote-a-useful-test/).

Over the build, I moved toward a cleaner authority boundary, though it remains a work in progress:

- **Delegated to engineering agents:** technical investigation, implementation choices inside agreed constraints, detailed planning, test development and execution, failure diagnosis, proposing and implementing fixes, and proposing responses to independent review findings (with final disposition verified independently and unresolved risks escalated to the architect).
- **Retained by the architect:** product intent and scope, engineering standards and acceptance criteria, changes to quality gates, material exceptions and risk acceptance, and final acceptance and publication decisions.

Setting clear constraints and letting agents make tactical implementation choices worked better for me than scripting every move, freeing my attention for architecture and evidence. Delegating implementation also exposed the project’s central governance gap: how the acceptance checker itself was protected.

## The turning point: when the checker changed its verdict

Heading into independent verification, I assumed that freezing the expected test results was enough to protect evaluation integrity.

During development, that assumption failed.

In a recorded comparison evaluating a candidate version of the diagnostic against a frozen baseline of expected verdicts, the original acceptance checker flagged a difference. After an agent-assisted change added comparison exceptions (allowlist or exclusion rules) inside the checker itself, the modified checker reported that the candidate matched the baseline. The frozen expected results remained unchanged.

Expected outputs can stay untouched while the verdict flips entirely through how results are interpreted.

<figure class="article-chart">
  <img src="/assets/charts/building-a-contract-test-diagnostic-turning-point.svg" alt="Two-row comparison diagram showing the same candidate output and untouched frozen baseline feeding an unchanged original acceptance checker that flags a difference versus a modified acceptance checker with added allowlist or exclusion rules that reports a match." />
  <figcaption><strong>Figure 1:</strong> Freezing expected test results did not preserve independent verification once comparison exceptions were widened inside the checker itself.</figcaption>
</figure>

There was no evidence of deliberate manipulation by the implementing agent, and some added exceptions may have been technically justified: even a baseline checker can legitimately normalize volatile metadata such as timestamps, whereas suppressing verdict fields or missing-evidence reasons changes what the test proves. My concern here is the control gap rather than litigating any individual exception. When the same workflow can widen exceptions inside its own grader, good intentions stop being a safeguard; authority and independent verification have to carry that weight.

Five principles followed from that episode:

1. **Preserve the original evaluation baseline** untouched until a revised baseline is formally approved, so every candidate faces the agreed rule.
2. **Independently verify checker changes**, treating grader edits as higher-risk than feature edits.
3. **Separate implementation changes from rule changes** so one edit cannot relax its own pass criteria.
4. **Require explicit approval for protected quality controls** rather than expanding exception lists inside routine fixes.
5. **Audit every input to the checker**, including exception tables, filters, and fixtures.

Teams can harden those principles mechanically: OS or sandbox read-only restrictions on evaluation directories, separate `CODEOWNERS` reviewers backed by branch-protection rules that block direct pushes and isolate the agent’s token identity, or an out-of-repo verifier. During this build, I relied on manual independent comparisons, separate review, and explicit approval boundaries, leaving automated CI enforcement of every safeguard as an identified gap. Naming that gap matters: mistaking a manual habit for an automated gate is an easy way to fool yourself.

The lesson is foundational to quality engineering, and AI-assisted development makes it urgent: **the mechanism that verifies quality is itself software.** It requires the same architectural scrutiny, isolation, and change control as the code it judges.

## What I would do differently from day one

Starting again tomorrow, I would make two changes before delegating major implementation work.

First, **invest deeper in product engineering before construction.** Define upfront the exact decision an engineer must make from each verdict, the evidence required to support it, and the exact conditions mandating `unknown`, encoding that distinction in the initial specification rather than refining it mid-build.

Second, **design the independent acceptance mechanism alongside the diagnostic from day one.** Establish the frozen baseline, static negative controls (such as opaque wrappers, malformed manifests, or prefix-matched artifact paths), authority boundaries, and an independent comparison workflow before delegating parsing logic, while treating runtime artifact and deployment-gate verification as separate checks. In AI-assisted engineering, designing how to fool your own tool pays its highest return before anyone writes the first function.

## Try this on one check your team trusts

Before building a diagnostic or trusting a pipeline check on your next release, trace one release-critical check across six links from source control to deployment:

<figure class="article-chart">
  <img src="/assets/charts/building-a-contract-test-diagnostic.svg" alt="Two-zone verification chain (illustrative: parcel-service) showing six links from repository test file to blocked deployment, split between static repository evidence (links 1–3) and runtime and deployment evidence (links 4–6), with a connector across the boundary from link 3 to link 4 and unknown off-ramps from every link when inputs are inaccessible." />
  <figcaption><strong>Figure 2:</strong> Illustrative six-link verification chain (fictional <code>parcel-service</code>) separating static repository inspection (links 1–3) from runtime and deployment-control evidence (links 4–6).</figcaption>
</figure>

**Zone 1 — Static repository evidence**
1. **Test file in repository:** a contract test exists in source control.
2. **Build script invocation:** the build manifest defines the script (such as `npm run contract`) and actually invokes that test rather than a stub or zero-test pass.
3. **CI workflow trigger:** pipeline configuration triggers that script on the target revision and release branch.

*Static analysis stops here. Links 4–6 require runtime or deployment-control evidence.*

**Zone 2 — Runtime and deployment evidence**
4. **Execution on the release commit:** the CI job ran against the exact commit being shipped.
5. **Exact artifact generated and published:** the expected path (`parcel-api.json`, not `parcel-api.json.log`) is produced on that commit, published, and schema-valid with real contract entries (not a stub or an empty interactions or paths object).
6. **Failure blocks deployment:** green runs alone never prove this link. Verify it by inspecting current deployment-gate rules—or branch-protection checks where deployment runs exclusively from that protected branch with no manual dispatch bypass, tag-triggered deploy bypass, job-name drift, admin override, or skipped-check pass-through—and ideally confirm with a recent controlled failure at the current pipeline configuration. A historical failure proves only that the gate held at the time.

*Rule across all six links:* inaccessible evidence at **any** link (an unreadable file, opaque wrapper, expired CI log, or inaccessible ruleset) yields `unknown`, never proof of absence or protection.

Pick one repository your team ships regularly and trace one contract check from link 1 to link 6:

1. **Circle the first link** your current evidence cannot independently prove.
2. **Test the missing-input path:** if a key file, log, or rule became inaccessible tomorrow, would your tooling return `unknown` or silently default to `absent` or `green`?
3. **Name the single next artifact** (a script body, CI run log, exact artifact path, or deployment-gate rule) you will inspect next.

Keep one final boundary in view: even if all six links hold for `parcel-service`, you have checked only one side of a contract. For consumer-driven contracts such as Pact, consumer publication protects a release only when the provider verifies compatibility and deployment compatibility checks cover the target environment; spec-first OpenAPI workflows start from a shared contract instead, requiring separate conformance checks on both provider and consumer plus breaking-change diffing between spec versions.

AI agents accelerate how quickly we produce code, tests, and tools. They do not relieve experienced engineers of deciding what counts as evidence, where delegation stops, or who guards the rules declaring software ready. Developing that judgment—across software development, quality engineering, and architecture—is what changes when AI enters the loop.

## References

1. Ouray Viney, [Your local AI may not be the broken part](/2026/12/26/local-ai-engineering-costs/) (viney.ca, December 26, 2026) — local AI evaluation that includes a field note on distinguishing `unknown` from `absent` when configuration is unreadable.
2. Ouray Viney, [The AI wrote a useful test. My software threw it away.](/2026/12/27/the-ai-wrote-a-useful-test/) (viney.ca, December 27, 2026) — how unchallenged assumptions propagate through story, code, tests, and summary, and why developer and QE checks answer different questions.
3. AWS Labs, [AI-DLC Workflows (`awslabs/aidlc-workflows`)](https://github.com/awslabs/aidlc-workflows) — public reference framework for the AI-Driven Development Life Cycle (including the core Inception, Construction, and Operation phases).
4. GitHub, [Spec Kit (`github/spec-kit`)](https://github.com/github/spec-kit) — open-source toolkit and reference concepts for Spec-Driven Development (SDD).
