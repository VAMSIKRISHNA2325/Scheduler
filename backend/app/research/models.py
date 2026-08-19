"""Validated configuration models for reproducible offline experiments."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.domain.enums import ObjectiveMode, ScheduleAlgorithm
from app.domain.models import ContractModel, Disruption, SimulationConfiguration


class ScenarioDefinition(ContractModel):
    id: str = Field(min_length=1, max_length=80)
    order_load: int | None = Field(default=None, gt=0, le=50)
    due_tightness: Literal["tight", "medium", "loose"] = "medium"
    queue_allowance_minutes: int = Field(default=60, ge=0)
    worker_availability_bp: int = Field(default=10_000, gt=0, le=10_000)


class MethodDefinition(ContractModel):
    name: str = Field(min_length=1, max_length=80)
    algorithm: ScheduleAlgorithm
    objective_mode: ObjectiveMode | None = None

    @model_validator(mode="after")
    def optimizer_requires_mode(self) -> MethodDefinition:
        if self.algorithm == ScheduleAlgorithm.CP_SAT and self.objective_mode is None:
            raise ValueError("CP_SAT experiment method requires objectiveMode.")
        return self


class ExperimentConfiguration(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    experiment_id: str = Field(min_length=1, max_length=120)
    base_problem: str = Field(min_length=1)
    base_seed: int = Field(default=12_345, ge=0, le=4_294_967_295)
    solver_time_limit_seconds: int = Field(default=5, ge=1, le=50)
    solver_search_workers: int = Field(default=1, ge=1, le=8)
    scenarios: tuple[ScenarioDefinition, ...] = Field(min_length=1)
    methods: tuple[MethodDefinition, ...] = Field(min_length=1)
    simulation: SimulationConfiguration

    @model_validator(mode="after")
    def identifiers_are_unique(self) -> ExperimentConfiguration:
        if len({item.id for item in self.scenarios}) != len(self.scenarios):
            raise ValueError("Scenario IDs must be unique.")
        if len({item.name for item in self.methods}) != len(self.methods):
            raise ValueError("Method names must be unique.")
        return self


class RepairScenarioDefinition(ContractModel):
    id: str = Field(min_length=1, max_length=80)
    source_order_load: int = Field(default=30, gt=0, le=50)
    disruption: Disruption


class RepairExperimentConfiguration(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    experiment_id: str = Field(min_length=1, max_length=120)
    base_problem: Literal["builtin://target"] = "builtin://target"
    solver_time_limit_seconds: int = Field(default=3, ge=1, le=50)
    solver_search_workers: int = Field(default=1, ge=1, le=8)
    comparison_tolerance_bp: int = Field(default=1_000, ge=0, le=10_000)
    scenarios: tuple[RepairScenarioDefinition, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def scenario_identifiers_are_unique(self) -> RepairExperimentConfiguration:
        if len({item.id for item in self.scenarios}) != len(self.scenarios):
            raise ValueError("Repair scenario IDs must be unique.")
        return self
