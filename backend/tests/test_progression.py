from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import workouts as service
from app.services.progression import TopSet, assess, top_set
from tests.conftest import OTHER_USER, TEST_USER


def _s(weight: int, reps: int) -> TopSet:
    return TopSet(Decimal(weight), reps)


def test_top_set_is_heaviest_weight_with_most_reps_at_it() -> None:
    assert top_set([(Decimal(135), 10), (Decimal(145), 6), (Decimal(145), 8)]) == _s(145, 8)
    assert top_set([]) is None


def test_fewer_than_two_sessions_gives_no_verdict() -> None:
    assert assess([_s(135, 8)], includes_today=True) is None


def test_more_reps_at_same_weight_is_progressing() -> None:
    out = assess([_s(135, 8), _s(135, 9)], includes_today=True)
    assert out is not None and out.status == "progressing"
    assert "135×8 → 135×9 today" in out.message


def test_heavier_weight_is_progressing_even_with_fewer_reps() -> None:
    out = assess([_s(135, 8), _s(140, 6)], includes_today=True)
    assert out is not None and out.status == "progressing"


def test_matching_last_time_is_holding() -> None:
    out = assess([_s(135, 8), _s(135, 8)], includes_today=True)
    assert out is not None and out.status == "holding"


def test_fewer_reps_is_dipped() -> None:
    out = assess([_s(135, 8), _s(135, 6)], includes_today=True)
    assert out is not None and out.status == "dipped"


def test_three_sessions_at_same_weight_without_a_rep_best_is_a_plateau() -> None:
    out = assess([_s(135, 8), _s(135, 7), _s(135, 8)], includes_today=True)
    assert out is not None and out.status == "plateau"
    assert "135×8" in out.message
    assert "go up to 140 lbs" in out.message


def test_plateau_is_measured_over_the_trailing_run_at_the_latest_weight() -> None:
    out = assess([_s(130, 8), _s(135, 8), _s(135, 8), _s(135, 8)], includes_today=False)
    assert out is not None and out.status == "plateau"
    assert "3 sessions" in out.message


def test_a_new_rep_best_breaks_the_plateau() -> None:
    out = assess([_s(135, 8), _s(135, 8), _s(135, 9)], includes_today=True)
    assert out is not None and out.status == "progressing"


def test_bodyweight_plateau_suggests_adding_load_not_a_plate_jump() -> None:
    out = assess([_s(0, 12), _s(0, 12), _s(0, 12)], includes_today=True)
    assert out is not None and out.status == "plateau"
    assert "12 reps" in out.message
    assert "lbs" not in out.message


async def _past_session(session: AsyncSession, user: str, days_ago: int, weight: int, reps: int):
    await service.log_workout(
        session,
        user,
        exercises=[{"exercise": "Back Squat", "sets": [{"weight": weight, "reps": reps}] * 3}],
        logged_at=datetime.now(UTC) - timedelta(days=days_ago),
    )


async def test_live_view_flags_a_two_week_plateau_and_updates_as_sets_are_logged(
    session: AsyncSession,
) -> None:
    await _past_session(session, TEST_USER, 30, 200, 10)  # outside the window
    await _past_session(session, TEST_USER, 10, 135, 8)
    await _past_session(session, TEST_USER, 5, 135, 8)
    # Another user's heavier sessions must not leak in.
    await _past_session(session, OTHER_USER, 3, 300, 5)

    first = await service.log_set(session, TEST_USER, exercise="Back Squat", reps=8, weight=135)
    live = await service.get_workout_live(session, TEST_USER, first.workout)
    progression = live.groups[0].exercises[0].progression
    assert progression is not None and progression.status == "plateau"

    warmup = await service.log_set(
        session, TEST_USER, exercise="Back Squat", reps=12, weight=300, is_warmup=True
    )
    live = await service.get_workout_live(session, TEST_USER, warmup.workout)
    assert live.groups[0].exercises[0].progression.status == "plateau"

    pushed = await service.log_set(session, TEST_USER, exercise="Back Squat", reps=6, weight=140)
    live = await service.get_workout_live(session, TEST_USER, pushed.workout)
    progression = live.groups[0].exercises[0].progression
    assert progression is not None and progression.status == "progressing"


async def test_live_view_advises_before_any_set_is_logged_today(session: AsyncSession) -> None:
    await _past_session(session, TEST_USER, 6, 135, 8)
    await _past_session(session, TEST_USER, 2, 135, 6)

    workout = await service.start_workout(session, TEST_USER, exercises=["Back Squat"])
    live = await service.get_workout_live(session, TEST_USER, workout)

    progression = live.groups[0].exercises[0].progression
    assert progression is not None and progression.status == "dipped"
    assert "Aim to get back to 135×8" in progression.message


async def test_live_view_has_no_verdict_for_a_first_time_exercise(session: AsyncSession) -> None:
    workout = await service.start_workout(session, TEST_USER, exercises=["Deadlift"])
    live = await service.get_workout_live(session, TEST_USER, workout)
    assert live.groups[0].exercises[0].progression is None
