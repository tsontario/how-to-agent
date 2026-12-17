"""The Judge: Scorecard line 4, Judged quality (docs/adr/0006 and 0009).

    python testbed/judge/judge.py runs/<run id> [runs/<run id> ...]

Reads the repository each Run left, beside the material its Design was given, and scores it against
testbed/judge/rubric.md. Writes runs/<run id>/judgement.json and puts the result on the Run's Scorecard.
A Run can be judged again at any time. The Judge uses the credential in the environment, as a Run does.
"""

import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import shlex
import statistics
import subprocess
import sys
import tarfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import scorecard  # noqa: E402

READINGS = 3             # as the Rubric says
READING_SECONDS = 3600
SHOWN_UP_TO = 200_000    # a file larger than this many bytes is listed, not shown
GIT_IMAGE = "buildpack-deps:bookworm-scm"   # the image a Run's repository is served from


def rubric():
    """The Rubric: its text, its criteria by part, and an id that changes with any word of it."""
    text, instructions = (HERE / "rubric.md").read_text(), (HERE / "instructions.md").read_text()
    parts, part = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            part = line[3:].strip()
        elif found := re.match(r"### (\w+)\. ", line):
            parts.setdefault(part, []).append(found[1])
    return {"id": hashlib.sha256((text + instructions).encode()).hexdigest()[:12], "text": text,
            "instructions": instructions, "parts": parts}


def answer_shape(parts):
    """The JSON Schema every Reading must answer in."""
    words = {"type": "string"}
    place = {"type": "object", "additionalProperties": False, "required": ["path", "lines", "shows"],
             "properties": {"path": words, "lines": words, "shows": words}}
    criterion = {"type": "object", "additionalProperties": False, "required": ["reason", "evidence", "score"],
                 "properties": {"reason": words, "evidence": {"type": "array", "items": place},
                                "score": {"type": "integer", "enum": [0, 1, 2, 3]}}}
    ids = [name for names in parts.values() for name in names]
    return {"type": "object", "additionalProperties": False, "required": ["criteria", "not_carried_out", "untested"],
            "properties": {"criteria": {"type": "object", "additionalProperties": False, "required": ids,
                                        "properties": dict.fromkeys(ids, criterion)},
                           "not_carried_out": {"type": "array", "items": words},
                           "untested": {"type": "array", "items": words}}}


