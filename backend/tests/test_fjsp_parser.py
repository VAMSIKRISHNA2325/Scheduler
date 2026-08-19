"""Parser tests for the vendored Brandimarte MK03 flexible job-shop instance."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.research.fjsp.parser import FjspParseError, parse_fjsp

MK03_PATH = Path(__file__).resolve().parents[1] / "research" / "datasets" / "mk03" / "mk03.txt"


def _mk03_text() -> str:
    return MK03_PATH.read_text(encoding="utf-8")


def test_mk03_parses_to_the_independently_verified_dimensions() -> None:
    instance = parse_fjsp(_mk03_text(), name="mk03")

    assert instance.declared_job_count == 15
    assert instance.declared_machine_count == 8
    assert len(instance.jobs) == 15
    assert instance.operation_count == 150
    assert instance.alternative_count == 451
    assert instance.referenced_machine_indexes == frozenset(range(8))
    assert [len(job.operations) for job in instance.jobs] == [10] * 15


def test_mk03_processing_times_are_within_the_verified_range() -> None:
    instance = parse_fjsp(_mk03_text(), name="mk03")
    times = [
        alternative.processing_minutes
        for job in instance.jobs
        for operation in job.operations
        for alternative in operation.alternatives
    ]
    assert min(times) == 1
    assert max(times) == 19


def test_mk03_source_sha256_is_stable_across_parses() -> None:
    text = _mk03_text()
    first = parse_fjsp(text, name="mk03")
    second = parse_fjsp(text, name="mk03")
    assert first.source_sha256 == second.source_sha256
    assert len(first.source_sha256) == 64


def test_alternative_histogram_matches_the_verified_distribution() -> None:
    instance = parse_fjsp(_mk03_text(), name="mk03")
    histogram: dict[int, int] = {}
    for job in instance.jobs:
        for operation in job.operations:
            count = len(operation.alternatives)
            histogram[count] = histogram.get(count, 0) + 1
    assert histogram == {1: 20, 2: 48, 3: 18, 4: 39, 5: 25}


def test_truncated_file_raises_with_a_line_number() -> None:
    with pytest.raises(FjspParseError) as excinfo:
        parse_fjsp("2 2\n2\n1 0 5\n1", name="truncated")
    assert excinfo.value.line_number is not None


def test_trailing_tokens_after_declared_jobs_are_rejected() -> None:
    with pytest.raises(FjspParseError, match="unexpected token"):
        parse_fjsp("1 1\n1\n1 0 5\n99", name="surplus")


def test_job_count_mismatch_is_a_truncation_error() -> None:
    with pytest.raises(FjspParseError):
        parse_fjsp("2 1\n1\n1 0 5\n", name="short")


def test_non_integer_token_is_rejected_with_context() -> None:
    with pytest.raises(FjspParseError, match="operation count"):
        parse_fjsp("1 1\nX\n", name="bad-token")


def test_zero_alternatives_is_rejected() -> None:
    with pytest.raises(FjspParseError, match="alternatives"):
        parse_fjsp("1 1\n1\n0\n", name="zero-alt")


def test_machine_index_out_of_declared_range_is_rejected() -> None:
    with pytest.raises(FjspParseError, match="outside the declared range"):
        parse_fjsp("1 1\n1\n1\n1 5\n", name="bad-machine")


def test_non_positive_processing_time_is_rejected() -> None:
    with pytest.raises(FjspParseError, match="non-positive"):
        parse_fjsp("1 1\n1\n1\n0 0\n", name="zero-time")


def test_duplicate_machine_within_one_operation_is_rejected() -> None:
    with pytest.raises(FjspParseError, match="repeats machine"):
        parse_fjsp("1 2\n1\n2\n0 5 0 6\n", name="dup-machine")


def test_zero_declared_jobs_is_rejected() -> None:
    with pytest.raises(FjspParseError, match="job count"):
        parse_fjsp("0 1\n", name="zero-jobs")


def test_comments_and_blank_lines_are_ignored() -> None:
    text = "# header\n2 1\n\n1 # one op\n1\n0 5\n1\n1\n0 7\n"
    instance = parse_fjsp(text, name="commented")
    assert instance.declared_job_count == 2
    assert instance.operation_count == 2
