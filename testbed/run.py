"""Runs one Design against one Scenario in one Epoch, and writes its Scorecard and its Diagnostic measures.

    python testbed/run.py designs/baseline corpus/booking-small --epoch epochs/2026-12.toml

Everything the Run produces goes to runs/<run id>/. See testbed/README.md.
"""

import argparse
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
from datetime import datetime, timezone

import diagnostics
import pipeline
import scorecard

HERE = pathlib.Path(__file__).resolve().parent


def stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def say(text):
    print(f"[{datetime.now():%H:%M:%S}] {text}", flush=True)


class Run:
    def __init__(self, design_dir, scenario_dir, epoch_file, runs_dir, also):
        self.design_dir = pathlib.Path(design_dir).resolve()
        self.scenario_dir = pathlib.Path(scenario_dir).resolve()
        self.design = tomllib.loads((self.design_dir / "design.toml").read_text())
        self.scenario = tomllib.loads((self.scenario_dir / "scenario.toml").read_text())
        self.epoch = tomllib.loads(pathlib.Path(epoch_file).read_text())
        self.id = f"{self.design['name']}-{self.scenario['name']}-{datetime.now():%Y%m%d-%H%M%S}"
        self.dir = pathlib.Path(runs_dir).resolve() / self.id
        self.project = re.sub(r"[^a-z0-9-]", "-", f"hta-{self.id}".lower())
        self.files = ["-f", str(HERE / "compose.yaml")] + (["-f", str(pathlib.Path(also).resolve())] if also else [])
        self.env = {**os.environ, "RUN_DIR": str(self.dir), "DESIGN_DIR": str(self.design_dir),
                    "CLAUDE_CODE_VERSION": self.epoch["harness"]["claude_code"]}
        self.record = {"run": self.id, "design": {**self.design, "complexity": scorecard.complexity(self.design_dir, self.design)},
                       "scenario": self.scenario["name"], "epoch": self.epoch, "started": stamp(time.time()),
                       "steps": [], "complete": False, "rescued": False}
        self.merges_checked, self.images, self.step_image = 0, [], None
        self.checks = pipeline.checks_of(self.scenario_dir)

    def compose(self, *args, check=True, timeout=None, stdout=subprocess.PIPE):
        result = subprocess.run(["docker", "compose", "--progress", "quiet", "-p", self.project, *self.files, *args], env=self.env,
                                timeout=timeout, stdout=stdout, stderr=subprocess.STDOUT if stdout is subprocess.PIPE else None)
        if check and result.returncode:
            pipeline.failed(["docker", "compose", *args], result)
        return result

    def save(self):
        (self.dir / "run.json").write_text(json.dumps(self.record, indent=1))

    def start(self):
        (self.dir / "inbox").mkdir(parents=True)
        (self.dir / "pipeline").mkdir()
        (self.dir / "design.env").write_text("".join(
            f"EPOCH_MODEL_{role.upper()}={model}\n" for role, model in self.epoch["models"].items()))
        self.save()
        say(f"Run {self.id}: building the Design's container and starting the Testbed")
        if not any(os.environ.get(name) for name in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "METER_UPSTREAM")):
            say("Note: neither CLAUDE_CODE_OAUTH_TOKEN nor ANTHROPIC_API_KEY is set, so a Design that calls a model will fail")
        if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") and os.environ.get("ANTHROPIC_API_KEY"):
            say("Note: both credentials are set. Claude Code will use ANTHROPIC_API_KEY and pay by use, not the subscription")
        pipeline.checks_image()
        self.compose("up", "-d", "--quiet-pull", stdout=None)
        self.compose("exec", "-T", "-u", "root", "design", "sh", "-c", "mkdir -p /testbed/trace && chmod 777 /testbed/trace")

    def step(self, number, step):
        """Hands one Step's material to the Design and waits until it says it is finished or its time is up."""
        folder = f"{number}-{step['id']}"
        shutil.copytree(self.scenario_dir / step["material"], self.dir / "inbox" / folder)
        allowance = int(step["time_allowance_minutes"] * 60)
        say(f"Step {step['id']}: handed over, Time allowance {step['time_allowance_minutes']} minutes")
        began = time.time()
        with open(self.dir / f"handle-{folder}.log", "wb") as log:
            try:
                code = self.compose("exec", "-T", "design", "timeout", "--signal=TERM", "--kill-after=30", str(allowance),
                                    "/design/handle", f"/testbed/inbox/{folder}", step["kind"],
                                    check=False, timeout=allowance + 120, stdout=log).returncode
            except subprocess.TimeoutExpired:
                code = 124
        ended = time.time()
        ended_by = "finished" if code == 0 else "time allowance" if code in (124, 137) else "error"
        self.record["steps"].append({"id": step["id"], "kind": step["kind"], "handed_over": stamp(began), "ended": stamp(ended),
                                     "seconds": round(ended - began), "ended_by": ended_by, "exit_code": code})
        self.save()
        say(f"Step {step['id']}: ended by {ended_by} after {round((ended - began) / 60, 1)} minutes"
            + (f" (exit code {code}, see {self.dir / f'handle-{folder}.log'})" if ended_by == "error" else ""))
        self.check_merges(number, ended)

    def merges(self):
        """Every update of main so far, oldest first, read from the repository's own record."""
        log = self.compose("exec", "-T", "repo", "sh", "-c", "cat /srv/repo.git/logs/refs/heads/main 2>/dev/null || true")
        for line in log.stdout.decode().splitlines():
            fields = line.split("\t")[0].split(" ")
            if len(fields) >= 5 and set(fields[1]) != {"0"}:
                yield {"commit": fields[1], "time": int(fields[-2])}

    def check_merges(self, number, step_ended):
        """Builds and checks each merge of the Step that just ended, then what main holds at its end."""
        steps = self.scenario["steps"]
        applies = [step["id"] for step in steps[:number + 1]]
        previous_image, self.step_image = self.step_image, None
        merges = list(self.merges())
        mine = merges[self.merges_checked:]
        self.merges_checked = len(merges)
        if not mine:   # Nothing was merged in this Step, so judge what was already there against what is now wanted.
            mine = [{**merges[-1], "carried_over": True}] if merges else [{"commit": None, "time": int(step_ended)}]
        for merge in mine:
            n = len(list((self.dir / "pipeline").glob("*.json"))) + 1
            name = f"{self.project}-{n}"
            work = self.dir / "pipeline" / f"{n:03d}"
            work.mkdir()
            image = None
            if merge["commit"]:
                source = work / "source"
                archive = self.compose("exec", "-T", "repo", "git", "--git-dir=/srv/repo.git", "archive", "--format=tar",
                                       merge["commit"], stdout=subprocess.PIPE).stdout
                tarfile.open(fileobj=io.BytesIO(archive)).extractall(source, filter="data")
                if pipeline.build(source, name, work / "build.log"):
                    image = name
                    self.images.append(name)
                shutil.rmtree(source, ignore_errors=True)
            result = pipeline.check(image, self.checks, applies, work, name, previous_image)
            if merge["commit"] is None:
                result["notes"] = ["Nothing has been merged."]
            passed = sum(entry["passed"] for entry in result["checks"])
            record = {"n": n, "commit": merge["commit"], "merged_at": stamp(merge["time"]), "step": steps[number]["id"],
                      "carried_over": merge.get("carried_over", False), "built": image is not None,
                      "passed": passed, "total": len(result["checks"]), **result}
            (self.dir / "pipeline" / f"{n:03d}.json").write_text(json.dumps(record, indent=1))
            say(f"  merge {(merge['commit'] or 'none')[:12]}: {passed} of {len(result['checks'])} checks pass"
                + "".join(f" ({note})" for note in result["notes"]))
            self.step_image = image

    def finish(self):
        """Collects what the Run left in its containers, then removes them."""
        say("Collecting the Trace, the meter's record and the repository, then tearing down")
        self.compose("stop", "design", check=False)
        self.compose("cp", "design:/testbed/trace", str(self.dir / "trace"), check=False)
        self.compose("cp", "meter:/meter/meter.jsonl", str(self.dir / "meter.jsonl"), check=False)
        self.compose("exec", "-T", "repo", "git", "--git-dir=/srv/repo.git", "bundle", "create", "/srv/repo.bundle", "--all", check=False)
        self.compose("cp", "repo:/srv/repo.bundle", str(self.dir / "repo.bundle"), check=False)
        self.compose("down", "--volumes", "--rmi", "local", "--remove-orphans", check=False)
        for image in self.images:
            pipeline.docker("rmi", "-f", image, check=False)
        self.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("design", help="the Design's directory")
    parser.add_argument("scenario", help="the Scenario's directory in the Corpus")
    parser.add_argument("--epoch", required=True, help="the Epoch file")
    parser.add_argument("--runs", default="runs", help="where Runs are kept")
    parser.add_argument("--also", help="a further Compose file with neighbouring services")
    args = parser.parse_args()
    run = Run(args.design, args.scenario, args.epoch, args.runs, args.also)
    try:
        run.start()
        for number, step in enumerate(run.scenario["steps"]):
            run.step(number, step)
        run.record["complete"] = True
    finally:
        run.finish()
    if not run.record["complete"]:
        sys.exit(f"Run {run.id} did not complete. Throw it away.")
    if refused := scorecard.held_up(run.dir):
        run.record["held_up"] = refused
        run.save()
        sys.exit(f"\nRun {run.id} was held up from outside: the model provider refused or failed "
                 + " and ".join(f"{count} request{'s' * (count > 1)} with status {status}" for status, count in sorted(refused.items()))
                 + ".\nA usage limit answers with status 429. The Run's clock is contaminated, so it is not a result."
                 + f"\nThrow it away (delete {run.dir}) and start it again when the provider answers.")
    card, measures = scorecard.build(run.dir), diagnostics.build(run.dir)
    (run.dir / "scorecard.json").write_text(json.dumps(card, indent=1))
    (run.dir / "diagnostics.json").write_text(json.dumps(measures, indent=1))
    print()
    print(scorecard.show([card]))
    print()
    print(diagnostics.show([measures]))
    print(f"\nEverything from this Run is in {run.dir}")


if __name__ == "__main__":
    main()