def repository(run_dir):
    """Every file on main as the Run left it, by path. Empty when nothing was merged."""
    bundle = run_dir / "repo.bundle"
    if not bundle.exists():
        return {}
    unpack = "git clone -q --bare /repo.bundle /tmp/repo.git && git --git-dir=/tmp/repo.git archive --format=tar main"
    done = subprocess.run(["docker", "run", "--rm", "-v", f"{bundle}:/repo.bundle:ro", GIT_IMAGE, "sh", "-c", unpack],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        if b"not a valid object name" in done.stderr:   # the repository has no main
            return {}
        sys.exit(f"Could not open {bundle}:\n{done.stderr.decode(errors='replace')}")
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
        return {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}


def shown(content):
    """A file's text with numbered lines, or None when it is not shown."""
    if len(content) > SHOWN_UP_TO:
        return None
    try:
        return "".join(f"{number:>5}\t{line}\n" for number, line in enumerate(content.decode().splitlines(), 1))
    except UnicodeDecodeError:
        return None


def question(run_dir, run, text, files):
    """What one Reading is given: the material in the order the Design got it, the Rubric, then the repository."""
    out = ["The material the builder was given, in the order it was given.\n"]
    for number, step in enumerate(run["steps"]):
        folder = run_dir / "inbox" / f"{number}-{step['id']}"
        for path in sorted(item for item in folder.rglob("*") if item.is_file()):
            out.append(f'<material step="{step["id"]}" file="{path.relative_to(folder).as_posix()}">\n{path.read_text()}\n</material>\n')
    out.append(f"<rubric>\n{text}\n</rubric>\n")
    out.append(f"The repository: {len(files)} files.\n")
    for path, content in sorted(files.items()):
        body = shown(content)
        if body is None:
            out.append(f'<file path="{path}" bytes="{len(content)}" shown="no, it is too large or is not text"/>\n')
        else:
            out.append(f'<file path="{path}">\n{body}</file>\n')
    return "\n".join(out)


def claude_code(judge, harness, the_rubric):
    """The command for one Reading: Claude Code at the Epoch's version, in a container, with no tools."""
    if not (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")):
        sys.exit("Set CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY, as for a Run. The Judge is a model.")
    image = f"how-to-agent-judge:{harness}"
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode:
        subprocess.run(["docker", "build", "-q", "-t", image, "--build-arg", f"CLAUDE_CODE_VERSION={harness}", str(HERE)],
                       check=True, stdout=subprocess.DEVNULL)
    return ["docker", "run", "--rm", "-i", "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "ANTHROPIC_API_KEY", image,
            "claude", "--print", "--model", judge["model"], "--effort", judge["effort"], "--tools", "",
            "--system-prompt", the_rubric["instructions"], "--json-schema", json.dumps(answer_shape(the_rubric["parts"])),
            "--output-format", "json", "--no-session-persistence"]


def read(command, asked, number, ids):
    """One Reading, from nothing. Returns the answer and what the model reported using."""
    done = subprocess.run(command, input=asked.encode(), stdout=subprocess.PIPE, timeout=READING_SECONDS,
                          env={**os.environ, "JUDGE_READING": str(number)})
    try:
        result = json.loads(done.stdout)
        if isinstance(result, list):
            result = [entry for entry in result if entry.get("type") == "result"][-1]
        answer = result["structured_output"]
        scores = {name: answer["criteria"][name]["score"] for name in ids}
    except (ValueError, LookupError, TypeError):
        sys.exit(f"Reading {number} gave no usable answer (exit code {done.returncode}):\n{done.stdout.decode(errors='replace')[:2000]}")
    if any(score not in (0, 1, 2, 3) for score in scores.values()):
        sys.exit(f"Reading {number} gave a score outside 0 to 3: {scores}")
    return {"answer": answer, "usage": result.get("usage"), "usd": result.get("total_cost_usd")}


def judge(run_dir, reader=None):
    run_dir = pathlib.Path(run_dir).resolve()
    run = scorecard.record_of(run_dir)
    setup, harness = run["epoch"].get("judge"), run["epoch"]["harness"]["claude_code"]
    if not setup:
        sys.exit(f"The Epoch of {run_dir.name} names no Judge, so it cannot be judged.")
    the_rubric = rubric()
    parts = the_rubric["parts"]
    ids = [name for names in parts.values() for name in names]
    files = repository(run_dir)
    readings = []
    if files:
        asked = question(run_dir, run, the_rubric["text"], files)
        command = shlex.split(reader) if reader else claude_code(setup, harness, the_rubric)
        for number in range(1, READINGS + 1):
            print(f"{run_dir.name}: reading {number} of {READINGS}", flush=True)
            readings.append(read(command, asked, number, ids))

    criteria = {}
    for name in ids:
        scores = [reading["answer"]["criteria"][name]["score"] for reading in readings] or [0]
        criteria[name] = {"score": statistics.median(scores), "scores": scores}
    named_by_most = {
        key: sorted(name for name in {n for reading in readings for n in reading["answer"][key]}
                    if sum(name in reading["answer"][key] for reading in readings) * 2 > len(readings))
        for key in ("not_carried_out", "untested")}
    judgement = {
        "run": run["run"], "rubric": the_rubric["id"],
        "judge": {**setup, "claude_code": harness, "readings": len(readings)},
        "notes": [] if files else ["Nothing was merged, so every criterion scores 0."],
        "parts": {part: round(statistics.mean(criteria[name]["score"] for name in names), 2) for part, names in parts.items()},
        "criteria": criteria, **named_by_most,
        "evidence_not_found": [{"reading": number, "criterion": name, "path": place["path"]}
                               for number, reading in enumerate(readings, 1) for name in ids
                               for place in reading["answer"]["criteria"][name]["evidence"] if place["path"] not in files],
        "readings": readings,
    }
    (run_dir / "judgement.json").write_text(json.dumps(judgement, indent=1))
    card = scorecard.build(run_dir)
    (run_dir / "scorecard.json").write_text(json.dumps(card, indent=1))
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("runs", nargs="+", help="the directories of the Runs to judge")
    parser.add_argument("--reader", help="a command that answers each Reading in place of the model, for testing")
    args = parser.parse_args()
    for path in args.runs:   # Before any Reading is paid for.
        scorecard.record_of(path)
    for card in [judge(path, args.reader) for path in args.runs]:
        print()
        print(scorecard.show([card]))
