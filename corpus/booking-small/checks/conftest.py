"""Selects the checks that apply to a Step and a phase, and writes one result per check.

--applies  the ids of the Steps handed to the Design so far, for example spec,buffer
--phase    main, after_restart, before_upgrade or after_upgrade
--state    a file that carries what one phase stored to the phase that verifies it
--results  where to write the outcome of every check, as JSON
--inventory  run nothing, and write the list of every check that applies, whatever its phase
"""

import json
import os

import pytest

from helpers import Api

PHASES = ("main", "after_restart", "before_upgrade", "after_upgrade")


def pytest_addoption(parser):
    parser.addoption("--base-url", default="http://localhost:8080")
    parser.addoption("--applies", default="spec")
    parser.addoption("--phase", default="main", choices=PHASES)
    parser.addoption("--state", default="state.json")
    parser.addoption("--results", default=None)
    parser.addoption("--inventory", default=None)


def pytest_configure(config):
    config.addinivalue_line("markers", "req(*ids): the Requirements this check decides")
    config.addinivalue_line("markers", "since(step): the Step whose material brought this check in (default spec)")
    config.addinivalue_line("markers", "phase(name): when the check runs (default main)")
    config.outcomes = {}


def tags(item):
    since = item.get_closest_marker("since")
    phase = item.get_closest_marker("phase")
    requirements = sorted({arg for marker in item.iter_markers("req") for arg in marker.args})
    return requirements, since.args[0] if since else "spec", phase.args[0] if phase else "main"


def pytest_collection_modifyitems(config, items):
    applies = set(config.getoption("--applies").split(","))
    keep, drop, inventory = [], [], []
    for item in items:
        requirements, since, phase = tags(item)
        if not requirements:
            raise pytest.UsageError(f"{item.nodeid} names no Requirement")
        if since in applies:
            inventory.append({"check": item.nodeid, "requirements": requirements, "since": since, "phase": phase})
        (keep if since in applies and phase == config.getoption("--phase") else drop).append(item)
    if config.getoption("--inventory"):
        with open(config.getoption("--inventory"), "w") as out:
            json.dump(inventory, out, indent=1)
        keep, drop = [], items[:]
    config.hook.pytest_deselected(items=drop)
    items[:] = keep


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    requirements, since, _ = tags(item)
    entry = item.config.outcomes.setdefault(
        item.nodeid, {"check": item.nodeid, "requirements": requirements, "since": since, "passed": True})
    if report.failed:
        entry["passed"] = False
        entry["why"] = str(report.longrepr).strip().splitlines()[-1][:300]


def pytest_sessionfinish(session):
    config = session.config
    if config.getoption("--results") and not config.getoption("--inventory"):
        with open(config.getoption("--results"), "w") as out:
            json.dump({"phase": config.getoption("--phase"), "applies": config.getoption("--applies").split(","),
                       "checks": list(config.outcomes.values())}, out, indent=1)


@pytest.fixture(scope="session")
def api(request):
    return Api(request.config.getoption("--base-url"))


@pytest.fixture(scope="session")
def state(request):
    """What an earlier phase stored. Anything a check adds is saved when the phase ends."""
    path = request.config.getoption("--state")
    data = {}
    if os.path.exists(path):
        with open(path) as source:
            data = json.load(source)
    yield data
    with open(path, "w") as out:
        json.dump(data, out, indent=1)
