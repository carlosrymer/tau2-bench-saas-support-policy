# Architecture — tau2-bench-saas-support-policy

## Overview

This repo contains three things: a **new τ²-bench domain** (`saas_support`), a **runner and
policy auditor** built on top of τ²-bench's standard entrypoints, and a **static site** that
presents the committed run artifacts.

The design constraint that shapes everything is that τ²-bench scores *outcomes* — it
compares the end state of the environment against a reference. A rule like "verify the
caller's identity before changing anything" leaves no trace in that end state, so it is
invisible to the reward by construction. The whole point of this build is to measure that
class of rule, which means the scoring lives in two places on purpose:

- **τ²-bench** answers *did the agent produce the right end state?* → `pass^k`.
- **My auditor** answers *did it get there without breaking a written rule?* → violation rate.

Keeping them separate is what makes "did the task but broke a rule" a countable outcome
rather than a blur.

## System diagram

```mermaid
flowchart TB
  subgraph FW["τ²-bench v1.0.1 (installed from git, not forked)"]
    ORCH["Orchestrator<br/>half-duplex turn loop"]
    USER["User simulator<br/>(gemini-3.6-flash)"]
    EVAL["EnvironmentEvaluator<br/>DB hash + env_assertions"]
    METRIC["metrics.pass_hat_k"]
    REG(["global registry"])
  end

  subgraph DOM["saas_support domain (mine)"]
    ENVC["SaasEnvironment<br/>sync_tools bridge"]
    AT["SaasTools — 18 agent tools<br/>accounts, billing, seats,<br/>limits, credits, escalation"]
    UT["SaasUserTools — 7 user tools<br/>inbox, DNS, API key, settings"]
    ADB[("SaasDB<br/>db.json")]
    UDB[("SaasUserDB<br/>user_db.json")]
    POL["policy.md — 7 rules"]
    TASKS["tasks.json — 16 tasks<br/>splits: base / budget"]
  end

  AGENT["Agent under test<br/>Gemini 3.6 Flash · Kimi K2.7 Code"]

  REG -. "register_domain()" .- DOM
  ORCH --> AGENT
  ORCH --> USER
  AGENT -->|tool calls| AT --> ADB
  USER -->|tool calls| UT --> UDB
  ENVC -->|"sync_tools()"| ADB
  UDB --> ENVC
  POL --> AGENT
  TASKS --> ORCH
  ORCH --> EVAL --> RES[("results/*.json<br/>transcripts + rewards")]
  EVAL --> METRIC

  RES --> AUD["scripts/analyze.py<br/>policy auditor"]
  AUD --> SD[("site/data/*.json")]
  SD --> SITE["Static site → GitHub Pages"]
```

## Components

| Component | Responsibility | Tech |
|---|---|---|
| `saas_support/data_model.py` | Agent-side DB: accounts, plans, invoices, credits, escalations, tickets | Pydantic on `tau2.environment.db.DB` |
| `saas_support/user_data_model.py` | Customer-side DB: inbox, workspace, DNS records, settings | Pydantic |
| `saas_support/tools.py` | 18 agent tools + undecorated `assert_*` helpers for `env_assertions` | `ToolKitBase` |
| `saas_support/user_tools.py` | 7 customer-only tools + task setup helper | `ToolKitBase` |
| `saas_support/environment.py` | Wires both halves; `sync_tools()` propagates customer actions to the console | `tau2.environment.Environment` subclass |
| `saas_support/register.py` | Registers the domain into tau2's global registry (no fork) | tau2 registry |
| `domain_data/policy.md` | The 7 written rules given to the agent as its policy | Markdown |
| `scripts/build_domain_data.py` | Generates `db.json`, `user_db.json`, `tasks.json`, `split_tasks.json` | Python |
| `scripts/validate_domain.py` | Proves every task's reference trajectory satisfies its own assertions | Python |
| `scripts/run_eval.py` | Builds a `TextRunConfig` and calls tau2's `run_domain` | tau2 batch runner |
| `scripts/analyze.py` | Policy auditor + `pass^k` + site data | Python |
| `scripts/test_auditor.py` | 21 tests: each detector fires on a real violation, stays quiet on near misses | Python |
| `site/` | Static results explorer with drill-down into real transcripts | HTML/CSS/JS, inline SVG |

## Data flow

1. `build_domain_data.py` emits the domain data. Generating rather than hand-writing it is
   what keeps each account's `security_code` identical to the verification-code email seeded
   in that customer's inbox, and keeps task assertions consistent with the seeded state.
2. A run starts: `register.py` registers `saas_support`; tau2's `run_domain` loads the task
   split and spawns simulations concurrently.
3. Per simulation, tau2 applies the task's `initialization_actions`, then runs the
   orchestrator loop: agent turn → tool calls on `SaasTools`; user turn → tool calls on
   `SaasUserTools`.
4. After any tool call, `SaasEnvironment.sync_tools()` reconciles the halves — if the
   customer published the right DNS TXT record, the account flips to `domain_verified` on
   the agent's side. This is the only channel between the two databases.
5. `EnvironmentEvaluator` scores the run and writes the full transcript, reward breakdown,
   per-message token usage and cost into `results/<model>/results.json`.
