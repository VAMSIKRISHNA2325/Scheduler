"""Parser for the SchedulingLab/fjsp-instances flexible job-shop text format.

Grammar (see https://github.com/SchedulingLab/fjsp-instances#file-format):

    <jobs> <machines>
    for each job:
        <n_operations>
        for each operation:
            <n_alternatives>
            for each alternative: <machine_index> <processing_time>

Machine indexes are zero-based. Values are whitespace-separated and may wrap
across physical lines; only the token stream matters for parsing, but line
numbers are tracked so parse errors are locatable in the source file.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


class FjspParseError(ValueError):
    """A malformed or inconsistent FJSP instance file."""

    def __init__(
        self,
        message: str,
        *,
        line_number: int | None = None,
        token_index: int | None = None,
    ) -> None:
        self.line_number = line_number
        self.token_index = token_index
        located = message
        if line_number is not None:
            located = f"{message} (line {line_number})"
        super().__init__(located)


@dataclass(frozen=True, slots=True)
class FjspAlternative:
    machine_index: int
    processing_minutes: int


@dataclass(frozen=True, slots=True)
class FjspOperation:
    job_index: int
    sequence_no: int
    alternatives: tuple[FjspAlternative, ...]


@dataclass(frozen=True, slots=True)
class FjspJob:
    index: int
    operations: tuple[FjspOperation, ...]


@dataclass(frozen=True, slots=True)
class FjspInstance:
    name: str
    declared_job_count: int
    declared_machine_count: int
    jobs: tuple[FjspJob, ...]
    source_sha256: str

    @property
    def operation_count(self) -> int:
        return sum(len(job.operations) for job in self.jobs)

    @property
    def alternative_count(self) -> int:
        return sum(len(operation.alternatives) for job in self.jobs for operation in job.operations)

    @property
    def referenced_machine_indexes(self) -> frozenset[int]:
        return frozenset(
            alternative.machine_index
            for job in self.jobs
            for operation in job.operations
            for alternative in operation.alternatives
        )


class _TokenStream:
    """Whitespace-tokenised source text with per-token line numbers."""

    def __init__(self, text: str) -> None:
        tokens: list[tuple[str, int]] = []
        for line_number, raw_line in enumerate(text.splitlines(), start=1):
            content = raw_line.split("#", 1)[0].split("//", 1)[0]
            tokens.extend((token, line_number) for token in content.split())
        self._tokens = tokens
        self._position = 0

    @property
    def exhausted(self) -> bool:
        return self._position >= len(self._tokens)

    @property
    def remaining(self) -> int:
        return len(self._tokens) - self._position

    @property
    def current_line(self) -> int | None:
        return self._current_line()

    def _current_line(self) -> int | None:
        if self._tokens:
            index = min(self._position, len(self._tokens) - 1)
            return self._tokens[index][1]
        return None

    def next_int(self, *, context: str) -> int:
        if self.exhausted:
            raise FjspParseError(
                f"Unexpected end of file while reading {context}.",
                line_number=self._current_line(),
                token_index=self._position,
            )
        raw, line_number = self._tokens[self._position]
        self._position += 1
        try:
            return int(raw)
        except ValueError as exc:
            raise FjspParseError(
                f"Expected an integer for {context}, found {raw!r}.",
                line_number=line_number,
                token_index=self._position - 1,
            ) from exc


def parse_fjsp(text: str, *, name: str) -> FjspInstance:
    """Parse a flexible job-shop instance in the SchedulingLab text format."""
    stream = _TokenStream(text)
    declared_job_count = stream.next_int(context="job count")
    declared_machine_count = stream.next_int(context="machine count")
    if declared_job_count <= 0:
        raise FjspParseError(f"Declared job count must be positive, found {declared_job_count}.")
    if declared_machine_count <= 0:
        raise FjspParseError(
            f"Declared machine count must be positive, found {declared_machine_count}."
        )

    jobs: list[FjspJob] = []
    for job_index in range(1, declared_job_count + 1):
        operation_count = stream.next_int(context=f"job {job_index} operation count")
        if operation_count <= 0:
            raise FjspParseError(
                f"Job {job_index} declares {operation_count} operations; expected at least one."
            )
        operations: list[FjspOperation] = []
        for sequence_no in range(1, operation_count + 1):
            alternative_count = stream.next_int(
                context=f"job {job_index} operation {sequence_no} alternative count"
            )
            if alternative_count <= 0:
                raise FjspParseError(
                    f"Job {job_index} operation {sequence_no} declares "
                    f"{alternative_count} alternatives; expected at least one."
                )
            alternatives: list[FjspAlternative] = []
            seen_machines: set[int] = set()
            for _ in range(alternative_count):
                machine_index = stream.next_int(
                    context=f"job {job_index} operation {sequence_no} machine index"
                )
                processing_minutes = stream.next_int(
                    context=f"job {job_index} operation {sequence_no} processing time"
                )
                if not 0 <= machine_index < declared_machine_count:
                    raise FjspParseError(
                        f"Job {job_index} operation {sequence_no} references machine "
                        f"{machine_index}, outside the declared range "
                        f"[0, {declared_machine_count})."
                    )
                if processing_minutes <= 0:
                    raise FjspParseError(
                        f"Job {job_index} operation {sequence_no} machine {machine_index} "
                        f"has non-positive processing time {processing_minutes}."
                    )
                if machine_index in seen_machines:
                    raise FjspParseError(
                        f"Job {job_index} operation {sequence_no} repeats machine "
                        f"{machine_index} across two alternatives."
                    )
                seen_machines.add(machine_index)
                alternatives.append(
                    FjspAlternative(
                        machine_index=machine_index, processing_minutes=processing_minutes
                    )
                )
            operations.append(
                FjspOperation(
                    job_index=job_index,
                    sequence_no=sequence_no,
                    alternatives=tuple(alternatives),
                )
            )
        jobs.append(FjspJob(index=job_index, operations=tuple(operations)))

    if not stream.exhausted:
        raise FjspParseError(
            f"{stream.remaining} unexpected token(s) remain after the declared "
            f"{declared_job_count} jobs; the file may declare more jobs than it contains "
            "or the grammar was mis-parsed.",
            line_number=stream.current_line,
        )

    return FjspInstance(
        name=name,
        declared_job_count=declared_job_count,
        declared_machine_count=declared_machine_count,
        jobs=tuple(jobs),
        source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
