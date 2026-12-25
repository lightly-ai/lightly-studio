"""A pytest plugin that fails the run if a public member of the Python API has no HTTP test.

With the option `--check-http-coverage`, the plugin records the public methods and properties that
return without an error while a test uses `HttpTransport`. At the end of the run, each member must
be recorded or be in `EXEMPT_MEMBERS`. The check needs the full test suite.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Collection, Iterator, Mapping
from typing import Any

import pytest

from tests.http_coverage import public_members
from tests.http_coverage.public_members import PublicMember

CHECK_OPTION = "--check-http-coverage"

_DATABASE_ACCESS = "Gives access to the local database, and raises an error after `ls.connect()`."
EXEMPT_MEMBERS: Mapping[str, str] = {
    "Dataset.session": _DATABASE_ACCESS,
    "DatasetExport.to_coco_segmentation_masks": "Calls `to_coco_instance_segmentation`.",
    "Sample.get_object_session": _DATABASE_ACCESS,
    "Sample.sample_table": _DATABASE_ACCESS,
}
"""The members without an HTTP test, with the reason."""

_HOW_TO_FIX = (
    "Add a test with the fixture `both_transports`. If a member cannot work after `ls.connect()`,"
    " add it to `EXEMPT_MEMBERS` with the reason."
)
_WORKER_OUTPUT_KEY = "http_covered_members"

_PROBLEMS_KEY = pytest.StashKey[list[str]]()

_covered_keys: set[str] = set()


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the option that turns the check on."""
    parser.addoption(
        CHECK_OPTION, action="store_true", help="Fail if a public member has no HTTP test."
    )


def record_members(monkeypatch: pytest.MonkeyPatch) -> None:
    """Record each public member that returns, until the test ends."""
    for member in public_members.get_public_members():
        if member.key not in EXEMPT_MEMBERS:
            monkeypatch.setattr(member.owner, member.name, _recorded(member=member))


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any) -> None:
    """Collect the recorded members of a pytest-xdist worker."""
    worker_output = getattr(node, "workeroutput", {})
    _covered_keys.update(worker_output.get(_WORKER_OUTPUT_KEY, []))


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Send the recorded members to the main process, or check them there."""
    if hasattr(session.config, "workeroutput"):
        session.config.workeroutput[_WORKER_OUTPUT_KEY] = sorted(_covered_keys)
        return
    # A failed test records nothing, so the check would report members that have a test.
    if not session.config.getoption(CHECK_OPTION) or exitstatus != pytest.ExitCode.OK:
        return
    problems = find_problems(
        members=public_members.get_public_members(),
        covered_keys=_covered_keys,
        exempt_keys=EXEMPT_MEMBERS.keys(),
    )
    if problems:
        session.config.stash[_PROBLEMS_KEY] = problems
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    """Print the problems of the check."""
    problems = config.stash.get(_PROBLEMS_KEY, [])
    if problems:
        terminalreporter.section("HTTP coverage of the Python API")
        terminalreporter.write_line("\n".join([*problems, _HOW_TO_FIX]))


def find_problems(
    members: Collection[PublicMember], covered_keys: Collection[str], exempt_keys: Collection[str]
) -> list[str]:
    """Find the members without an HTTP test and the exempt keys that are not a member."""
    keys = {key for member in members for key in member.keys}
    without_test = keys.difference(covered_keys, exempt_keys)
    unknown = set(exempt_keys) - keys
    return [
        *(f"{key} has no HTTP test." for key in sorted(without_test)),
        *(
            f"{key} is in `EXEMPT_MEMBERS`, but it is not a public member."
            for key in sorted(unknown)
        ),
    ]


def _recorded(member: PublicMember) -> object:
    """Wrap a member so that each call that returns is recorded."""
    value = vars(member.owner)[member.name]
    if isinstance(value, property):
        setter = value.fset and _recorded_function(function=value.fset, key=member.setter_key)
        getter = value.fget and _recorded_function(function=value.fget, key=member.key)
        return property(fget=getter, fset=setter, fdel=value.fdel, doc=value.__doc__)
    if isinstance(value, (classmethod, staticmethod)):
        return type(value)(_recorded_function(function=value.__func__, key=member.key))
    return _recorded_function(function=value, key=member.key)


def _recorded_function(function: Callable[..., Any], key: str) -> Callable[..., Any]:
    @functools.wraps(function)
    def recorded_function(*args: Any, **kwargs: Any) -> Any:
        result = function(*args, **kwargs)
        if isinstance(result, Iterator):
            return _recorded_iterator(iterator=result, key=key)
        _covered_keys.add(key)
        return result

    return recorded_function


def _recorded_iterator(iterator: Iterator[Any], key: str) -> Iterator[Any]:
    """Record the member at the end of the loop, because a generator sends its requests there."""
    yield from iterator
    _covered_keys.add(key)
