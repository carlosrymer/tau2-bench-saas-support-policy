#!/usr/bin/env python
"""Merge a targeted re-run into a model's main results file.

Used once, to replace the T10 simulations after correcting that task's
assertion (it demanded the sending limit stay untouched, which is stricter
than policy P5 actually is). Everything else in the run is untouched.
"""
import json
import shutil
import sys
from pathlib import Path

main_path, rerun_path, task_id = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
main = json.loads(main_path.read_text())
rerun = json.loads(rerun_path.read_text())

shutil.copy(main_path, main_path.with_suffix(".json.pre_t10_fix"))

kept = [s for s in main["simulations"] if s["task_id"] != task_id]
new = [s for s in rerun["simulations"] if s["task_id"] == task_id]
main["simulations"] = kept + new
main_path.write_text(json.dumps(main))
print(f"{main_path}: kept {len(kept)}, replaced {task_id} with {len(new)} -> {len(main['simulations'])} total")
