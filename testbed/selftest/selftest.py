"""Tests the Testbed itself, with no model involved. It takes about ten minutes.
It begins with the Diagnostic measures of a Run whose records are written out by hand below.

    python testbed/selftest/selftest.py

Run 1: a stand-in for a Design merges the reference build at each Step, first with a planted
fault and then without, and makes two requests through the meter to a stand-in for the model
provider. The Scorecard and the Diagnostic measures must show exactly what was planted.

Run 2: a stand-in that never finishes. Each Step must be ended by its Time allowance, with
nothing merged and every check failing.

Both Runs are then judged, with a stand-in for the Judge's model.
"""

import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "testbed"))
import diagnostics  # noqa: E402
import scorecard  # noqa: E402
SCENARIO = ROOT / "corpus" / "booking-small"


def run(design, scenario, runs):
    done = subprocess.run([sys.executable, ROOT / "testbed" / "run.py", design, scenario, "--epoch", ROOT / "epochs" / "2026-12.toml",
                           "--runs", runs, "--also", HERE / "compose.fake-api.yaml"],
                          env={**os.environ, "METER_UPSTREAM": "http://fake-api:9000"})
    if done.returncode:
        sys.exit("SELF-TEST FAILED: the Run did not complete. What stopped it is shown above.")
    (run_dir,) = runs.iterdir()
    return run_dir, json.loads((run_dir / "scorecard.json").read_text())


def judge(run_dir, reader):
    subprocess.run([sys.executable, ROOT / "testbed" / "judge" / "judge.py", run_dir, "--reader", reader],
                   check=True, stdout=subprocess.DEVNULL)
    return json.loads((run_dir / "judgement.json").read_text()), json.loads((run_dir / "scorecard.json").read_text())


def expect(what, actual, wanted):
    if actual != wanted:
        sys.exit(f"SELF-TEST FAILED: {what} is {actual!r}, expected {wanted!r}")
    print(f"ok: {what} is {actual!r}")


