"""The draw tool ported from Roamies: checks, the glass cards and the tool itself."""

from __future__ import annotations

import io
from typing import Any

import pytest
from PIL import Image

from jarvis.core.events import VisualDrawn
from jarvis.tools.base import Param, Tool
from jarvis.visuals import draw as D
from jarvis.visuals import ink
from jarvis.visuals import tool as T

TIMELINE = {
    "kind": "timeline",
    "title": "AI",
    "events": [{"when": "1956", "text": "Dartmouth"}, {"when": "2017", "text": "Transformers"}],
}
SAMPLES: list[dict[str, Any]] = [
    TIMELINE,
    {
        "kind": "card",
        "heading": "Hi",
        "text": "Some words.",
        "items": ["one", "two"],
        "sources": [{"name": "nyse.com", "url": "https://www.nyse.com"}],
    },
    {"kind": "note", "text": "Paper trading only.", "tone": "amber"},
    {"kind": "list", "title": "Tonight", "items": ["a", "b"]},
    {"kind": "clip", "title": "Docs", "text": "A trailing stop follows the price."},
    {"kind": "sources", "sources": [{"name": "Wikipedia", "url": "https://en.wikipedia.org"}]},
    {"kind": "legend", "keys": [{"tone": "lime", "text": "up"}, {"tone": "coral", "text": "down"}]},
    {"kind": "bars", "bars": [{"label": "a", "value": 3}, {"label": "b", "value": 0}], "unit": "$"},
    {"kind": "table", "columns": ["Model", "Fast"], "rows": [["qwen", "yes"], ["gemma", "no"]]},
    {
        "kind": "graph",
        "plots": [{"points": [[1, 600], [2, 603], [3, 601]], "label": "SPY"}],
        "dots": [{"x": 2, "y": 603, "label": "buy"}],
    },
    {
        "kind": "mindmap",
        "title": "V3",
        "branches": [{"text": "HQ", "items": ["map"]}, {"text": "Agents"}],
    },
    {
        "kind": "flow",
        "nodes": [
            {"id": "a", "text": "Ask"},
            {"id": "b", "text": "OK?", "shape": "diamond"},
            {"id": "c", "text": "Do it", "shape": "round"},
        ],
        "links": [
            {"from": "a", "to": "b"},
            {"from": "b", "to": "c", "label": "yes"},
            {"from": "b", "to": "a", "label": "no"},
        ],
    },
]


def one(mark: Any) -> tuple[D.Drawing | None, list[str]]:
    return D.validate({"beats": [{"say": "", "marks": [mark]}]})


def test_every_sample_passes_the_checks() -> None:
    for m in SAMPLES:
        drawing, problems = one(m)
        assert problems == [], (m["kind"], problems)
        assert drawing is not None and drawing.marks()[0]["kind"] == m["kind"]


def test_the_checks_say_what_to_fix() -> None:
    assert (
        "events (at least 2)"
        in one({"kind": "timeline", "events": [{"when": "1", "text": "x"}]})[1][0]
    )
    bars = one({"kind": "bars", "bars": [{"label": "a", "value": 1}, {"label": "b", "value": -2}]})[
        1
    ]
    assert "value must be 0 or more" in bars[0]
    table = one({"kind": "table", "columns": ["a", "b"], "rows": [["1"]]})[1]
    assert "row 1 has 1 cell but there are 2 columns" in table[0]
    flow = one(
        {
            "kind": "flow",
            "nodes": [{"id": "node1", "text": "A"}, {"id": "n2", "text": "B"}],
            "links": [{"from": "node-1", "to": "n2"}],
        }
    )[1]
    assert 'did you mean "node1"' in flow[0]
    assert "must be one of" in one({"kind": "photo"})[1][0]  # kinds JARVIS doesn't draw
    assert (
        "at most 10 items"
        in one({"kind": "timeline", "events": [{"when": str(i), "text": "x"} for i in range(11)]})[
            1
        ][0]
    )
    assert one({"kind": "sources", "sources": [{"name": "x", "url": "javascript:alert(1)"}]})[1]


