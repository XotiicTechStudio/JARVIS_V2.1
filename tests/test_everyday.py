"""Weather, file finding, reading files, clipboard and the calculator."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from jarvis.tools import everyday as E
from jarvis.tools.base import ToolBox


class Perms:
    def tool(self, name: str) -> None:
        return None

    def register_tool(self, spec: object) -> None:
        pass


def test_calculator_is_exact_and_refuses_code() -> None:
    assert E.calculate("(12.5*3)^2/7") == pytest.approx(200.892857, rel=1e-6)
    assert E.calculate("sqrt(144) + 2 × 3") == 18
    assert E.calculate("1,000 * 2") == 2000
    for bad in ("__import__('os').system('x')", "open('f')", "2**99999", "a+1"):
        with pytest.raises((ValueError, SyntaxError)):
            E.calculate(bad)
    assert E.convert(10, "km", "mi") == pytest.approx(6.21371, rel=1e-5)
    assert E.convert(212, "F", "C") == pytest.approx(100)
    with pytest.raises(ValueError):
        E.convert(1, "kg", "km")


def test_find_and_read_files(tmp_path: Path) -> None:
    (tmp_path / "Docs" / "node_modules").mkdir(parents=True)
    old = tmp_path / "Docs" / "Resume 2024.pdf"
    old.write_bytes(b"%PDF")
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    new = tmp_path / "Docs" / "resume final.docx"
    new.write_bytes(b"x")
    (tmp_path / "Docs" / "node_modules" / "resume.js").write_text("x")
    notes = tmp_path / "notes.txt"
    notes.write_text("buy milk\ncall mom", encoding="utf-8")
    found = E.find_files("resume", roots=[tmp_path])
    assert found == [new, old]                         # newest first, skips node_modules
    assert E.find_files("resume", kind="pdf", roots=[tmp_path]) == [old]
    assert E.find_files("resume", age="week", roots=[tmp_path]) == [new]
    assert "call mom" in E.read_text(notes)
    bin_file = tmp_path / "x.bin"
    bin_file.write_bytes(b"\0\1\2" * 10)
    with pytest.raises(ValueError):
        E.read_text(bin_file)


async def test_weather_from_open_meteo() -> None:
    def answer(req: httpx.Request) -> httpx.Response:
        if "geocoding" in str(req.url):
            assert req.url.params["name"] == "Austin"
            return httpx.Response(200, json={"results": [
                {"name": "Austin", "admin1": "Texas", "country": "United States",
                 "latitude": 30.27, "longitude": -97.74}]})
        return httpx.Response(200, json={
            "current": {"temperature_2m": 71.2, "apparent_temperature": 70, "weather_code": 2,
                        "wind_speed_10m": 8, "relative_humidity_2m": 40},
            "daily": {"time": ["a", "b"], "temperature_2m_min": [55, 50],
                      "temperature_2m_max": [75, 68], "weather_code": [2, 61],
                      "precipitation_probability_max": [5, 80]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as c:
        said = await E.weather("Austin", c)
    assert "Austin, Texas" in said and "71°F" in said and "partly cloudy" in said
    assert "Tomorrow: 50-68°F, light rain, rain chance 80%" in said


async def test_tools_registered_and_clipboard() -> None:
    box = ToolBox(Perms())  # type: ignore[arg-type]
    E.install(box, clipboard=lambda: "copied words")
    assert {"weather", "find_files", "read_file", "read_clipboard", "calculate"} <= set(box.tools)
    assert "copied words" in await box.tools["read_clipboard"].run({})
    said: Any = await box.tools["calculate"].run({"expression": "5", "from_unit": "kg",
                                                  "to_unit": "lb"})
    assert "11.0231 lb" in said
    assert "Can't read" in await box.tools["read_file"].run({"path": "Z:/nope.txt"})
