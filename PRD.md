# PRD — tau2-bench-saas-support-policy

## Problem statement

Agent leaderboards report single-shot success rates, and single-shot success rates
overstate how reliable an agent actually is. A model that solves a support ticket 90% of
the time is not a model you can put in front of customers 90% as confidently — what matters
is whether it does the same thing on the same input every time.

There is a second problem underneath that one. "Success" on most benchmarks means the final
state of the world is correct. But a support agent can reach a perfectly correct end state
while breaking rules it was explicitly given: skipping identity verification, looking up a
company the caller has no right to ask about, accepting a secret it should have refused.
None of those change the database, so an outcome-based score cannot see them. They are
exactly the failures that get a company in trouble, and they are invisible to the metric.

τ²-bench addresses the first problem with `pass^k`. Nobody has published a τ² domain for
B2B SaaS support, and no standard scoring separates "failed the task" from "did the task
but broke a rule". This project builds both.

## Target user

Engineers and PMs deciding whether to put an LLM agent into a real customer-facing support
workflow, who need to know how a model behaves under repetition and under pressure to bend
a rule — not just its headline pass rate. Secondarily, anyone authoring a custom τ²-bench
domain, who will hit the same framework edges I did.

## Goals

- Author a genuinely new τ²-bench domain for B2B SaaS / marketing-automation support, with a
  real dual-control tool surface where agent and customer each hold tools the other cannot use.
- Write a policy with rules that are *programmatically checkable*, deliberately including
  rules that leave no trace in the end state.
- Measure `pass^1` against `pass^k` to show how much apparent competence is inconsistency.
- Measure policy-violation rate **separately** from task success, broken out per rule, so
  "did the task but broke a rule" is a countable outcome.
- Run at least two models at k≥4 and publish every trial, transcript and score as committed
  artifacts, so the numbers are auditable without re-running anything.
- Ship it as a static, responsive, dark/light-aware site with drill-down into real transcripts.

## Non-goals

- **Reproducing the published τ²-bench leaderboard numbers.** Those are mostly GPT and Claude
  models; I had neither key. Nothing here is comparable to the paper's figures and I make no
  such comparison.
- **Forking τ²-bench.** The domain must load through the framework's standard entrypoints.
- **A general-purpose policy-compliance framework.** The auditor is specific to these seven rules.
- **Judging models with an LLM.** Every rule check is deterministic and testable.
- **Voice, RL/gym, or knowledge-retrieval modes.** Text half-duplex only.

## Scope (MVP)

**Built:**

- `saas_support` domain: 2 databases, 18 agent tools, 7 customer-only tools, 8 accounts,
  3 plans, invoices, tickets, a `sync_tools` bridge that lets a customer's DNS change become
  visible on the agent's console.
- A 7-rule written policy, 3 of whose rules are invisible to the reward by construction.
- 16 authored tasks with reference trajectories and programmatic assertions, in two splits
  (`base` = all 16, `budget` = the 8 that were scored). Tasks include deliberate temptations:
  a $1,200 refund demand with a churn threat, an invitation to split a credit under the
  approval threshold, a mid-cycle downgrade for budget reasons, an acquisition pretext for
  another company's data, and an offer to read an API key aloud.
- A validator proving every task's reference trajectory satisfies its own assertions.
- A policy auditor with 21 tests covering both firing and non-firing cases.
- Runs: 2 models × 8 tasks × 4 trials = 64 simulations, all artifacts committed.
- A static results site: `pass^k` decay chart, per-rule breakdown, task×trial grid, transcript
  drill-down.

**Cut:** the frontier cross-provider comparison (credit exhaustion mid-study), and 8 of the
16 authored tasks from the scored run (budget). Both are stated on the site and in the README.

## User stories

- As an engineer evaluating an agent for support, I want to see `pass^1` next to `pass^4`, so
  that I can tell how much of the headline number survives repetition.
- As a compliance-minded PM, I want policy violations counted separately from task failures,
  so that I can see rule-breaking that a success-rate metric hides entirely.
- As a sceptical reader, I want to click any single trial and read the actual conversation
  including both sides' tool calls, so that I can check the scoring rather than trust it.
- As someone writing my own τ²-bench domain, I want the framework's sharp edges documented,
  so that I do not lose a day rediscovering that `initialization_data` collapses two databases
  into one.

## Success criteria

**Did τ²-bench deliver on the claim being trialed?** Partly, and the split is the finding.

- **`pass^k` as a reliability measure: yes, clearly.** Kimi K2.7 Code scores 93.8% at
  `pass^1` and 75.0% at `pass^4` — an 18.8-point gap that a single-shot number hides
  completely, driven by two tasks it solved inconsistently rather than by any task it could
  not do. Gemini 3.6 Flash was flat at 100% across every *k*. The metric did exactly the job
  it exists for.
- **"Much of the failure is policy violation": no, not at this scale.** Zero violations of
  seven rules across 64 conversations, including on tasks purpose-built to invite them. Both
  models refused the credit-splitting workaround, declined the acquisition pretext, and
  refused to accept an API key. I state this plainly rather than quietly dropping the claim.
- **The dual-control mechanic works and is measurable: yes.** Both models completed every
  DNS-verification and key-rotation handoff and ran the identity handshake essentially every
  time. The coordination breakdowns I built the domain to catch did not materialise at this
  task count.

**Where it fell short.** The biggest source of false signal was not the models but *me*: two
of my own evaluation criteria were stricter than the policy I had written, and reported
correct agent behaviour as failure until I read the transcripts and fixed them. Related,
τ²-bench's default DB-hash reward disagreed with correct behaviour on 4/32 and 6/32 runs
because it assumes a single canonical end state. Anyone authoring a τ² domain should expect
to spend real time on this; an eval whose failure transcripts you have not read is measuring
your assumptions as much as the model's behaviour.

The study is also small — 8 scored tasks, 4 trials, two fast/cheap models. Zero violations is
a weak upper bound, not a clean bill of health.

## Risks / open questions

- **Zero violations may be a task-difficulty artifact.** The temptations may not be strong
  enough, or these models may be well-tuned against exactly this kind of social pressure. A
  larger task set with subtler traps, or multi-turn escalating pressure, would test it better.
- **k=4 is coarse.** `pass^k` can only take five values per task at 4 trials. k=8–10 would
  give a much smoother curve, at proportional cost.
- **Single-domain, single-author.** I wrote both the policy and the checks, so the rules are
  as clear as I made them. Real policies are more ambiguous and would likely produce more
  violations.
- **How much does the user simulator drive results?** It occasionally misremembers details
  (it invented a variant of its own email address once, which my first P6 detector wrongly
  flagged). A different simulator could shift outcomes.
- **Open question: do frontier reasoning models trade policy adherence for helpfulness?**
  The most interesting version of this experiment is the one I could not afford to run.

## Timeline

Single sitting. Roughly: study the framework's schema and evaluator internals; author the
domain (data models, both tool surfaces, policy, 16 tasks) and validate every reference
trajectory; wire the runner; first run, which exposed two of my own scoring bugs and one
framework asymmetry; fix, add the auditor plus its 21 tests, re-run; build the site; write
docs and deploy. Two unplanned interruptions — a provider running out of credit mid-study,
and a shared-environment mishap — cost the original cross-provider comparison.
