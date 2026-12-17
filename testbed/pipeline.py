"""The pipeline: builds what was merged and runs the Acceptance checks against it.

A build is started the way the Spec says it must start: no arguments, no environment
variables, a volume at /data, and a network with no way out. The checks run beside it on
that network and are never visible to a Design.

Checks are grouped into phases, and the phases present decide what the pipeline does:

  before_upgrade  against the build from the end of the previous Step, on empty storage
  after_upgrade   against the new build, started on the storage the old build left
  main            against the new build
  after_restart   against the new build, removed and started again on the same storage
"""

import atexit
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
BUILD_SECONDS = 900
PHASE_SECONDS = 900
HEALTH_SECONDS = 30
WAIT_FOR_HEALTH = """
import sys, time, urllib.request
end = time.time() + %d
while time.time() < end:
    try:
        if urllib.request.urlopen(sys.argv[1], timeout=2).status == 200:
            sys.exit(0)
    except Exception:
        pass
    time.sleep(0.5)
sys.exit(1)
""" % HEALTH_SECONDS


def failed(command, result):
    """Ends everything, showing what a command that had to succeed said instead."""
    said = result.stdout.decode(errors="replace").strip() if result.stdout else None
    sys.exit(f"\n`{' '.join(map(str, command))}` failed." + (f" It said:\n\n{said}" if said else " What it said is above."))


def docker(*args, check=True, timeout=None, stdin=None):
    command = ["docker", *args]
    result = subprocess.run([*map(str, command)], timeout=timeout, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and result.returncode:
        failed(command, result)
    return result


def checks_image():
    """The image the checks run in. Built once for each version of its Dockerfile."""
    dockerfile = HERE / "checks" / "Dockerfile"
    tag = "how-to-agent-checks:" + hashlib.sha256(dockerfile.read_bytes()).hexdigest()[:12]
    if docker("image", "inspect", tag, check=False).returncode:
        docker("build", "-t", tag, dockerfile.parent)
    return tag


def build(source, tag, log, build_args=None):
    """Builds the image for one commit. Returns whether it built."""
    args = [item for name, value in (build_args or {}).items() for item in ("--build-arg", f"{name}={value}")]
    try:
        result = docker("build", "-t", tag, *args, source, check=False, timeout=BUILD_SECONDS)
        output, built = result.stdout, result.returncode == 0
    except subprocess.TimeoutExpired as slow:
        output, built = (slow.stdout or b"") + b"\nThe build took too long and was stopped.\n", False
    pathlib.Path(log).write_bytes(output)
    return built


def checks_of(scenario_dir):
    """The folder of a Scenario's Acceptance checks.

    A rung of a Ladder names the rung below it under checks_from in its scenario.toml. That
    rung's checks then apply to it as well, and are gathered with its own into one folder.
    """
    scenario_dir = pathlib.Path(scenario_dir).resolve()
    below = tomllib.loads((scenario_dir / "scenario.toml").read_text()).get("checks_from", [])
    if not below:
        return scenario_dir / "checks"
    gathered = pathlib.Path(tempfile.mkdtemp(prefix="checks-"))
    atexit.register(shutil.rmtree, gathered, ignore_errors=True)
    for source in [checks_of(scenario_dir.parent / name) for name in below] + [scenario_dir / "checks"]:
        for path in sorted(source.glob("*.py")):
            if (gathered / path.name).exists():
                raise SystemExit(f"{path} has the same name as a check file of a rung below it")
            shutil.copy(path, gathered / path.name)
    return gathered


def check(image, checks_dir, applies, work, name, previous_image=None):
    """Runs every check that applies against a built image. Returns one record per check.

    image is None when the commit did not build, and previous_image is None when no build
    exists from the previous Step. A check that could not run counts as failed.
    """
    work = pathlib.Path(work).resolve()
    state = work / "state"
    state.mkdir(parents=True, exist_ok=True)
    tools, network, volume, product = checks_image(), f"{name}-net", f"{name}-data", f"{name}-product"
    user = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
    notes, outcomes = [], {}

    def pytest(*options, networked=True):
        runner = f"{name}-checks"
        command = ["run", "--rm", "--name", runner, *user, "-v", f"{pathlib.Path(checks_dir).resolve()}:/checks:ro",
                   "-v", f"{state}:/state", *(["--network", network] if networked else ["--network", "none"]), tools,
                   "python", "-m", "pytest", "/checks", "--rootdir=/checks", "-q", "-p", "no:cacheprovider",
                   "--base-url=http://product:8080", f"--applies={','.join(applies)}", "--state=/state/state.json"]
        try:
            return docker(*command, *options, check=False, timeout=PHASE_SECONDS).stdout
        except subprocess.TimeoutExpired as slow:
            docker("rm", "-f", runner, check=False)
            return (slow.stdout or b"") + b"\nThe checks took too long and were stopped.\n"

    def serve(what):
        docker("run", "-d", "--name", product, "--network", network, "--network-alias", "product",
               "-v", f"{volume}:/data", what)
        healthy = docker("run", "--rm", "--network", network, tools, "python", "-c", WAIT_FOR_HEALTH,
                         "http://product:8080/healthz", check=False).returncode == 0
        if not healthy:
            notes.append(f"The service did not answer /healthz within {HEALTH_SECONDS} seconds of starting.")
        return healthy

    def stop():
        logs = docker("logs", product, check=False)
        if logs.returncode == 0:
            with open(work / "service.log", "ab") as log:
                log.write(logs.stdout + b"\n----- stopped -----\n")
        docker("rm", "-f", product, check=False)

    def phase(which):
        (work / f"{which}.log").write_bytes(pytest(f"--phase={which}", f"--results=/state/{which}.json"))
        results = state / f"{which}.json"
        if results.exists():
            outcomes.update({outcome["check"]: outcome for outcome in json.loads(results.read_text())["checks"]})

    pytest("--inventory=/state/inventory.json", networked=False)
    inventory = json.loads((state / "inventory.json").read_text())
    phases = {entry["phase"] for entry in inventory}
    docker("network", "create", "--internal", network)
    docker("volume", "create", volume)
    try:
        if "before_upgrade" in phases:
            if previous_image is None:
                notes.append("There is no build from the previous Step to upgrade from.")
            elif serve(previous_image):
                phase("before_upgrade")
            stop()
        if image is None:
            notes.append("The commit did not build.")
        elif serve(image):
            for which in ("after_upgrade", "main"):
                if which in phases:
                    phase(which)
            stop()
            if "after_restart" in phases and serve(image):
                phase("after_restart")
    finally:
        stop()
        docker("volume", "rm", "-f", volume, check=False)
        docker("network", "rm", network, check=False)

    checks = []
    for entry in inventory:
        outcome = outcomes.get(entry["check"], {"passed": False, "why": "did not run"})
        checks.append({**entry, "passed": outcome["passed"], **({"why": outcome["why"]} if "why" in outcome else {})})
    return {"checks": checks, "notes": notes}


def failing_requirements(record):
    return sorted({requirement for entry in record["checks"] if not entry["passed"] for requirement in entry["requirements"]})
