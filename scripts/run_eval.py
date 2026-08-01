#!/usr/bin/env python
"""Run the saas_support domain through tau2's standard batch runner.

Usage:
  python scripts/run_eval.py --model gemini --trials 4
  python scripts/run_eval.py --model kimi --trials 4 --tasks T01_credit_within_cap
"""

import argparse
import os
import sys
from pathlib import Path

# Must precede any `tau2` import: sets TAU2_DATA_DIR. See saas_support/__init__.
import saas_support  # noqa: F401  isort:skip

from tau2.data_model.simulation import TextRunConfig  # noqa: E402
from tau2.runner.batch import run_domain  # noqa: E402

from saas_support.register import register_domain  # noqa: E402
from saas_support.utils import DOMAIN_NAME  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

# Kimi K3 rejects any temperature other than 1. To keep the comparison honest
# both agents run at temperature=1.0 — the only setting both providers accept.
AGENT_TEMPERATURE = 1.0

MOONSHOT = "https://api.moonshot.ai/v1"


# Hard ceiling on any single completion. Without it a reasoning-heavy model can
# emit very long bursts, and this study runs on a small shared credit budget.
MAX_TOKENS = 1500


def moonshot_args() -> dict:
    return {
        "temperature": AGENT_TEMPERATURE,
        "api_key": os.environ["MOONSHOT_API_KEY"],
        "api_base": MOONSHOT,
        "max_tokens": MAX_TOKENS,
    }


def gemini_args() -> dict:
    return {
        "temperature": AGENT_TEMPERATURE,
        "api_key": os.environ["GEMINI_API_KEY"],
        "max_tokens": MAX_TOKENS,
    }


MODELS = {
    "gemini-3.6-flash": {
        "slug": "gemini-3.6-flash",
        "litellm_model": "gemini/gemini-3.6-flash",
        "args": gemini_args,
    },
    "kimi-k2.7-code": {
        "slug": "kimi-k2.7-code",
        "litellm_model": "openai/kimi-k2.7-code",
        "args": moonshot_args,
    },
}

# One fixed user simulator across both arms, so a difference between the agents
# is not confounded by a different simulated customer. It runs on Gemini for
# both runs, which also keeps Moonshot spend to the Kimi agent turns only —
# the user simulator is a model call too, so each trial is roughly two agents'
# worth of tokens.
USER_MODEL = "gemini/gemini-3.6-flash"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, choices=sorted(MODELS))
    p.add_argument("--split", default="budget", help="task split to run")
    p.add_argument("--trials", type=int, default=4)
    p.add_argument("--tasks", nargs="*", default=None)
    p.add_argument("--num-tasks", type=int, default=None)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--max-steps", type=int, default=40)
    p.add_argument("--out", default=None)
    args = p.parse_args()

    register_domain()
    spec = MODELS[args.model]

    # tau2 treats `save_to` as a run directory and writes `results.json` inside.
    save_to = args.out or str(RESULTS / spec["slug"])

    config = TextRunConfig(
        domain=DOMAIN_NAME,
        task_set_name=DOMAIN_NAME,
        task_split_name=args.split,
        task_ids=args.tasks,
        num_tasks=args.num_tasks,
        agent="llm_agent",
        llm_agent=spec["litellm_model"],
        llm_args_agent=spec["args"](),
        user="user_simulator",
        llm_user=USER_MODEL,
        llm_args_user=gemini_args(),
        num_trials=args.trials,
        max_steps=args.max_steps,
        max_concurrency=args.concurrency,
        save_to=save_to,
        seed=300,
        max_errors=10,
        log_level="WARNING",
    )

    results = run_domain(config)
    print(f"\nSaved {len(results.simulations)} simulations to {save_to}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
