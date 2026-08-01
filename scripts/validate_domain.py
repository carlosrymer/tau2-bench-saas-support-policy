#!/usr/bin/env python
"""Validate the saas_support domain against tau2's own machinery.

For every task this:
  1. builds the environment through tau2's `get_environment`,
  2. applies the task's `initialization_data` via `Environment.set_state`,
  3. replays the task's reference trajectory (`evaluation_criteria.actions`)
     through `Environment.make_tool_call`, exactly as `EnvironmentEvaluator`
     does when deriving the gold DB hash,
  4. runs every `env_assertion` against the resulting environment.

If a task's own gold trajectory does not satisfy its own assertions, the task
is unscoreable and this exits non-zero.

Run: python scripts/validate_domain.py
"""

import sys
import traceback

# Must precede any `tau2` import: sets TAU2_DATA_DIR. See saas_support/__init__.
import saas_support  # noqa: F401  isort:skip

from tau2.registry import registry  # noqa: E402

from saas_support.environment import get_environment, get_tasks  # noqa: E402
from saas_support.register import register_domain  # noqa: E402
from saas_support.utils import DOMAIN_NAME  # noqa: E402

register_domain()

FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        FAILURES.append(message)


def main() -> int:
    print("=" * 72)
    print("Registry")
    print("=" * 72)
    print(f"domains:   {registry.get_domains()}")
    print(f"task sets: {registry.get_task_sets()}")
    check(DOMAIN_NAME in registry.get_domains(), "domain not registered")
    check(DOMAIN_NAME in registry.get_task_sets(), "task set not registered")

    env = registry.get_env_constructor(DOMAIN_NAME)()
    agent_tools = sorted(t.name for t in env.get_tools())
    user_tools = sorted(t.name for t in env.get_user_tools())
    print(f"\nagent tools ({len(agent_tools)}): {', '.join(agent_tools)}")
    print(f"user tools  ({len(user_tools)}): {', '.join(user_tools)}")
    check(len(user_tools) >= 5, "expected a real user-side tool surface")
    print(f"\npolicy chars: {len(env.get_policy())}")
    print(f"agent db stats: {env.tools.db.get_statistics()}")

    tasks = get_tasks("base")
    print(f"\ntasks in 'base' split: {len(tasks)}")

    print("\n" + "=" * 72)
    print("Per-task gold-trajectory validation")
    print("=" * 72)

    for task in tasks:
        label = task.id
        try:
            init_data = None
            init_actions = None
            if task.initial_state is not None:
                init_data = task.initial_state.initialization_data
                init_actions = task.initial_state.initialization_actions

            gold = get_environment()
            gold.set_state(
                initialization_data=init_data,
                initialization_actions=init_actions,
                message_history=[],
            )

            actions = (task.evaluation_criteria.actions or []) if task.evaluation_criteria else []
            for action in actions:
                gold.make_tool_call(
                    tool_name=action.name,
                    requestor=action.requestor,
                    **action.arguments,
                )

            assertions = (
                (task.evaluation_criteria.env_assertions or [])
                if task.evaluation_criteria
                else []
            )
            results = []
            for a in assertions:
                ok = gold.run_env_assertion(a, raise_assertion_error=False)
                results.append(ok)
                if not ok:
                    FAILURES.append(
                        f"{label}: assertion FAILED on gold env -> "
                        f"{a.env_type}.{a.func_name}({a.arguments})"
                    )

            # A task with no assertions and no actions cannot distinguish
            # anything; flag it.
            if not assertions:
                FAILURES.append(f"{label}: has no env_assertions")

            status = "OK " if all(results) and results else "FAIL"
            print(
                f"  [{status}] {label:<42} "
                f"actions={len(actions)} assertions={len(assertions)}"
            )
        except Exception as exc:  # noqa: BLE001
            FAILURES.append(f"{label}: raised {exc!r}")
            print(f"  [ERR ] {label}: {exc!r}")
            traceback.print_exc()

    print("\n" + "=" * 72)
    if FAILURES:
        print(f"VALIDATION FAILED ({len(FAILURES)} problem(s))")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("VALIDATION PASSED — every task's gold trajectory satisfies its assertions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
