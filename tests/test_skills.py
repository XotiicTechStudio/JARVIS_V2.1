"""Skills: how-to memory saved as SKILL.md files."""
import pytest

from jarvis.core.skills import SkillError, Skills, parse, redact, render


def test_save_find_replace_and_delete(tmp_path):
    sk = Skills(tmp_path / "skills")
    assert sk.list() == []
    s, new = sk.save("Post a clip to Discord", "When the user wants a clip shared on Discord",
                     "1. Open Medal\n2. Pick the clip\n3. Share > Discord > #clips")
    assert new and s.slug == "post-a-clip-to-discord"
    assert (tmp_path / "skills" / s.slug / "SKILL.md").is_file()
    assert sk.find("post a clip").name == "Post a clip to Discord"      # part of the name
    _, new = sk.save("Post a clip to Discord", "Sharing clips", "1. Open Medal\n2. Share it")
    assert not new and sk.find("Post a clip to Discord").description == "Sharing clips"
    with pytest.raises(SkillError):
        sk.save("x", "", "1. something long enough")
    with pytest.raises(SkillError):
        sk.save("!!!", "desc", "1. something long enough")
    assert sk.delete("post a clip").slug == "post-a-clip-to-discord" and sk.list() == []
    assert sk.delete("nothing") is None


def test_round_trip_and_secrets_are_blanked():
    s = parse(render(parse('---\nname: "A: b"\ndescription: "d"\n---\n\n1. go\n')))
    assert (s.name, s.description, s.steps) == ("A: b", "d", "1. go")
    text = redact("use key sk-abc123def456ghi789 and password: hunter2 then token=xyz1234")
    assert "sk-abc" not in text and "hunter2" not in text and "xyz1234" not in text
