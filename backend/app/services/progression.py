"""Progressive-overload coaching for one exercise: is the lifter moving up, holding,
dipped, or stuck at the same top set over the last two weeks — and if stuck, what to
do about it. Surfaced on the live workout view next to "Last time", so it updates
every time a set is logged (both the SPA and Claude render the same payload).

Standalone like `celebrations.py`/`progress.py`: imports models only, so
`workouts.py` can import it without a cycle.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workouts import SetType, Workout, WorkoutExercise, WorkoutSet

WINDOW = timedelta(days=14)
# How many sessions at the same top weight, with no new rep best, count as a plateau.
PLATEAU_SESSIONS = 3
# Smallest common plate jump on both barbells and dumbbells, in lbs.
WEIGHT_STEP = Decimal(5)

Status = Literal["progressing", "holding", "dipped", "plateau"]


@dataclass(frozen=True)
class TopSet:
    """A session's best working set: its heaviest weight, and the most reps done at
    that weight."""

    weight: Decimal
    reps: int

    def beats(self, other: "TopSet") -> bool:
        return (self.weight, self.reps) > (other.weight, other.reps)

    def __str__(self) -> str:
        if self.weight == 0:
            return f"{self.reps} reps"
        return f"{_lbs(self.weight)}×{self.reps}"


@dataclass
class ProgressionOut:
    status: Status
    message: str


def _lbs(w: Decimal) -> str:
    return f"{w.normalize():f}"


def top_set(sets: list[tuple[Decimal | None, int | None]]) -> TopSet | None:
    """`sets` are (weight, reps) of working sets only — the caller drops warmups and
    timed sets, the same PR-eligible filter `check_and_record_prs` uses."""
    working = [(Decimal(w), r) for w, r in sets if w is not None and r is not None and r > 0]
    if not working:
        return None
    weight = max(w for w, _ in working)
    return TopSet(weight=weight, reps=max(r for w, r in working if w == weight))


def assess(sessions: list[TopSet], *, includes_today: bool) -> ProgressionOut | None:
    """`sessions` are oldest-first top sets from the window; the last one is today's
    when `includes_today`, otherwise the most recent past session (nothing logged yet
    today, so the advice is for the session about to happen). `None` with fewer than
    two sessions — there's no trend to call yet."""
    if len(sessions) < 2:
        return None
    latest, prev = sessions[-1], sessions[-2]
    now = "today" if includes_today else "last session"

    # The trailing run of sessions at the latest top weight — what a plateau is
    # measured over, so an earlier jump (130 → 135, 135, 135) doesn't hide one.
    run = 1
    while run < len(sessions) and sessions[-run - 1].weight == latest.weight:
        run += 1
    best_before = max(s.reps for s in sessions[-run:-1]) if run > 1 else None

    if latest.weight > prev.weight or (best_before is not None and latest.reps > best_before):
        return ProgressionOut(
            "progressing", f"Progressing: {prev} → {latest} {now}. Keep it going."
        )

    if run >= PLATEAU_SESSIONS:
        best = TopSet(latest.weight, best_before or latest.reps)
        if latest.weight == 0:
            push = "add weight, or a harder variation"
        else:
            push = (
                f"go up to {_lbs(latest.weight + WEIGHT_STEP)} lbs and work back up to "
                f"{best.reps} reps"
            )
        return ProgressionOut(
            "plateau",
            f"Plateau: topping out at {best} for {run} sessions in the last "
            f"2 weeks. Time to push — {push}.",
        )

    if prev.beats(latest):
        return ProgressionOut(
            "dipped", f"Below last time ({prev} → {latest}). Aim to get back to {prev}."
        )

    return ProgressionOut("holding", f"Matched last time at {latest}. Push for one more rep.")


async def get_progression(
    session: AsyncSession,
    user_sub: str,
    exercise_id: uuid.UUID,
    *,
    current_workout_id: uuid.UUID,
    current_started_at: datetime,
    current_sets: list[tuple[Decimal | None, int | None]],
) -> ProgressionOut | None:
    """Past completed sessions of this exercise within `WINDOW` of the current
    workout's start, plus the current workout's working sets so far."""
    result = await session.execute(
        select(Workout.id, WorkoutSet.actual_weight, WorkoutSet.actual_reps)
        .join(WorkoutExercise, WorkoutExercise.workout_id == Workout.id)
        .join(WorkoutSet, WorkoutSet.workout_exercise_id == WorkoutExercise.id)
        .where(
            Workout.user_id == user_sub,
            Workout.id != current_workout_id,
            Workout.completed_at.isnot(None),
            Workout.started_at >= current_started_at - WINDOW,
            Workout.started_at <= current_started_at,
            WorkoutExercise.exercise_id == exercise_id,
            WorkoutSet.set_type == SetType.reps,
            WorkoutSet.is_warmup.is_(False),
        )
        .order_by(Workout.started_at, Workout.id)
    )
    by_workout: dict[uuid.UUID, list[tuple[Decimal | None, int | None]]] = {}
    for workout_id, weight, reps in result.all():
        by_workout.setdefault(workout_id, []).append((weight, reps))

    sessions = [t for t in (top_set(s) for s in by_workout.values()) if t is not None]
    today = top_set(current_sets)
    if today is not None:
        sessions.append(today)
    return assess(sessions, includes_today=today is not None)
