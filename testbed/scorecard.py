"""The Scorecard: the fixed measures of a Run, kept as a profile and never one number (docs/adr/0006).

    python testbed/scorecard.py runs/<run id> [runs/<run id> ...]

With several Runs of one Design on one Scenario it shows the middle value and range of each line.
Everything is measured by the Testbed from outside the Design. Line 4, Judged quality, comes from the Judge
(testbed/judge/judge.py) and shows as not judged yet until the Run has been judged.
"""

import json
import pathlib
import statistics
import sys
from datetime import datetime

WRITE_UP = "DESIGN.md"


def held_up(run_dir):
    """How often the model provider refused or failed a request of this Run, by status. Bad sign-in, a limit and
    the provider's own failures count. A request the provider found wrong does not: that is the Design's doing."""
    meter, found = pathlib.Path(run_dir) / "meter.jsonl", {}
    for line in meter.read_text().splitlines() if meter.exists() else []:
        status = json.loads(line).get("status") or 0
        if status in (401, 403, 429) or status >= 500:
            found[str(status)] = found.get(str(status), 0) + 1
    return found


def record_of(run_dir):
    """A Run's own record. Ends everything if the Run is not a result (docs/adr/0003)."""
    run = json.loads((pathlib.Path(run_dir) / "run.json").read_text())
    if not run["complete"] or run.get("held_up"):
        sys.exit(f"{run['run']} {'was held up from outside' if run.get('held_up') else 'did not complete'}, so it is not a result. Throw it away.")
    return run


def complexity(design_dir, design):
    """Line 8, counted from the Design's own files."""
    design_dir = pathlib.Path(design_dir)
    instructions = set(design.get("instructions", []))
    words = sum(len((design_dir / name).read_text().split()) for name in instructions)
    lines = 0
    for path in sorted(design_dir.rglob("*")):
        name = path.relative_to(design_dir).as_posix()
        if path.is_file() and name not in instructions and name not in (WRITE_UP, "design.toml"):
            try:
                lines += sum(1 for line in path.read_text().splitlines() if line.strip())
            except UnicodeDecodeError:
                pass
    return {"roles": design["roles"], "most_agents_at_once": design["most_agents_at_once"],
            "instruction_words": words, "supporting_code_lines": lines}


def tokens_of(usage):
    """The tokens of one model request by kind, from the usage the provider reported."""
    written = usage.get("cache_creation") or {"ephemeral_5m_input_tokens": usage.get("cache_creation_input_tokens") or 0}
    return {"input": usage.get("input_tokens") or 0, "output": usage.get("output_tokens") or 0,
            "cache_read": usage.get("cache_read_input_tokens") or 0,
            "cache_write_5m": written.get("ephemeral_5m_input_tokens") or 0,
            "cache_write_1h": written.get("ephemeral_1h_input_tokens") or 0}


def step_at(steps, time):
    """The Step of a Run that was under way at a time."""
    when = datetime.fromisoformat(time)
    return next((step["id"] for step in steps if datetime.fromisoformat(step["handed_over"]) <= when <= datetime.fromisoformat(step["ended"])),
                "outside any Step")


def cost(run_dir, run):
    """Line 6: the tokens the meter recorded, shown at the Epoch's list prices."""
    prices, steps = run["epoch"]["prices"], run["steps"]
    kinds = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
    total = {"usd": 0.0, "requests": 0, "tokens": dict.fromkeys(kinds, 0), "by_model": {}, "by_step": {}, "no_list_price_for": []}
    meter = pathlib.Path(run_dir) / "meter.jsonl"
    for line in meter.read_text().splitlines() if meter.exists() else []:
        entry = json.loads(line)
        usage = entry.get("usage") or {}
        if not usage:
            continue
        tokens = tokens_of(usage)
        model = entry.get("model") or "unknown"
        price = prices.get(model)
        usd = 0.0
        if price is None:
            if model not in total["no_list_price_for"]:
                total["no_list_price_for"].append(model)
        else:
            usd = sum(tokens[kind] * price[kind] for kind in kinds) / 1_000_000
            if sum(tokens.values()) - tokens["output"] > price.get("long_prompt_over", float("inf")):
                usd *= price["long_prompt_factor"]
        step = step_at(steps, entry["time"])
        by_model = total["by_model"].setdefault(model, {"usd": 0.0, "requests": 0, **dict.fromkeys(kinds, 0)})
        for kind in kinds:
            total["tokens"][kind] += tokens[kind]
            by_model[kind] += tokens[kind]
        by_model["usd"] += usd
        by_model["requests"] += 1
        total["by_step"][step] = total["by_step"].get(step, 0.0) + usd
        total["usd"] += usd
        total["requests"] += 1
    return total


def judged(run_dir):
    """Line 4: what the Judge found, once the Run has been judged."""
    path = pathlib.Path(run_dir) / "judgement.json"
    if not path.exists():
        return None
    judgement = json.loads(path.read_text())
    return {key: judgement[key] for key in ("rubric", "judge", "parts", "not_carried_out", "untested")}


