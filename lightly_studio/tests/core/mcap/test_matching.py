from __future__ import annotations

from typing import Any

import pytest

from lightly_studio.core.mcap import matching

CANDIDATES_NS = [100, 200, 400]


class TestBuiltInMatch:
    def test_call__closest(self) -> None:
        match = matching.BuiltInMatch(kind="closest", max_diff_ns=20)
        assert match(210, CANDIDATES_NS) == 1
        assert match(190, CANDIDATES_NS) == 1
        assert match(250, CANDIDATES_NS) is None

    def test_call__latest_at_or_before(self) -> None:
        match = matching.BuiltInMatch(kind="latest_at_or_before", max_diff_ns=20)
        assert match(210, CANDIDATES_NS) == 1
        assert match(190, CANDIDATES_NS) is None

    def test_call__unknown_kind(self) -> None:
        # The type checker rejects an unknown kind, but a dataclass does not validate it.
        unknown_kind: Any = "unknown"
        match = matching.BuiltInMatch(kind=unknown_kind)
        with pytest.raises(ValueError, match=r"^Unknown sync rule kind 'unknown'\.$"):
            match(210, CANDIDATES_NS)


def test_closest() -> None:
    match = matching.closest()
    assert match(100, CANDIDATES_NS) == 0
    assert match(179, CANDIDATES_NS) == 1
    assert match(500, CANDIDATES_NS) == 2


def test_closest__returns_built_in_match() -> None:
    assert matching.closest(max_diff_ns=5) == matching.BuiltInMatch(kind="closest", max_diff_ns=5)


def test_closest__before_first_candidate() -> None:
    match = matching.closest()
    assert match(1, CANDIDATES_NS) == 0


def test_closest__tie_picks_earlier_candidate() -> None:
    match = matching.closest()
    assert match(150, CANDIDATES_NS) == 0


def test_closest__no_candidates() -> None:
    match = matching.closest()
    assert match(100, []) is None


def test_closest__within_max_diff() -> None:
    match = matching.closest(max_diff_ns=20)
    assert match(210, CANDIDATES_NS) == 1


def test_closest__outside_max_diff() -> None:
    match = matching.closest(max_diff_ns=20)
    assert match(250, CANDIDATES_NS) is None
    assert match(1_000, CANDIDATES_NS) is None
    assert match(0, CANDIDATES_NS) is None


def test_latest_at_or_before() -> None:
    match = matching.latest_at_or_before()
    assert match(100, CANDIDATES_NS) == 0
    assert match(199, CANDIDATES_NS) == 0
    assert match(200, CANDIDATES_NS) == 1
    assert match(500, CANDIDATES_NS) == 2


def test_latest_at_or_before__returns_built_in_match() -> None:
    assert matching.latest_at_or_before(max_diff_ns=5) == matching.BuiltInMatch(
        kind="latest_at_or_before", max_diff_ns=5
    )


def test_latest_at_or_before__before_first_candidate() -> None:
    match = matching.latest_at_or_before()
    assert match(99, CANDIDATES_NS) is None


def test_latest_at_or_before__no_candidates() -> None:
    match = matching.latest_at_or_before()
    assert match(100, []) is None


def test_latest_at_or_before__within_max_diff() -> None:
    match = matching.latest_at_or_before(max_diff_ns=20)
    assert match(220, CANDIDATES_NS) == 1


def test_latest_at_or_before__outside_max_diff() -> None:
    match = matching.latest_at_or_before(max_diff_ns=20)
    assert match(221, CANDIDATES_NS) is None
    assert match(1_000, CANDIDATES_NS) is None


def test_match_all() -> None:
    assert matching.match_all(queries_ns=[100, 179, 500], candidates_ns=CANDIDATES_NS) == [0, 1, 2]


def test_match_all__with_match_function() -> None:
    indices = matching.match_all(
        queries_ns=[210, 250],
        candidates_ns=CANDIDATES_NS,
        match=matching.closest(max_diff_ns=20),
    )
    assert indices == [1, None]


def test_match_all__no_queries() -> None:
    assert matching.match_all(queries_ns=[], candidates_ns=CANDIDATES_NS) == []


def test_match_all__no_candidates() -> None:
    assert matching.match_all(queries_ns=[100, 200], candidates_ns=[]) == [None, None]


def test_match_all_with_fallback__uses_primary_when_it_hits() -> None:
    matched = matching.match_all_with_fallback(
        primary_queries_ns=[100, 300],
        primary_candidates_ns=[300, 100],
        fallback_queries_ns=[1_000, 1_300],
        fallback_candidates_ns=[1_300, 1_000],
        match=matching.closest(max_diff_ns=20),
    )
    assert matched.indices == [1, 0]
    assert matched.n_fallback == 0


def test_match_all_with_fallback__fills_misses_from_fallback() -> None:
    matched = matching.match_all_with_fallback(
        primary_queries_ns=[100, 9_000],
        primary_candidates_ns=[100, 300],
        fallback_queries_ns=[1_000, 1_300],
        fallback_candidates_ns=[1_000, 1_300],
        match=matching.closest(max_diff_ns=20),
    )
    assert matched.indices == [0, 1]
    assert matched.n_fallback == 1


def test_match_all_with_fallback__miss_on_both_clocks() -> None:
    matched = matching.match_all_with_fallback(
        primary_queries_ns=[100, 9_000],
        primary_candidates_ns=[100, 300],
        fallback_queries_ns=[1_000, 9_000],
        fallback_candidates_ns=[1_000, 1_300],
        match=matching.closest(max_diff_ns=20),
    )
    assert matched.indices == [0, None]
    assert matched.n_fallback == 0


def test_match_all_with_fallback__query_length_mismatch() -> None:
    with pytest.raises(ValueError, match="query lists"):
        matching.match_all_with_fallback(
            primary_queries_ns=[100],
            primary_candidates_ns=[100],
            fallback_queries_ns=[100, 200],
            fallback_candidates_ns=[100],
        )


def test_match_all_with_fallback__candidate_length_mismatch() -> None:
    with pytest.raises(ValueError, match="candidate lists"):
        matching.match_all_with_fallback(
            primary_queries_ns=[100],
            primary_candidates_ns=[100],
            fallback_queries_ns=[100],
            fallback_candidates_ns=[100, 200],
        )
