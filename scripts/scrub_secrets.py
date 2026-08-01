#!/usr/bin/env python
"""Redact provider credentials from saved run artifacts.

tau2 serialises the whole `RunConfig` into the results file it writes, and that
config carries `llm_args_agent` / `llm_args_user` verbatim — including the
`api_key` used for the run. Committing the artifacts as-is would publish live
provider keys. GitHub's push protection caught this; this script is the fix.

It walks every saved JSON and replaces the value of any key whose name looks
like a credential with "REDACTED", leaving everything else byte-for-byte alone
so the run data stays fully auditable.

Run: python scripts/scrub_secrets.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SECRET_KEY_NAMES = {"api_key", "api_base_key", "apikey", "token", "secret"}
REDACTED = "REDACTED"


def scrub(obj) -> int:
    """Redact in place. Returns how many values were replaced."""
    n = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in SECRET_KEY_NAMES and isinstance(v, str) and v:
                if v != REDACTED:
                    obj[k] = REDACTED
                    n += 1
            else:
                n += scrub(v)
    elif isinstance(obj, list):
        for v in obj:
            n += scrub(v)
    return n


def main() -> int:
    targets = sorted(ROOT.glob("results/*/results.json"))
    targets += sorted(ROOT.glob("site/data/*.json"))
    targets += sorted(ROOT.glob("site/data/transcripts/*.json"))
    if not targets:
        print("No artifacts found.")
        return 1

    total = 0
    for path in targets:
        data = json.loads(path.read_text())
        n = scrub(data)
        if n:
            # Keep the compact formatting these files already use.
            path.write_text(json.dumps(data, separators=(",", ":")))
        print(f"  {n:>3} redacted  {path.relative_to(ROOT)}")
        total += n

    print(f"\nRedacted {total} credential value(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
