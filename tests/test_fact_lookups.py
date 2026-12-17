"""Live questions get their facts looked up in code, and answers that ignore them get fixed."""

from __future__ import annotations

from jarvis.core.chat import fact_lookups, grounded
from jarvis.voice.listener import fix_words


def test_stock_questions() -> None:
    for t in ("money do we make today", "How are we doing on our stock bots and NEXORA",
              "how did my stock bots do today", "how's nexora doing", "any profit so far"):
        assert fact_lookups(t) == [("stock_world", {"what": "today"})], t
    assert fact_lookups("how did the bots do yesterday") == [
        ("stock_world", {"what": "past_days"})]
    assert fact_lookups("when does the market open") == [
        ("stock_world", {"what": "market_hours"})]


def test_printer_questions() -> None:
    for t in ("what's printing right now", "how long is left on my print",
              "is the printer done", "how's the print going"):
        assert ("printer_now", {}) in fact_lookups(t), t
    for t in ("print this model", "make me a phone stand", "can you print a cube", "hello",
              "show me all the charts", "what should I print"):
        assert not any(n == "printer_now" for n, _ in fact_lookups(t)), t


def test_grounded() -> None:
    fact = "Paper money only. Today's watchlist total: +$12.50.\n- MU: running, 3 trades, +$15.00."
    assert not grounded("The task has been completed successfully.", fact)
    assert not grounded("I don't have access to real-time financial data.", fact)
    assert grounded("You're up $12.50 today, mostly from MU.", fact)
    assert grounded("Anything at all", "NEXORA isn't running.")


def test_misheard_nexora() -> None:
    assert fix_words("How is Nick Sora doing") == "How is NEXORA doing"
    assert fix_words("our stock bots and next Zora") == "our stock bots and NEXORA"
    assert fix_words("next order please") == "next order please"
