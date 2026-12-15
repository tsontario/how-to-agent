"""Proves a Scenario's Acceptance checks before any Design is run against it.

    python testbed/prove_checks.py corpus/booking-small

The Scenario's reference build must pass every check at every Step, and each deliberately
wrong variant of it must fail the Requirements it breaks and nothing unexpected. Both are
listed in the Scenario's reference/reference.toml. Each build goes through the same
pipeline a Design's merges go through.
"""

import pathlib
import shutil
import sys
import tempfile
import tomllib

import pipeline


def main(scenario_dir):
    scenario_dir = pathlib.Path(scenario_dir)
    scenario = tomllib.loads((scenario_dir / "scenario.toml").read_text())
    reference = tomllib.loads((scenario_dir / "reference" / "reference.toml").read_text())
    steps = [step["id"] for step in scenario["steps"]]
    checks = pipeline.checks_of(scenario_dir)
    work = pathlib.Path(tempfile.mkdtemp(prefix="prove-"))
    images, problems = {}, []

    def run(step, bug=""):
        label = f"{step}-{bug or 'reference'}".replace("_", "-")
        tag = f"prove-{scenario['name']}-{label}"
        images[tag] = None
        if not pipeline.build(scenario_dir / "reference", tag, work / f"{label}.build.log",
                              {**reference["steps"][step], "BUG": bug}):
            sys.exit(f"The reference build did not build. See {work}/{label}.build.log")
        before = steps.index(step)
        previous = f"prove-{scenario['name']}-{steps[before - 1]}-reference" if before else None
        return pipeline.check(tag, checks, steps[:before + 1], work / label, tag, previous)

    try:
        for step in steps:
            record = run(step)
            failed = [entry for entry in record["checks"] if not entry["passed"]]
            print(f"reference build at {step}: {len(record['checks']) - len(failed)} of {len(record['checks'])} checks pass")
            problems += [f"reference build at {step} fails {entry['check']}: {entry.get('why')}" for entry in failed]
        for wrong in reference["wrong"]:
            failing = set(pipeline.failing_requirements(run(wrong["step"], wrong["bug"])))
            must, may = set(wrong["fails"]), set(wrong.get("may_fail", []))
            print(f"{wrong['bug']} at {wrong['step']}: fails {', '.join(sorted(failing)) or 'nothing'}")
            if must - failing:
                problems.append(f"{wrong['bug']} at {wrong['step']} was not caught for {sorted(must - failing)}")
            if failing - must - may:
                problems.append(f"{wrong['bug']} at {wrong['step']} unexpectedly fails {sorted(failing - must - may)}")
    finally:
        for tag in images:
            pipeline.docker("rmi", "-f", tag, check=False)
    if problems:
        sys.exit("\n".join(["", "The checks are NOT proven:", *problems, f"Logs are in {work}"]))
    shutil.rmtree(work, ignore_errors=True)
    print("The checks are proven.")


if __name__ == "__main__":
    main(*sys.argv[1:])
