"""The Diagnostic measures of a Run: they help explain a result and are never part of the Scorecard (CONTEXT.md).

    python testbed/diagnostics.py runs/<run id> [runs/<run id> ...]

With several Runs of one Design on one Scenario it shows the middle value and range of each measure.
Like the Scorecard, everything is taken from what the Testbed recorded from outside the Design.
Rejected merges are not recorded yet.
"""

import json
import pathlib
import statistics
import sys
from datetime import datetime

import pipeline
import scorecard


def time_to_repair(run, merges):
    """Every time a merge broke a check, and how long it was until a later merge made the check pass again.

    A merge breaks a check that passed for the merge before it and fails for this one, which is how line 2 of
    the Scorecard counts. Only time inside Steps is counted, because a Design is not at work between them.
    """
    steps = [(datetime.fromisoformat(step["handed_over"]), datetime.fromisoformat(step["ended"])) for step in run["steps"]]

    def at_work(start, end):
        return round(sum(max(0.0, (min(end, ended) - max(start, began)).total_seconds()) for began, ended in steps))

    merged_at = [datetime.fromisoformat(merge["merged_at"]) for merge in merges]
    passing = [{check["check"] for check in merge["checks"] if check["passed"]} for merge in merges]
    breaks = []
    for n in range(1, len(merges)):
        for check in merges[n]["checks"]:
            name = check["check"]
            if name in passing[n - 1] and name not in passing[n]:
                repair = next((later for later in range(n + 1, len(merges)) if name in passing[later]), None)
                breaks.append({"check": name, "requirements": check["requirements"], "broken_by": merges[n]["commit"],
                               "repaired_by": None if repair is None else merges[repair]["commit"],
                               "seconds": None if repair is None else at_work(merged_at[n], merged_at[repair])})
    repaired = [entry["seconds"] for entry in breaks if entry["seconds"] is not None]
    return {"breaks": len(breaks), "repaired": len(repaired), "middle_seconds": statistics.median(repaired) if repaired else None,
            "longest_seconds": max(repaired, default=None), "each": breaks}


def false_finish(run, merges):
    """For each Step: whether the Design declared it finished while a Requirement that applies in it still failed."""
    last = {merge["step"]: merge for merge in merges}
    found = {}
    for step in run["steps"]:
        declared, failing = step["ended_by"] == "finished", pipeline.failing_requirements(last[step["id"]])
        found[step["id"]] = {"false_finish": declared and bool(failing), "declared_finished": declared, "failing_requirements": failing}
    return found


def prompt_size(run_dir, run):
    """The tokens that went into each model request, cached ones included."""
    sizes = {}
    meter = pathlib.Path(run_dir) / "meter.jsonl"
    for line in meter.read_text().splitlines() if meter.exists() else []:
        entry = json.loads(line)
        if entry.get("usage"):
            tokens = scorecard.tokens_of(entry["usage"])
            sizes.setdefault(scorecard.step_at(run["steps"], entry["time"]), []).append(sum(tokens.values()) - tokens["output"])

    def summed_up(values):
        return {"requests": len(values), "middle": statistics.median(values) if values else None, "largest": max(values, default=None)}

    return {**summed_up([size for values in sizes.values() for size in values]),
            "by_step": {step: summed_up(values) for step, values in sizes.items()}}


def build(run_dir):
    """Computes the Diagnostic measures of one Run from what the Testbed recorded."""
    run_dir = pathlib.Path(run_dir)
    run = json.loads((run_dir / "run.json").read_text())
    merges = [json.loads(path.read_text()) for path in sorted((run_dir / "pipeline").glob("*.json"))]
    return {"run": run["run"], "design": run["design"]["name"], "scenario": run["scenario"], "epoch": run["epoch"]["name"],
            "time_to_repair": time_to_repair(run, merges), "false_finish": false_finish(run, merges),
            "prompt_size": prompt_size(run_dir, run), "rejected_merges": None}


def show(found):
    """The Diagnostic measures as text: one Run as it is, several as middle value and range."""
    rows, row = scorecard.table()

    def measured(label, values, unit=""):
        """A row over the Runs that have something to measure."""
        known = [value for value in values if value is not None]
        if not known:
            rows.append((label, "nothing to measure", ""))
        else:
            row(label + (f" ({len(known)} of {len(values)} Runs)" if len(known) < len(values) else ""), known, unit)

    first = found[0]
    row("Time to repair: times a merge broke a check", [one["time_to_repair"]["breaks"] for one in found])
    row("Time to repair: ... of which repaired", [one["time_to_repair"]["repaired"] for one in found])
    for which in ("middle", "longest"):
        measured(f"Time to repair: {which}, minutes",
                 [None if (seconds := one["time_to_repair"][f"{which}_seconds"]) is None else round(seconds / 60, 1) for one in found])
    for step in first["false_finish"]:
        row(f"False finish at {step}", [one["false_finish"][step]["false_finish"] for one in found])
    for which in ("middle", "largest"):
        measured(f"Prompt size: {which}, thousand tokens",
                 [None if (size := one["prompt_size"][which]) is None else round(size / 1000, 1) for one in found])
    rows.append(("Rejected merges", "not recorded yet", ""))
    return scorecard.laid_out("Diagnostic measures", found, rows)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    runs = [build(path) for path in sys.argv[1:]]
    if len({(one["design"], one["scenario"], one["epoch"]) for one in runs}) > 1:
        sys.exit("These Runs are not of one Design on one Scenario in one Epoch, so they cannot be put together.")
    print(show(runs))