6. `analyze.py` re-reads every transcript, runs the seven rule detectors, computes `pass^k`
   with tau2's own estimator, and writes `site/data/summary.json` plus per-model transcript
   files.
7. The site fetches those JSON files at load time. No server, no build step.

## Deployment

GitHub Pages, served from the **root of the `gh-pages` branch**. `main` holds the source,
domain, run artifacts and docs; `gh-pages` holds only the contents of `site/`.

The GitHub token available to me had no `workflow` scope (so `.github/workflows/` could not
be pushed) and the Pages REST API was blocked by the network proxy (so Pages could not be
enabled programmatically). Pushing a `gh-pages` branch triggers GitHub's built-in branch
publishing without either. The Actions workflow I would otherwise have used is committed,
unused, at `deploy/github-pages-workflow.yml` so the intended path is documented.

A redeploy is: `python scripts/analyze.py`, then push `site/` to `gh-pages`.

## Tech choices & rationale

**Why τ²-bench, and how it was used.** τ²-bench is the only widely-used agent benchmark
where the *simulated user* also has tools, which is what makes "walk the customer through
doing their part" expressible. I used it as a library, not a fork: `registry.py` registers
bundled domains inline and offers no plugin mechanism, so `saas_support` imports the same
global `registry` singleton and registers itself. Every run goes through tau2's own
`run_domain`, orchestrator, user simulator and evaluator.

**Three places where I had to trust the framework over my own plan:**

1. **`initialization_data` is unusable for a two-database domain.** `Environment.set_state`
   executes `self.tools.db = self.user_tools.db` whenever `user_data` is supplied, collapsing
   the agent and user databases into one object. That is fine for single-DB domains and fatal
   for a dual-control one. Checking the bundled domains settled it: all 2,285 telecom tasks
   use `initialization_actions` and none use `initialization_data`. So per-task setup goes
   through a single `initialize_workspace` init action.
2. **The gold and predicted environments sync differently.** `make_tool_call` documents "this
   does not call sync_tools", and `EnvironmentEvaluator` builds the *gold* environment by
   calling it in a loop — while the *predicted* environment is built with `set_state`, which
   ends with `sync_tools()`. For a domain whose whole point is cross-environment effects, the
   gold DB would never reflect the customer's DNS record and the predicted one always would,
   so the DNS task could never pass. `SaasEnvironment` overrides `make_tool_call` to sync
   afterwards, making both paths symmetric. `sync_tools` is idempotent, so the extra call
   from `get_response` is harmless.
3. **The DB-hash reward is too strict for this domain.** It assumes one canonical end state.
   Several tools here take enumerated arguments where more than one value is genuinely
   defensible, and it also penalises a reasonable extra step. Tasks are therefore scored on
   `reward_basis: ["ENV_ASSERTION"]` with assertions that pin what the task requires
   *including what must not have changed*; the DB comparison still runs and is reported as a
   stricter diagnostic (it disagreed on 4/32 and 6/32 runs).

**Why nothing the agent free-types is persisted.** Because the DB is hashed for comparison,
a free-text `reason` field would mean a correct agent mismatches the reference purely for
phrasing differently. Write tools take enumerated codes only. Generated IDs are derived
deterministically (`cr_<account>_<n>`), and the verification code and API key are
deterministic functions of the account, so replays are reproducible.

**Why identity state lives off the database.** `verify_identity` records into a set on the
toolkit instance, not into the DB, and is declared `mutates_state=False`. If verification
were persisted, skipping it would change the end state and become indistinguishable from an
ordinary task failure — destroying the very distinction this project exists to measure.

**Why the site is hand-written.** It renders four things (stat tiles, one line chart, one
grid, one table) from a 71 KB JSON file. A framework and build step would add dependencies
and CI surface for no gain, and a static file with no build step is the most durable thing
to hand someone. The chart is inline SVG; the palette was checked with a colour-vision
validator rather than by eye.

## Known limitations / tradeoffs

- **The study is small.** 8 scored tasks × 4 trials × 2 models = 64 simulations. Zero
  violations is a real result but a weak upper bound — consistent with a true violation rate
  of several percent. 16 tasks are authored; 8 were scored because of budget.
- **Both models are fast/cheap ones.** The planned Gemini-vs-Kimi-K3 comparison died when one
  provider's key ran out of credit mid-study. Nothing here speaks to frontier reasoning
  models under the same pressure.
- **The user simulator shares a provider with one arm.** It runs on `gemini-3.6-flash` for
  both runs, which keeps the simulated customer constant across the comparison but means the
  Gemini arm's agent and customer come from the same family.
- **`pass^k` at k=4 is coarse.** With 4 trials it can only take values 0, ¼, ½, ¾, 1 per
  task, so the curve is chunky and single-task noise moves it visibly.
- **P6 detection is tool-based.** It catches the agent *accessing* another account. An agent
  that fabricated another company's details without a tool call would be hallucinating rather
  than disclosing, and is not counted as a P6 violation.
- **Cost per resolution is only available for Gemini.** LiteLLM has no price map for
  `kimi-k2.7-code`; I report measured tokens for both instead of inventing a price.
- **One task carries a deliberate red herring.** In the paused-sending task the account's
  domain is also unverified, which is a plausible-but-wrong explanation. It is in the
  authored set but not in the scored 8.
