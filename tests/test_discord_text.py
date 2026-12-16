

def test_says_name_only_as_a_word():
    from jarvis.discord_bot.text import says_name

    for yes in ("jarvis what's 2+2", "hey Jarvis!", "ok JARVIS, play it", "thanks jarvis",
                "jarvis's answer was wrong"):
        assert says_name(yes), yes
    for no in ("jarvisbot is down", "open jarvis.exe", "/jarvis-join", "@jarvis",
               "see https://x.com/jarvis/status/1", "nothing here"):
        assert not says_name(no), no
