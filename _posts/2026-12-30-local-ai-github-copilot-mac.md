---
layout: post
title: "Running local models in GitHub Copilot was the easy part"
date: 2026-12-30
author: "Ouray Viney"
categories: ["Software Engineering"]
rubric: "Engineering with AI"
description: "A field report on wiring local Ollama models into GitHub Copilot CLI, desktop, and Projects—with a safe check, trace findings, and lessons learned."
subtitle: "Wiring Ollama models into GitHub Copilot moved local AI into browser selection and structured projects—and showed that configuring an agent is not verifying its execution."
slug: "local-ai-github-copilot-mac"
tags: [software-engineering, quality-engineering, ai, local-ai, developer-experience]
image: /assets/images/local-ai-github-copilot-mac-hero.svg
image_alt: "A laptop housing three stacked model engines feeds a Copilot workbench while a magnifying lens inspects the execution trail separating selection from execution."
image_caption: "Selecting a model is not proving it ran"
---

In a fresh GitHub Copilot desktop chat on my Mac—no repository open, no files attached, local Gemma (`gemma4:31b`) selected—I sent a one-line prompt:

> `No tools. Expected IDs A and C. Actual A and B. Reply with just the missing ID, a slash, and the unexpected ID.`

`C` is missing from the actual list and `B` is unexpected, so `C/B` is the exact right answer. Gemma returned `C/B`—and took **`127.1` seconds**. The execution trace logged **`51,652` input tokens**, **`90` reported output tokens**, and **`121.9` seconds** to the trace’s first-token event.

What had my Mac been doing for two minutes?

Ollama’s log answered part of it: the local runner was ready in about `7` seconds, hit a cache miss, and logged prompt-processing progress from `2,048` to `51,651` input tokens over **`112.3` seconds**. That covered most of the wait without explaining the full duration or why a one-line prompt carried 51,000+ input tokens—or proving whether context assembly, prefill speed, or the desktop client was responsible.

That episode shows what happens when local AI leaves a chat window for a real toolchain. In late December 2026, after [evaluating five local models on 60 synthetic tasks](/2026/12/26/local-ai-engineering-costs/) and [examining how evaluation rules hide defects](/2026/12/27/the-ai-wrote-a-useful-test/), I wired Ollama models into GitHub Copilot CLI, desktop, and Projects on my Mac to test whether they could handle tool-driven work alongside hosted models and inform cost per verified engineering outcome as a Principal Technology Architect.

Getting local models running worked. The assumption that broke hardest was treating agent configuration and execution verification as one task. They are two separate engineering problems.

## Test baseline and sanitised methods

I ran the Copilot clients and local model stack on my personal Mac, verified on December 26, 2026 (hosted Copilot Fusion inference ran remotely):

