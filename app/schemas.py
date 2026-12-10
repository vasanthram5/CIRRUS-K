from typing import Any

from pydantic import BaseModel, Field


class CandidateInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parameters: dict[str, Any] = Field(default_factory=dict)


class BatchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    candidates: list[CandidateInput] = Field(min_length=1, max_length=1000)
    scheduler: str | None = None
    pruning_enabled: bool = False
    pruning_threshold: float = Field(default=0.25, ge=0, le=1)
    synthetic_duration_seconds: float = Field(default=0.03, ge=0, le=3600)
    fail_first_attempts: int = Field(default=0, ge=0, le=20)


class WorkerRegistration(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    cpu_capacity: float = Field(gt=0)
    memory_mb: int = Field(gt=0)
    tools: list[str] = Field(default_factory=lambda: ["synthetic"])
    max_concurrency: int = Field(default=1, gt=0, le=256)
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkerHeartbeat(BaseModel):
    healthy: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
