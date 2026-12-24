from __future__ import annotations

from pytest_mock import MockerFixture

from lightly_studio.core.sample import Sample
from tests.http_coverage import http_coverage_plugin, public_members
from tests.http_coverage.public_members import PublicMember


def test_get_public_members() -> None:
    members = public_members.get_public_members()

    keys = [key for member in members for key in member.keys]
    assert len(keys) == len(set(keys))
    # A method, an operator, a class method, an inherited property and a setter.
    assert {
        "DatasetQuery.add_tag",
        "Dataset.__iter__",
        "McapDataset.load",
        "Sample.tags",
        "Sample.tags (set)",
    } <= set(keys)
    assert not any("._" in key.replace(".__", ".") for key in keys)


def test_recorded_function__iterator(mocker: MockerFixture) -> None:
    covered_keys = mocker.patch.object(http_coverage_plugin, "_covered_keys", set())
    recorded_iter = http_coverage_plugin._recorded_function(function=iter, key="Dataset.__iter__")

    iterator = recorded_iter([1, 2])

    assert covered_keys == set()
    assert list(iterator) == [1, 2]
    assert covered_keys == {"Dataset.__iter__"}


def test_find_problems() -> None:
    tags = PublicMember(owner=Sample, name="tags")
    add_tag = PublicMember(owner=Sample, name="add_tag")
    remove_tag = PublicMember(owner=Sample, name="remove_tag")

    problems = http_coverage_plugin.find_problems(
        members=[tags, add_tag, remove_tag],
        covered_keys=["Sample.tags", "Sample.add_tag"],
        exempt_keys=["Sample.remove_tag", "Sample.old"],
    )

    assert problems == [
        "Sample.tags (set) has no HTTP test.",
        "Sample.old is in `EXEMPT_MEMBERS`, but it is not a public member.",
    ]