| Scope / Component | Recorded configuration or boundary |
|---|---|
| Workstation & OS | Apple M5 Max, 128 GB unified memory, macOS `26.7.3` |
| Local stack | Ollama `0.40.26` (`OLLAMA_CONTEXT_LENGTH=32768`{: style="overflow-wrap:anywhere;"}, `OLLAMA_MAX_LOADED_MODELS=2`{: style="overflow-wrap:anywhere;"}, `OLLAMA_NUM_PARALLEL=1`{: style="overflow-wrap:anywhere;"}); [Open WebUI](https://github.com/open-webui/open-webui) `0.14.3` |
| Copilot clients | GitHub Copilot CLI `1.0.130-6`; GitHub Copilot desktop `1.8.0` |
| Models exercised | `muse-glimmer-1.5:30b`{: style="overflow-wrap:anywhere;"} (19.3 GB, MLX `NVFP4`), `gemma4:31b` (19.4 GB, MLX), `qwen4:35b-a3b` (35.9 GB, MLX) |
| Tested CLI limits | `maxPromptTokens: 24576`{: style="overflow-wrap:anywhere;"}, `maxOutputTokens: 8192`{: style="overflow-wrap:anywhere;"} per entry |
| Scope & limits | Single supervised runs (`n = 1`) and one personal Project; no 32/64 GB, thermal, power, labour-hour, or ROI measurements |

This 128 GB Mac is a disclosure, not buying advice. These three models are a subset of the five in [my December 26 study](/2026/12/26/local-ai-engineering-costs/) (`74.6 GB` on disk), yet two runtime boundaries mattered more than disk size:

- **Residency was capped at two models.** On December 29, Ollama logged `loaded runners` rising from one (Muse) to two (Qwen); on December 26, CLI runners fluctuated between one and two with `MLX runner stopped` entries. With `OLLAMA_MAX_LOADED_MODELS=2`, these runs cannot show what 128 GB holds uncapped.
- **Context limits differed by surface—and harness overhead dominated a compacted Project window.** Ollama used a `32,768` default, CLI usage matched my `24,576` prompt cap, and desktop Gemma logged `51,652` input tokens beside a `128,000` client `maxPromptTokens` setting. Separately, a Project coordinator compacted `105,173` tokens to `72,933` (`32,240` removed), leaving `33,436` tool-definition and `20,846` system tokens versus `18,648` conversation tokens—nearly three-quarters harness overhead, with tool schemas larger than the chat. That split applies only to the Project trace (desktop Gemma logged no category split), yet it shows why pruning unused tools and MCPs matters locally. I neither assume one shared limit nor equate `121.9 s` (first-token trace event) to the first visible glyph or pure generation.

## A safe local verification check (current guidance)

Before trusting a local model with real work, run a small synthetic check following **current documentation** (distinct from my December 26 launcher):

1. **Confirm Ollama and installed tags:** Run `curl http://localhost:11434/api/tags` ([Ollama’s List models API](https://docs.ollama.com/api/tags)) to confirm Ollama responds and verify your exact tag.
2. **Select the local model (CLI or desktop app):**
   - **Copilot CLI:** Run `/model` and pick your discovered Ollama model under *Local and self-hosted* ([Adding LLM models to GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-llm-models)); no manual `providers.json` is needed, though CLI can default unknown models to `128,000` prompt tokens.
   - **GitHub Copilot app:** Open **Settings → Model providers → Add provider → Ollama**, save, then pick that model in a **fresh chat** with no repository or attachments ([Adding LLM models to the GitHub Copilot app](https://docs.github.com/en/copilot/how-tos/github-copilot-app/add-llm-models)).
3. **Note the time and send the prompt:** Record your local clock and send `No tools. Expected IDs A and C. Actual A and B. Reply with just the missing ID, a slash, and the unexpected ID.`
4. **Cross-check client and local server logs:** Expect `C/B`. Check the active model ([`/context`](https://docs.github.com/en/copilot/concepts/prompting-and-context/context-management) inspects current-session categories, not past requests), then check Ollama’s server log (`~/.ollama/logs/server.log` for the macOS app per [Ollama’s troubleshooting guide](https://docs.ollama.com/troubleshooting), or terminal output for custom `ollama serve`). In my December 26 desktop Gemma run, Ollama logged `POST "/v1/chat/completions"` HTTP `200` on `127.0.0.1` at `11:44:19` EST—matching the client’s `16:44:19Z` completion (`/v1/chat/completions` was observed in my test; current automatic discovery may differ).
{: style="overflow-wrap:anywhere;"}

**What this proves—and cannot prove:** Matching client events to a same-second local HTTP `200` builds practical confidence, yet those records reinforce each other rather than acting as independent proofs. HTTP `200` never proves which model answered, `C/B` never proves local execution, and local inference never proves full network isolation (auth, sync, updates, telemetry, or tools). Use synthetic data until you verify network boundaries.

### How my December 26 setup differed

My December 25 test notes record that my initial single-provider launcher worked on Muse but failed when adding Gemma in `/model`, with Copilot rejecting simultaneous legacy-provider and registry config. An isolated offline launcher—clearing `COPILOT_PROVIDER*` and `COPILOT_MODEL`, setting `COPILOT_OFFLINE=true`, private `COPILOT_HOME` (`umask 077`), `127.0.0.1` and `localhost` in `NO_PROXY`, `COPILOT_PROVIDERS_CONFIG` (`local-models.json`), and flags disabling sync, auto-updates, telemetry, and built-in MCPs—resolved it. Because multiple settings changed together, I treat this as a working recovery, not a confirmed GitHub bug. Current [`providers.json` docs](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#providersjson) note `providers.json` takes precedence over `COPILOT_PROVIDER_*`; using an explicit registry on CLI `1.0.130-6` does not establish how automatic discovery behaved there.
{: style="overflow-wrap:anywhere;"}

This JSON matches the saved `local-models.json` objects used with my launcher (against [Ollama’s OpenAI-compatible API](https://docs.ollama.com/api/openai-compatibility)). It was **not** tested standalone in a clean profile, and a manual registry is optional under current discovery:

```json
{
  "providers": [{ "name": "mac-local", "type": "openai", "baseUrl": "http://127.0.0.1:11434/v1" }],
  "models": [
    { "provider": "mac-local", "id": "muse-glimmer-1.5:30b", "maxPromptTokens": 24576, "maxOutputTokens": 8192 },
    { "provider": "mac-local", "id": "gemma4:31b", "maxPromptTokens": 24576, "maxOutputTokens": 8192 },
    { "provider": "mac-local", "id": "qwen4:35b-a3b", "maxPromptTokens": 24576, "maxOutputTokens": 8192 }
  ]
}
```

<figure class="article-chart">
  <a href="/assets/charts/local-ai-github-copilot-mac.svg">
    <img src="/assets/charts/local-ai-github-copilot-mac.svg" alt="Architecture diagram mapping local Ollama routes to Open WebUI, Copilot CLI, desktop Projects, and hosted Fusion sessions." />
  </a>
  <figcaption><strong>Figure 1:</strong> Local Ollama routes (<code>/api/chat</code> vs. <code>/v1/chat/completions</code>) and separate hosted Copilot sessions. <a href="/assets/charts/local-ai-github-copilot-mac.svg">Open full-size Figure 1 (SVG)</a>.</figcaption>
</figure>

**Figure 1 takeaway:** Open WebUI used `/api/chat`, CLI and desktop Gemma used `/v1/chat/completions` on `127.0.0.1`, and offline CLI stayed separate from hosted Fusion. All ten December 26 checks passed (environment, three WebUI cases, three CLI `/model` switches, two desktop checks with five picker tags plus Gemma, and cleanup).

One simple QA check worked well for multi-model switching inside one CLI session: start with the `C/B` prompt on Qwen4, switch via `/model` to Gemma with `No tools. Same format. Now expect K and M, actual K and Z.` (`M/Z`), then switch to Muse with `P` and `Y` versus `P` and `D` (`Y/D`). Because both follow-ups omit the formatting rule, `M/Z` and `Y/D` verify that session context survived the switch.

## Browser automation: verified outcome, imperfect protocol

Next, I tested a synthetic practice timetable where the earliest departure was full and two later ones were open; the task was to pick the earliest open departure and return its server-generated code.

In separate December 28 CLI sessions, hosted [GitHub Copilot Fusion](https://docs.github.com/en/copilot/concepts/models/copilot-fusion) (`40.0 s`) and local Muse Glimmer 1.5 30B (`99.5 s`) both picked the right departure and returned the server’s distinct code. Both times include setup and four manual approvals (`n = 1`, not a speed or reliability benchmark).

Trace inspection still revealed two caveats:

- **An extra skill loaded:** The prompt allowed only three types of browser action (`navigate`, `snapshot`, `click`) and stated: `No code, direct requests, other tools or other websites.` Muse ran four permitted browser actions across those three types (including two snapshots), yet also logged a separate agent-invoked `skill.invoked` event loading the `browser-use` skill before those actions. That does not establish a permission bypass, but a prompt constraint is not an enforced runtime allowlist.
- **Fusion UI-versus-trace discrepancy:** Contemporaneous test notes record requesting Fusion Standard while the CLI displayed `High` during processing. In the trace, `session.fusion_resolved` logged `standard` policy, `gpt-6.2-sol`, and `medium` reasoning effort, and `session.fusion_completed` also logged `medium` reasoning effort. Because [Fusion docs](https://docs.github.com/en/copilot/concepts/models/copilot-fusion) separate per-model reasoning effort from the Fusion effort level, the `High` UI label remains unexplained—with no claim that High executed or affected billing.

## What GitHub already provides—and where the workflow stalled

Before requesting new controls, current GitHub documentation already covers several pieces (without assuming every current feature ran on December 26–29 builds):

- **Current-session `/context` and CLI checkpoints:** [GitHub’s context management guide](https://docs.github.com/en/copilot/concepts/prompting-and-context/context-management) documents `/context` in CLI and app—splitting prompt, instruction, tool, message, free-space, and buffer categories—plus `/compact` and numbered `/session checkpoints`.
- **Project Overview and session inspection:** [Working with projects](https://docs.github.com/en/copilot/how-tos/github-copilot-app/working-with-projects) documents **Overview** (*Needs input*, *Open*, *Working*, *Done*), where clicking a session opens conversation, changes, plan, and steering.
- **CLI usage and telemetry:** Docs also cover [`/usage`](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference), `/config problems`, Fusion hover inspection, and local JSON-lines capture via [`COPILOT_OTEL_FILE_EXPORTER_PATH`](https://docs.github.com/en/copilot/reference/enterprise-administrators/opentelemetry-reference). My records do not show how much friction `/usage` or OpenTelemetry would have saved on CLI `1.0.130-6`; I would use both from day one next time.
{: style="overflow-wrap:anywhere;"}

My Project stalled on Autopilot with [Assisted permissions](https://docs.github.com/en/copilot/concepts/customizations/allowing-safe-commands) (LLM safety review with mode-dependent fallback, such as prompting in interactive sessions).

During a separate later pair of `view` attempts on the evaluation directory, both automatic reviews timed out **`45.0` seconds** after tool start (`90.0` seconds lost). Running unattended, `unattended_fallback` logged a denial result kind and `code: "denied"`—even though the error message stated the review did not complete, the action did not run, and it was not denied. That is an unattended timeout fallback, not a human refusal or unsafe ruling. What followed was an unexpected bright spot: **`22.3` seconds** after the second timeout, local Muse autonomously pivoted to a narrower `grep` search on the same directory. **`35.7` seconds** after tool start, `assisted_approval` approved it automatically (not manually), permission recovery resolved, and the worker resumed unattended. One run cannot prove narrower searches always clear Assisted permissions faster than directory reads, yet it shows both autonomous recovery and why clear timeout-versus-denial telemetry matters.

<figure class="article-chart">
  <a href="/assets/charts/local-ai-github-copilot-mac-evidence.svg">
    <img src="/assets/charts/local-ai-github-copilot-mac-evidence.svg" alt="Five-row diagnostic chart contrasting UI impressions against execution traces across five audited Copilot episodes." />
  </a>
  <figcaption><strong>Figure 2:</strong> Five episodes where execution traces changed what the surface interface implied. <a href="/assets/charts/local-ai-github-copilot-mac-evidence.svg">Open full-size Figure 2 (SVG)</a>.</figcaption>
</figure>

**Figure 2 takeaway:** Comparing surface impressions with traces clarified five episodes: 51,652 input tokens behind a two-minute `C/B` reply, an unexplained `High` Fusion label over a `standard`/`medium` trace, an agent-invoked `browser-use` skill before four browser actions, shared four-option worker briefs, and unattended permission timeouts logging `code: "denied"` before automatic `assisted_approval`.

Two focused improvements would close the remaining gap beyond `/context`, `/session checkpoints`, and Project Overview:

1. **Historical, per-request context breakdown:** Show what filled a *specific past request* (like the `51,652`-token `C/B` turn) or changed across a `105,173`→`72,933` compaction without mining raw traces.
2. **Actionable permission outcomes and opt-in brief comparison:** Surface execution metadata by default—showing review timeouts, non-execution, how unattended fallback differs from policy or human denial, wait times, and automatic `assisted_approval` recovery—and give authorised engineers opt-in side-by-side access to redacted coordinator-to-worker briefs.

## The real payoff: a Copilot Project that talked me out of building software

The payoff came from a personal [GitHub Copilot Project](https://docs.github.com/en/copilot/how-tos/github-copilot-app/working-with-projects) applying AI-DLC and specification discipline (as in [my contract-test diagnostic build](/2026/12/28/building-a-contract-test-diagnostic/)) to one question: *should I build a dynamic local model router that picks a model per engineering task?*

The coordinator started on Copilot Fusion—logging two hosted `gpt-6.2-sol` calls—before I switched it to local Muse Glimmer 1.5 30B. That surfaced a practical operational rule: if local routing or privacy boundaries matter for a Project, verify and pin the coordinator’s model before sending the initial brief rather than assuming a local setup stays local from turn one. Once on local Muse, the coordinator assigned two local workers with distinct roles: Muse as the Product Engineering lead and Qwen4 35B-A3B as the independent challenger.

In the December 29 router-assessment pass, **both models challenged building a dynamic router** on the available evidence, while favouring different simpler designs:

- **Muse** recommended **eligibility and exclusion rules** with a fixed pinned default and explicit human override.
- **Qwen** preferred a **static task-class table** with a pinned default and manual override.

Construction stayed on hold. In a separate later Capability Discovery design-revision pass that day, seven Muse and three Qwen calls matched local Ollama `/v1/chat/completions` `200` responses by timestamp and endpoint between intake and first handoff—an interval-scoped correlation, not a whole-session total or proof of exclusive routing.

Then I read the coordinator’s router-assessment briefs—the week’s sharpest lesson. Though differently worded, both handed their worker the **same four alternatives** (fixed default with override, static task-class table, eligibility/exclusion list, and dynamic router) plus an earlier benchmark cue. Without an unprimed baseline, I cannot measure whether framing shifted either verdict—but **shared alternatives test comparison, not independent discovery**.

Next time, I will split the protocol:

1. **Unprimed discovery first:** Give each worker only the problem statement, constraints, and evidence—withholding candidate architectures and benchmark rankings.
2. **Lock independent proposals** before any coordinator synthesises a shortlist.
3. **Structured comparison second:** Only then score the combined options against explicit falsification criteria.

## The decision—and how I will run the next one

My decision: **defer the dynamic router and keep construction on hold.** I have **not** proven cost savings, production-repo reliability, or a universal replacement for frontier models—hardware, upkeep, prefill waits, supervision, verification, and stalled retries all enter cost per verified engineering outcome. Still, it paid off in practical judgement: I will use local models in Copilot for bounded investigations, specification reviews, and tightly scoped synthetic automation, keeping frontier models for ambiguous, multi-file, or time-sensitive work.

GitHub Copilot deserves real credit for making hybrid local-and-hosted engineering practical in one environment. The biggest shift in my practice is how I supervise agents: instead of micromanaging every tool click once a safe scope is set, I focus human judgement on two leverage points—pinning the model and writing an unprimed brief upfront, then auditing traces and local logs afterward rather than assuming configuration equals execution.

## References

1. Ouray Viney, [Your local AI may not be the broken part](/2026/12/26/local-ai-engineering-costs/) (viney.ca, December 26, 2026).
2. Ouray Viney, [The AI wrote a useful test. My software threw it away.](/2026/12/27/the-ai-wrote-a-useful-test/) (viney.ca, December 27, 2026).
3. Ouray Viney, [Why I built a tool to check our contract tests](/2026/12/28/building-a-contract-test-diagnostic/) (viney.ca, December 28, 2026).
4. Ollama Docs, [List models (`GET /api/tags`)](https://docs.ollama.com/api/tags).
5. Ollama Docs, [Troubleshooting (`server.log`)](https://docs.ollama.com/troubleshooting).
6. Ollama Docs, [OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility).
7. GitHub Docs, [Adding LLM models to GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-llm-models).
8. GitHub Docs, [Adding LLM models to the GitHub Copilot app](https://docs.github.com/en/copilot/how-tos/github-copilot-app/add-llm-models).
9. GitHub Docs, [Copilot CLI configuration directory (`providers.json`)](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#providersjson).
10. GitHub Docs, [Managing context for GitHub Copilot](https://docs.github.com/en/copilot/concepts/prompting-and-context/context-management).
11. GitHub Docs, [Working with projects in the GitHub Copilot app](https://docs.github.com/en/copilot/how-tos/github-copilot-app/working-with-projects).
12. GitHub Docs, [About GitHub Copilot Fusion](https://docs.github.com/en/copilot/concepts/models/copilot-fusion).
13. GitHub Docs, [Allowing safe commands to run without manual approval](https://docs.github.com/en/copilot/concepts/customizations/allowing-safe-commands).
14. GitHub Docs, [GitHub Copilot CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference).
15. GitHub Docs, [OpenTelemetry reference](https://docs.github.com/en/copilot/reference/enterprise-administrators/opentelemetry-reference).
16. Open WebUI, [open-webui/open-webui](https://github.com/open-webui/open-webui).
