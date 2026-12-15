"""Stands in for the Judge's model in the self-test. Its answer depends only on which Reading it is."""

import json
import os
import re
import sys

asked = sys.stdin.read()
reading = int(os.environ["JUDGE_READING"])
for needed in ('<material step="spec" file="spec.md">', "**R-001**", '<material step="buffer" file="change.md">',
               "<rubric>", '<file path="app.py">\n    1\t', '<file path="Dockerfile">'):
    if needed not in asked:
        sys.exit(f"The question does not hold {needed!r}")

SCORES = {"F1": [1, 2, 3], "M1": [0, 0, 3], "T1": [3, 3, 3]}   # every other criterion scores 2 each time
NOT_CARRIED_OUT = [["R-001", "R-002"], ["R-002"], ["R-002", "R-003"]]
criteria = {}
for name in re.findall(r"^### (\w+)\. ", asked, re.MULTILINE):
    places = [{"path": "app.py", "lines": "1-10", "shows": "what the score rests on"}]
    if (name, reading) == ("M1", 2):
        places.append({"path": "nowhere.py", "lines": "1", "shows": "a place that does not exist"})
    criteria[name] = {"reason": "A stand-in's reason.", "evidence": places, "score": SCORES.get(name, [2, 2, 2])[reading - 1]}
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.5,
                  "usage": {"input_tokens": 1000, "output_tokens": 100},
                  "structured_output": {"criteria": criteria, "not_carried_out": NOT_CARRIED_OUT[reading - 1], "untested": []}}))
