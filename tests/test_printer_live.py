"""Reading what the M5 prints from its own status messages (ankerctl mqtt monitor output)."""

from __future__ import annotations

from datetime import datetime

from jarvis.making.printer import live_text, parse_monitor

SAMPLE = """[*] Connected to mqtt
[*] TOPIC [/phone/maker/AK7/notice] (printer->app)
  [1001] print_schedule       {'time': 8157, 'totalTime': 13, 'progress': 244,
'aiFlag': 0, 'modelType': 1, 'startLeftTime': 1, 'filamentUsed': 19,
'filamentUnit': 'g', 'name': 'lids.gcode', 'img': '', 'task_id':
'3ed64f8a'}
  [1003] nozzle_temp          {'currentTemp': 20026, 'targetTemp': 20000}
  [1004] hotbed_temp          {'currentTemp': 7381, 'targetTemp': 6500}
  [1006] print_speed          {'value': 100}
"""


def test_parse_wrapped_messages() -> None:
    m = parse_monitor(SAMPLE)
    assert m[1001]["name"] == "lids.gcode" and m[1001]["time"] == 8157
    assert m[1003]["currentTemp"] == 20026 and 1006 in m


def test_live_text_while_printing() -> None:
    t = live_text(parse_monitor(SAMPLE), now=datetime(2026, 12, 16, 18, 0))
    assert '"lids"' in t and "2.4% done" in t and "2 h 15 min left" in t
    assert "8:15 PM" in t and "19 g" in t and "nozzle 200" in t and "bed 74" in t


def test_live_text_idle_and_silent() -> None:
    idle = live_text(parse_monitor("  [1003] nozzle_temp {'currentTemp': 2500, 'targetTemp': 0}"))
    assert "not printing" in idle and "nozzle 25" in idle
    assert "didn't report" in live_text({})
