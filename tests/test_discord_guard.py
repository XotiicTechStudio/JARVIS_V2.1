"""The Discord bot can't be broken by spam, floods or ignored people."""

from jarvis.discord_bot.guard import (
    IGNORED,
    MUTED,
    OK,
    OVERLOAD,
    PERSON_MUTE_S,
    REST_S,
    RESTING,
    SPAM,
    CallGuard,
    name_spam,
)


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_saying_only_his_name_again_and_again_is_spam() -> None:
    assert name_spam("Jarvis Jarvis Jarvis")
    assert name_spam("jarvis, jarvis!")
    assert not name_spam("Jarvis")                      # one call is fine ("Yes?")
    assert not name_spam("Jarvis, Jarvis, open the weather")
    assert not name_spam("what time is it")


def test_someone_calling_too_often_is_ignored_for_a_minute() -> None:
    clock = Clock()
    g = CallGuard(clock=clock)
    assert [g.check(1) for _ in range(3)] == [OK, OK, OK]
    assert g.check(1) == SPAM
    assert g.quiet(1) and g.check(1) == MUTED
    assert g.check(2) == OK                              # others still get answers
    clock.t += PERSON_MUTE_S + 1
    assert not g.quiet(1) and g.check(1) == OK


def test_too_much_at_once_makes_him_rest() -> None:
    clock = Clock()
    g = CallGuard(clock=clock)
    verdicts = [g.check(uid) for uid in (1, 2, 3, 4, 5, 6)]
    assert verdicts[:5] == [OK] * 5 and verdicts[5] == OVERLOAD
    assert g.check(7) == RESTING and g.quiet(7)
    clock.t += REST_S + 1
    assert g.check(7) == OK


def test_ignored_people_are_never_heard() -> None:
    g = CallGuard(ignored={42: "spammer"})
    assert g.is_ignored(42) and g.quiet(42) and g.check(42) == IGNORED
    g.reset()
    assert g.is_ignored(42)                             # the list survives a new call