def test_models_sloppy_calls_are_tidied() -> None:
    # a lone mark as the whole call, near-JSON as text, numbers as text, a bare kind
    drawing, problems = D.validate(
        "{'kind': 'bars', 'bars': [{'label': 'a', 'value': '3.5'}, {'label': 'b', 'value': 1,}]}"
    )
    assert problems == [] and drawing is not None
    assert drawing.marks()[0]["bars"][0]["value"] == 3.5
    assert D.unjson('```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
    assert D.unjson("not json") == "not json"
    rows = one({"kind": "table", "columns": ["a", "b"], "rows": [{"a": 1, "b": "yes"}]})[0]
    assert rows is not None and rows.marks()[0]["rows"] == [["1", "yes"]]
    card = one({"kind": "card", "title": "Heading from title"})[0]
    assert card is not None and card.marks()[0]["heading"] == "Heading from title"


def test_flow_layers_turn_loops_round_and_give_long_links_a_lane() -> None:
    lay = D.flow_layers(
        [{"id": i} for i in "abc"],
        [
            {"from": "a", "to": "b"},
            {"from": "b", "to": "c"},
            {"from": "a", "to": "c"},
            {"from": "c", "to": "a"},
        ],
    )
    assert lay["layers"][0] == ["a"] and lay["layers"][-1] == ["c"]
    assert lay["back"] == [3]  # c -> a closes a loop
    assert set(lay["via"]) == {2, 3}  # a -> c skips a layer: a placeholder lane


def test_reading_time_is_three_to_thirty_seconds() -> None:
    assert D.read_secs([{"kind": "note", "text": "hi"}]) == 3
    assert D.read_secs([{"kind": "note", "text": "word " * 500}]) == 30
    assert D.read_secs([]) == 0


@pytest.mark.parametrize("mark", SAMPLES, ids=[m["kind"] for m in SAMPLES])
def test_every_card_kind_renders_a_picture(mark: dict[str, Any]) -> None:
    drawing, _ = one(mark)
    assert drawing is not None
    pic = ink.render(drawing.marks()[0])
    im = Image.open(io.BytesIO(pic.png))
    assert im.mode == "RGBA"
    assert abs(im.width - pic.w * ink.OUT) <= 1 and abs(im.height - pic.h * ink.OUT) <= 1
    assert 100 < pic.w < 1000 and 40 < pic.h < 1200
    assert pic.data_url().startswith("data:image/png;base64,")
    assert im.getpixel((0, 0))[3] == 0  # transparent round the card
    assert im.getpixel((im.width // 2, im.height // 2))[3] > 200  # the glass is solid


def test_long_words_wrap_and_never_spill() -> None:
    rows = ink.wrap_rows("a" * 200, 100, ink.BODY())
    assert len(rows) > 1 and all(ink.text_w(r, ink.BODY()) <= 100 for r in rows)
    assert ink.wrap_rows("one two three four five six", 40, ink.BODY(), 2)[-1].endswith("…")


async def test_the_tool_draws_and_publishes_each_card() -> None:
    got: list[VisualDrawn] = []

    async def publish(e: VisualDrawn) -> None:
        got.append(e)

    out = await T.draw(
        {"beats": [{"say": "Here's the history.", "marks": [TIMELINE, SAMPLES[2]]}], "keep": "yes"},
        publish,
    )
    assert out.startswith("Shown to the user") and "timeline 'AI'" in out
    assert [e.kind for e in got] == ["timeline", "note"] and got[0].count == 2
    assert got[0].say == "Here's the history." and got[0].keep and got[0].secs >= 3
    assert got[1].image.startswith("data:image/png;base64,")


async def test_the_tool_sends_problems_back_and_draws_nothing() -> None:
    got: list[VisualDrawn] = []

    async def publish(e: VisualDrawn) -> None:
        got.append(e)

    out = await T.draw({"beats": [{"say": "x", "marks": [{"kind": "timeline"}]}]}, publish)
    assert out.startswith("Not drawn") and "events" in out and got == []
    out = await T.draw({"beats": "[{'say': 'only words'}]"}, publish)
    assert out.startswith("Nothing drawn") and got == []


def test_the_draw_tool_is_offered_only_when_a_picture_helps() -> None:
    for s in (
        "show me a timeline of AI",
        "compare these phones",
        "explain how vaccines work",
        "draw a flow chart",
        "history of Rome",
    ):
        assert T.TOPIC.search(s), s
    for s in ("hi jarvis", "what time is it", "play some music"):
        assert not T.TOPIC.search(s), s


async def test_array_params_take_lists_or_json_text() -> None:
    async def run(a: dict[str, Any]) -> str:
        return "ok"

    t = Tool(
        "x",
        "d",
        T.Risk.SAFE,
        run,
        {"beats": Param("array", "b", max_len=50, extra={"items": {"type": "object"}})},
    )
    assert t.schema()["function"]["parameters"]["properties"]["beats"]["items"] == {
        "type": "object"
    }
    assert t.check({"beats": [{"a": 1}]}) == {"beats": [{"a": 1}]}
    assert t.check({"beats": "[1]"}) == {"beats": "[1]"}
    with pytest.raises(ValueError, match="must be a list"):
        t.check({"beats": 5})
    with pytest.raises(ValueError, match="too long"):
        t.check({"beats": ["x" * 60]})
