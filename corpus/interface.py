"""Writes the openapi.yaml of every Step of a Scenario from the Scenario's interface.tagged.yaml.

    python corpus/interface.py corpus/booking-large

The tagged file is the interface of all Steps in one. A line ending in #@N+ is kept from the Nth
Step on, one ending in #@-N up to the Nth, and one ending in #@=N in the Nth only.
"""

import pathlib
import re
import sys
import tomllib

TAG = re.compile(r"\s+#@(=|-)?(\d+)(\+)?$")


def kept(line, step):
    found = TAG.search(line)
    if not found:
        return line
    only, number, onward = found[1], int(found[2]), found[3]
    holds = step >= number if onward else step <= number if only == "-" else step == number
    return line[:found.start()] if holds else None


def main(scenario_dir):
    scenario_dir = pathlib.Path(scenario_dir)
    tagged = (scenario_dir / "interface.tagged.yaml").read_text().splitlines()
    for step, entry in enumerate(tomllib.loads((scenario_dir / "scenario.toml").read_text())["steps"], 1):
        lines = [line for line in (kept(line, step) for line in tagged) if line is not None]
        (scenario_dir / entry["material"] / "openapi.yaml").write_text("\n".join(lines).replace("VERSION", str(step)) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
