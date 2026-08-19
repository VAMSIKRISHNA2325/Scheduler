"""Stable seed derivation and documented processing-time samplers."""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

from app.domain.enums import ProcessingDistribution
from app.domain.models import SimulationConfiguration

SEED_DERIVATION = "SHA256(baseSeed:replication:stream), first 32 unsigned bits"


def derive_seed(base_seed: int, replication: int, stream: str) -> int:
    payload = f"{base_seed}:{replication}:{stream}".encode()
    return int.from_bytes(hashlib.sha256(payload).digest()[:4], "big")


@dataclass(frozen=True, slots=True)
class ReplicationSeeds:
    replication_seed: int
    processing_seed: int
    rework_seed: int
    breakdown_seed: int


def replication_seeds(base_seed: int, replication: int) -> ReplicationSeeds:
    return ReplicationSeeds(
        replication_seed=derive_seed(base_seed, replication, "replication"),
        processing_seed=derive_seed(base_seed, replication, "processing"),
        rework_seed=derive_seed(base_seed, replication, "rework"),
        breakdown_seed=derive_seed(base_seed, replication, "breakdown"),
    )


def _round_positive(value: float) -> int:
    return max(1, math.floor(value + 0.5))


def sample_processing_minutes(
    nominal_minutes: int,
    configuration: SimulationConfiguration,
    generator: random.Random,
) -> int:
    distribution = configuration.processing_distribution
    if distribution == ProcessingDistribution.DETERMINISTIC:
        return nominal_minutes
    if distribution == ProcessingDistribution.TRIANGULAR:
        minimum = nominal_minutes * configuration.triangular_min_factor_bp / 10_000
        mode = nominal_minutes * configuration.triangular_mode_factor_bp / 10_000
        maximum = nominal_minutes * configuration.triangular_max_factor_bp / 10_000
        return _round_positive(generator.triangular(minimum, maximum, mode))
    coefficient_of_variation = configuration.processing_cv_bp / 10_000
    variance_log = math.log1p(coefficient_of_variation**2)
    sigma = math.sqrt(variance_log)
    mu = math.log(nominal_minutes) - variance_log / 2
    return _round_positive(generator.lognormvariate(mu, sigma))


def sample_rework_minutes(
    nominal_processing_minutes: int,
    configuration: SimulationConfiguration,
    generator: random.Random,
) -> int:
    if generator.randrange(10_000) >= configuration.rework_probability_bp:
        return 0
    return _round_positive(
        nominal_processing_minutes * configuration.rework_duration_factor_bp / 10_000
    )