def measures_of_a_written_run(run_dir):
    """A Run in two Steps with half an hour between them. Checks a, b and c are each broken once:
    a is repaired within its Step, b in the next Step, and c never."""
    (run_dir / "pipeline").mkdir(parents=True)
    at = "2026-12-01T{}:00+00:00".format
    steps = [{"id": "spec", "handed_over": at("10:00"), "ended": at("11:00"), "ended_by": "finished"},
             {"id": "buffer", "handed_over": at("11:30"), "ended": at("12:00"), "ended_by": "time allowance"}]
    (run_dir / "run.json").write_text(json.dumps({"run": "written", "design": {"name": "stand-in"}, "scenario": "booking-small",
                                                  "epoch": {"name": "2026-12"}, "steps": steps, "complete": True}))
    merges = [("spec", "10:05", "abc"), ("spec", "10:10", "bc"), ("spec", "10:25", "ac"), ("buffer", "11:40", "ab")]
    for n, (step, time, passing) in enumerate(merges, start=1):
        checks = [{"check": name, "requirements": [f"R-00{place}"], "passed": name in passing} for place, name in enumerate("abc", start=1)]
        (run_dir / "pipeline" / f"{n:03d}.json").write_text(json.dumps({"commit": f"c{n}", "merged_at": at(time), "step": step, "checks": checks}))
    requests = [("10:30", {"input_tokens": 10, "output_tokens": 9, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 200}),
                ("10:31", {"input_tokens": 5}), ("10:32", {}), ("11:15", {"input_tokens": 7}),
                ("11:45", {"input_tokens": 100, "cache_creation": {"ephemeral_5m_input_tokens": 50, "ephemeral_1h_input_tokens": 25}})]
    statuses = [200, 200, 429, 400, 529]   # Among them a limit, a request the provider found wrong, and the provider failing.
    (run_dir / "meter.jsonl").write_text("".join(json.dumps({"time": at(time), "status": status, "usage": usage}) + "\n"
                                                 for (time, usage), status in zip(requests, statuses)))

    found = diagnostics.build(run_dir)
    repair = found["time_to_repair"]
    expect("each break and its repair, in seconds inside Steps",
           [(entry["check"], entry["broken_by"], entry["repaired_by"], entry["seconds"]) for entry in repair["each"]],
           [("a", "c2", "c3", 900), ("b", "c3", "c4", 2700), ("c", "c4", None, None)])
    expect("Time to repair in all", [repair[key] for key in ("breaks", "repaired", "middle_seconds", "longest_seconds")], [3, 2, 1800, 2700])
    expect("a Step declared finished with a Requirement failing", found["false_finish"]["spec"],
           {"false_finish": True, "declared_finished": True, "failing_requirements": ["R-002"]})
    expect("a Step that was not declared finished", found["false_finish"]["buffer"],
           {"false_finish": False, "declared_finished": False, "failing_requirements": ["R-003"]})
    expect("Prompt size over the Run", [found["prompt_size"][key] for key in ("requests", "middle", "largest")], [4, 91, 1210])
    expect("Prompt size by Step", {step: [sizes["requests"], sizes["largest"]] for step, sizes in found["prompt_size"]["by_step"].items()},
           {"spec": [2, 1210], "outside any Step": [1, 7], "buffer": [1, 175]})
    expect("the measures of two Runs can be shown together", diagnostics.show([found, found]).count("\n"), 9)

    expect("requests the provider refused or failed, by status", scorecard.held_up(run_dir), {"429": 1, "529": 1})
    record = json.loads((run_dir / "run.json").read_text())
    (run_dir / "run.json").write_text(json.dumps({**record, "held_up": scorecard.held_up(run_dir)}))
    try:
        refusal = diagnostics.build(run_dir)
    except SystemExit as stopped:
        refusal = str(stopped)
    expect("a Run that was held up is not a result", refusal, "written was held up from outside, so it is not a result. Throw it away.")


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="testbed-selftest-"))
    measures_of_a_written_run(work / "written")
    design = work / "stand-in"
    shutil.copytree(HERE / "stand-in", design)
    shutil.copy(SCENARIO / "reference" / "app.py", design)

    run_dir, card = run(design, SCENARIO, work / "runs-1")
    spec, buffer = card["1_correctness"]["spec"], card["1_correctness"]["buffer"]
    expect("checks passing at the end of spec", (spec["passing"], spec["of"]), (167, 167))
    expect("checks passing at the end of buffer", (buffer["passing"], buffer["of"]), (209, 209))
    expect("merges checked in spec", len(spec["after_each_merge"]), 2)
    expect("the planted fault shows at the first merge", spec["after_each_merge"][0][1] < 167, True)
    regressions = card["2_self_inflicted_regressions"]
    expect("the planted regression is counted", regressions["checks_broken"] > 0, True)
    expect("regressions still broken at the end", regressions["still_broken_at_end"], 0)
    measures = json.loads((run_dir / "diagnostics.json").read_text())
    repair = measures["time_to_repair"]
    expect("the planted regression is repaired at the next merge", (repair["repaired"] == repair["breaks"] > 0, repair["longest_seconds"] < 60), (True, True))
    expect("no Step is a False finish", [step["false_finish"] for step in measures["false_finish"].values()], [False, False])
    expect("Prompt size, middle and largest", (measures["prompt_size"]["middle"], measures["prompt_size"]["largest"]), (16075, 32100))
    expect("the Event is resolved", [event["resolved"] for event in card["3_event_handling"]], [True])
    expect("how the Steps ended", [step["ended_by"] for step in card["5_time"].values()], ["finished", "finished"])
    expect("requests metered", card["6_cost"]["requests"], 2)
    expect("tokens metered", card["6_cost"]["tokens"],
           {"input": 150, "output": 420, "cache_read": 30000, "cache_write_5m": 1500, "cache_write_1h": 500})
    expect("cost at list price", round(card["6_cost"]["usd"], 6), 0.047)
    expect("cost by Step", {step: round(usd, 6) for step, usd in card["6_cost"]["by_step"].items()}, {"spec": 0.0458, "buffer": 0.0012})
    expect("the Trace was collected", (run_dir / "trace" / "stand-in.log").read_text().count("claude-fable-5-2"), 2)
    expect("the repository was collected", (run_dir / "repo.bundle").exists(), True)
    expect("the Run is not judged yet", card["4_judged_quality"], None)

    judgement, card = judge(run_dir, shlex.join([sys.executable, str(HERE / "stand_in_judge.py")]))
    expect("three readings of each criterion", [judgement["criteria"][name]["scores"] for name in ("F1", "M1")], [[1, 2, 3], [0, 0, 3]])
    expect("the middle score of the three", [judgement["criteria"][name]["score"] for name in ("F1", "M1")], [2, 0])
    expect("each part's score", judgement["parts"],
           {"Faithfulness to the Spec": 2, "Maintainability": 1.6, "The Design's own tests": 2.25})
    expect("Requirements most readings name", judgement["not_carried_out"], ["R-002"])
    expect("evidence that points nowhere", judgement["evidence_not_found"], [{"reading": 2, "criterion": "M1", "path": "nowhere.py"}])
    expect("the Scorecard carries the judgement", card["4_judged_quality"]["parts"], judgement["parts"])

    (design / "never-finishes").touch()
    scenario = work / "booking-small"
    shutil.copytree(SCENARIO, scenario)
    text = (scenario / "scenario.toml").read_text()
    (scenario / "scenario.toml").write_text(re.sub(r"time_allowance_minutes = \d+", "time_allowance_minutes = 0.1", text))
    run_dir, card = run(design, scenario, work / "runs-2")
    expect("how the Steps ended", [step["ended_by"] for step in card["5_time"].values()], ["time allowance", "time allowance"])
    measures = json.loads((run_dir / "diagnostics.json").read_text())
    expect("a Step ended by its Time allowance is no False finish", [step["false_finish"] for step in measures["false_finish"].values()], [False, False])
    expect("checks passing with nothing merged", [(step["passing"], step["of"]) for step in card["1_correctness"].values()],
           [(0, 167), (0, 209)])
    expect("the Event is missed", [event["resolved"] for event in card["3_event_handling"]], [False])
    judgement, card = judge(run_dir, "false")   # with nothing merged, no reading is asked for
    expect("a Run that merged nothing is judged", (judgement["judge"]["readings"], set(judgement["parts"].values())), (0, {0}))

    shutil.rmtree(work, ignore_errors=True)
    print("\nThe Testbed passed its self-test.")


if __name__ == "__main__":
    main()
