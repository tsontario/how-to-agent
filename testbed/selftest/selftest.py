"""Tests the Testbed itself, with no model involved. It takes about ten minutes.

    python testbed/selftest/selftest.py

Run 1: a stand-in for a Design merges the reference build at each Step, first with a planted
fault and then without, and makes two requests through the meter to a stand-in for the model
provider. The Scorecard must show exactly what was planted.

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
SCENARIO = ROOT / "corpus" / "booking-small"


def run(design, scenario, runs):
    subprocess.run([sys.executable, ROOT / "testbed" / "run.py", design, scenario, "--epoch", ROOT / "epochs" / "2026-12.toml",
                    "--runs", runs, "--also", HERE / "compose.fake-api.yaml"],
                   env={**os.environ, "METER_UPSTREAM": "http://fake-api:9000"}, check=True)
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


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="testbed-selftest-"))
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
    expect("checks passing with nothing merged", [(step["passing"], step["of"]) for step in card["1_correctness"].values()],
           [(0, 167), (0, 209)])
    expect("the Event is missed", [event["resolved"] for event in card["3_event_handling"]], [False])
    judgement, card = judge(run_dir, "false")   # with nothing merged, no reading is asked for
    expect("a Run that merged nothing is judged", (judgement["judge"]["readings"], set(judgement["parts"].values())), (0, {0}))

    shutil.rmtree(work, ignore_errors=True)
    print("\nThe Testbed passed its self-test.")


if __name__ == "__main__":
    main()
