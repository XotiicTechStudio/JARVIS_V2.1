"""The assistant's name in the Mac/Linux app (same rules as the Windows app and web panel)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

from jarvis.qtapp.brand import Brand, choice_label, short  # noqa: E402


def say(display: str, text: str) -> str:
    return Brand.say(SimpleNamespace(display=display, name=short(display)), text)  # type: ignore[arg-type]


def test_short_names():
    assert short("J.A.R.V.I.S.") == "JARVIS"
    assert short("Friday") == "Friday"


def test_default_changes_nothing():
    assert say("J.A.R.V.I.S.", "Talk to JARVIS") == "Talk to JARVIS"


def test_other_name_everywhere_but_program_names():
    assert say("Friday", "Talk to JARVIS") == "Talk to Friday"
    assert say("Friday", "This is J.A.R.V.I.S. v0.3.17.") == "This is Friday v0.3.17."
    assert say("Friday", r"Files are in D:\JARVIS Files") == r"Files are in D:\JARVIS Files"
    assert say("Friday", "Run JARVIS-Setup-0.3.17.exe") == "Run JARVIS-Setup-0.3.17.exe"


def test_choice_labels_keep_the_original():
    assert choice_label("Keep J.A.R.V.I.S. (default)")
    assert say("Friday", "Keep J.A.R.V.I.S. (default)") == "Keep J.A.R.V.I.S. (default)"
    assert say("Friday", "J.A.R.V.I.S. (the original)") == "J.A.R.V.I.S. (the original)"
