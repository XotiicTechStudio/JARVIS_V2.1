"""Strategy research: bar joining and the only-apply-what-passed rule."""
from datetime import UTC, datetime, timedelta

from worlds import research
from worlds.trading.models import Bar


def bars(n: int, start: datetime) -> list[Bar]:
    return [Bar(ts=start + timedelta(minutes=i), open=100 + i, high=101 + i, low=99 + i,
                close=100.5 + i, volume=10) for i in range(n)]


def test_resample_joins_minutes_without_crossing_days():
    day1 = bars(12, datetime(2026, 12, 7, 14, 30, tzinfo=UTC))
    day2 = bars(5, datetime(2026, 12, 8, 14, 30, tzinfo=UTC))
    out = research.resample(day1 + day2, 5)
    assert [b.ts.minute for b in out[:3]] == [30, 35, 40]
    first = out[0]
    assert first.open == 100 and first.close == 104.5 and first.high == 105 and first.low == 99
    assert first.volume == 50
    assert out[2].volume == 20                      # 14:40-14:41 only: the day ended
    assert out[3].ts.date() == day2[0].ts.date() and len(out) == 4
    assert research.resample(day1, 1) == day1


def test_recommend_uses_only_a_passed_live_length_and_benches_the_rest():
    rows = [
        {"bot": "a", "name": "A", "minutes": 1, "variant": "as is", "passed": False,
         "exam": {"net_pnl": 50.0}},                              # best money, but failed
        {"bot": "a", "name": "A", "minutes": 5, "variant": "can short", "passed": True,
         "change": {"allow_short": True}, "settings": {"stop_atr": 3.0},
         "exam": {"net_pnl": 4.0}},
        {"bot": "a", "name": "A", "minutes": 15, "variant": "as is", "passed": True,
         "exam": {"net_pnl": 9.0}},                               # passed, can't run live
        {"bot": "b", "name": "B", "minutes": 1, "variant": "as is", "passed": False,
         "exam": {"net_pnl": -3.0}},
    ]
    rec = research.recommend(rows)
    assert rec["a"]["action"] == "use" and rec["a"]["timeframe"] == "5Min"
    assert rec["a"]["change"] == {"allow_short": True} and rec["a"]["exam_net"] == 4.0
    assert rec["b"]["action"] == "bench"