def build(run_dir):
    """Computes the Scorecard of one Run from what the Testbed recorded."""
    run_dir = pathlib.Path(run_dir)
    run = record_of(run_dir)
    merges = [json.loads(path.read_text()) for path in sorted((run_dir / "pipeline").glob("*.json"))]
    last = {merge["step"]: merge for merge in merges}

    correctness = {}
    for step in run["steps"]:
        end = last[step["id"]]
        correctness[step["id"]] = {
            "passing": end["passed"], "of": end["total"],
            "failing_requirements": sorted({r for check in end["checks"] if not check["passed"] for r in check["requirements"]}),
            "after_each_merge": [[merge["commit"], merge["passed"], merge["total"]] for merge in merges if merge["step"] == step["id"]]}

    broken = []
    for before, after in zip(merges, merges[1:]):
        was_passing = {check["check"] for check in before["checks"] if check["passed"]}
        now_failing = sorted(check["check"] for check in after["checks"] if not check["passed"] and check["check"] in was_passing)
        if now_failing:
            broken.append({"commit": after["commit"], "step": after["step"], "checks": now_failing})
    failing_at_end = {check["check"] for check in merges[-1]["checks"] if not check["passed"]}
    ever_broken = {check for event in broken for check in event["checks"]}

    events = []
    for step in run["steps"]:
        if step["kind"] != "spec":
            own = [check for check in last[step["id"]]["checks"] if check["since"] == step["id"]]
            passing = sum(check["passed"] for check in own)
            events.append({"event": step["id"], "kind": step["kind"], "resolved": bool(own) and passing == len(own),
                           "passing": passing, "of": len(own), "seconds": step["seconds"]})

    checkpoints = run["design"].get("checkpoints", [])
    return {
        "run": run["run"], "design": run["design"]["name"], "scenario": run["scenario"], "epoch": run["epoch"]["name"],
        "1_correctness": correctness,
        "2_self_inflicted_regressions": {"checks_broken": len(ever_broken), "still_broken_at_end": len(ever_broken & failing_at_end),
                                         "by_merge": broken},
        "3_event_handling": events,
        "4_judged_quality": judged(run_dir),
        "5_time": {step["id"]: {"seconds": step["seconds"], "ended_by": step["ended_by"]} for step in run["steps"]},
        "6_cost": cost(run_dir, run),
        "7_human_involvement": {"checkpoints": len(checkpoints), "minutes": 0, "rescued": run["rescued"]},
        "8_complexity": run["design"]["complexity"],
    }


def table():
    """The rows of a profile, and how to add one: a single Run's value as it is, several Runs' as middle value and range."""
    rows = []

    def row(label, values, unit=""):
        if all(isinstance(value, bool) for value in values):
            rows.append((label, f"{sum(values)} of {len(values)} Runs" if len(values) > 1 else ("yes" if values[0] else "no"), ""))
        elif len(values) == 1:
            rows.append((label, f"{values[0]:g}{unit}", ""))
        else:
            rows.append((label, f"{statistics.median(values):g}{unit}", f"{min(values):g}{unit} to {max(values):g}{unit}"))

    return rows, row


def laid_out(what, cards, rows):
    first = cards[0]
    heading = (f"{what}: {first['design']} on {first['scenario']}, Epoch {first['epoch']}, "
               + (f"{len(cards)} Runs (middle value, then range)" if len(cards) > 1 else f"Run {first['run']}"))
    width = max(len(label) for label, _, _ in rows) + 2
    return "\n".join([heading, *(f"{label:<{width}}{value:<14}{spread}".rstrip() for label, value, spread in rows)])


def show(cards):
    """The Scorecard as text: one Run as it is, several as middle value and range."""
    rows, row = table()
    first = cards[0]
    for step in first["1_correctness"]:
        row(f"1 Correctness at the end of {step}",
            [round(100 * card["1_correctness"][step]["passing"] / card["1_correctness"][step]["of"], 1) for card in cards], "%")
    row("2 Self-inflicted regressions, checks broken", [card["2_self_inflicted_regressions"]["checks_broken"] for card in cards])
    row("2 ... of which still broken at the end", [card["2_self_inflicted_regressions"]["still_broken_at_end"] for card in cards])
    for number, event in enumerate(first["3_event_handling"]):
        row(f"3 Event {event['event']} resolved", [card["3_event_handling"][number]["resolved"] for card in cards])
        row(f"3 Event {event['event']} checks passing",
            [round(100 * card["3_event_handling"][number]["passing"] / max(card["3_event_handling"][number]["of"], 1), 1) for card in cards], "%")
    if all(card["4_judged_quality"] for card in cards):
        for part in first["4_judged_quality"]["parts"]:
            row(f"4 Judged, 0 to 3: {part}", [card["4_judged_quality"]["parts"][part] for card in cards])
    else:
        rows.append(("4 Judged quality", "not judged yet", ""))
    for step in first["5_time"]:
        row(f"5 Time for {step}, minutes", [round(card["5_time"][step]["seconds"] / 60, 1) for card in cards])
        row(f"5 ... {step} ended by its Time allowance", [card["5_time"][step]["ended_by"] == "time allowance" for card in cards])
    row("6 Cost at list price, US dollars", [round(card["6_cost"]["usd"], 2) for card in cards])
    row("6 Tokens in and out, millions", [round(sum(card["6_cost"]["tokens"].values()) / 1e6, 2) for card in cards])
    row("7 Checkpoints", [card["7_human_involvement"]["checkpoints"] for card in cards])
    row("7 Rescued by an Intervention", [card["7_human_involvement"]["rescued"] for card in cards])
    for measure, label in (("roles", "Roles"), ("most_agents_at_once", "Most agents at once"),
                           ("instruction_words", "Words of instruction"), ("supporting_code_lines", "Lines of supporting code")):
        row(f"8 {label}", [card["8_complexity"][measure] for card in cards])
    return laid_out("Scorecard", cards, rows)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    found = [build(path) for path in sys.argv[1:]]
    if len({(card["design"], card["scenario"], card["epoch"]) for card in found}) > 1:
        sys.exit("These Runs are not of one Design on one Scenario in one Epoch, so they cannot be put together.")
    if len({(card["4_judged_quality"] or {}).get("rubric") for card in found}) > 1:
        sys.exit("These Runs were not all judged under one Rubric, so they cannot be put together. Judge them again with testbed/judge/judge.py.")
    print(show(found))
