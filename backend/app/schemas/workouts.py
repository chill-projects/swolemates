from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.workouts import SetType, WorkoutType


class SetIn(BaseModel):
    set_type: str = "reps"
    weight: Decimal | None = None
    reps: int | None = None
    work_seconds: int | None = None
    is_warmup: bool = False


class ExerciseEntryIn(BaseModel):
    exercise: str
    sets: list[SetIn] = Field(min_length=1)
    notes: str | None = None
    next_time_note: str | None = None
    muscle_group: str | None = None


class LogWorkoutRequest(BaseModel):
    exercises: list[ExerciseEntryIn] = Field(min_length=1)
    title: str | None = None
    notes: str | None = None
    logged_at: datetime | None = None


class LogActivityRequest(BaseModel):
    activity_type: str
    duration_minutes: int
    title: str | None = None
    notes: str | None = None
    logged_at: datetime | None = None


class StartWorkoutRequest(BaseModel):
    exercises: list[str] | None = None
    template_id: UUID | None = None
    planned_id: UUID | None = None


class LogSetRequest(BaseModel):
    exercise: str
    reps: int | None = None
    weight: Decimal | None = None
    set_type: str = "reps"
    work_seconds: int | None = None
    is_warmup: bool = False
    sets: int = 1
    note: str | None = None
    continue_session: bool | None = None


class FinishWorkoutRequest(BaseModel):
    notes: str | None = None


class SetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    set_number: int
    set_type: SetType
    is_warmup: bool
    weight: Decimal | None
    reps: int | None
    work_seconds: int | None


class LastTimeSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weight: Decimal | None
    reps: int | None


class LastTimeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sets: list[LastTimeSetOut]
    note: str | None


class TargetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sets: int
    reps: int | None
    seconds: int | None
    weight: Decimal | None


class ProgressionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Literal["progressing", "holding", "dipped", "plateau"]
    message: str


class ExerciseEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    exercise_id: UUID
    exercise_name: str | None
    notes: str | None
    next_time_note: str | None
    sets: list[SetOut]
    superset_group: int | None = None
    last_time: LastTimeOut | None = None
    progression: ProgressionOut | None = None
    target: TargetOut | None = None


class CelebrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    exercise_name: str
    kind: str
    value: Decimal
    previous: Decimal | None


class StreakOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weeks: int
    this_week: int
    target: int


class MuscleCoverageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    muscle: str
    score: float
    level: str


class WorkoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workout_type: WorkoutType
    activity_type: str | None
    duration_minutes: int | None
    title: str | None
    notes: str | None
    started_at: datetime
    completed_at: datetime | None
    exercises: list[ExerciseEntryOut]
    resumed: bool = False
    celebrations: list[CelebrationOut] = []
    streak: StreakOut | None = None
    calories_burned: Decimal | None = None
    calories_source: str | None = None


class LogSetResponse(BaseModel):
    workout: WorkoutOut | None = None
    needs_clarification: str | None = None


class WorkoutGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    superset_group: int | None
    is_superset: bool
    exercises: list[ExerciseEntryOut]


class WorkoutLiveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    started_at: datetime
    completed_at: datetime | None
    notes: str | None
    groups: list[WorkoutGroupOut]
    summary: str
    celebrations: list[CelebrationOut] = []
    streak: StreakOut | None = None
    muscle_coverage: list[MuscleCoverageOut] = []


class UpdateWorkoutEntryRequest(BaseModel):
    action: str
    exercise: str | None = None
    workout_exercise_id: UUID | None = None
    workout_set_id: UUID | None = None
    superset_with: UUID | None = None
    order: list[UUID] | None = None
    note: str | None = None


class SetUpdateIn(BaseModel):
    """Only fields actually sent change (`exclude_unset`), so `null` vs omitted matter."""

    set_number: int = Field(ge=1)
    weight: Decimal | None = None
    reps: int | None = None
    work_seconds: int | None = None
    is_warmup: bool | None = None
    delete: bool | None = None


class ExerciseUpdateIn(BaseModel):
    exercise: str
    notes: str | None = None
    next_time_note: str | None = None
    sets: list[SetUpdateIn] = []


class UpdateWorkoutRequest(BaseModel):
    """REST twin of the `update_workout` MCP tool: correct a past session's sets or
    notes, and/or move the whole session to `logged_at` (not after today)."""

    exercise_updates: list[ExerciseUpdateIn] | None = None
    notes: str | None = None
    logged_at: datetime | None = None


class ExerciseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    muscle_group: str
    equipment: str | None = None
