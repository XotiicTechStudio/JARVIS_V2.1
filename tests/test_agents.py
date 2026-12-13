"""Agent World engine: configs, tools sandbox, runtime loop limits and checks, team runs."""

import asyncio
import json

import pytest

from worlds.agents.llm import ModelError
from worlds.agents.models import ConfigError, Task, validate_agent
from worlds.agents.runtime import AgentRunner, parse_reply
from worlds.agents.team import Team, fit_role, plan_from_reply
from worlds.agents.tools import ToolError, Workspace, calc


class Scripted:
    """A model that replies from a list (or a function of the messages)."""

    def __init__(self, replies, name="scripted"):
        self.replies, self.name, self.seen = list(replies), name, []

    async def complete(self, messages):
        self.seen.append(list(messages))
        r = self.replies.pop(0) if self.replies else '{"answer": "out of script"}'
        if isinstance(r, Exception):
            raise r
        return r(messages) if callable(r) else r


def j(**kw):
    return json.dumps(kw)


def run(coro):
    return asyncio.run(coro)


# --- configs --------------------------------------------------------------------------------
def test_agent_config_is_validated():
    a = validate_agent({"name": "Ada", "role": "researcher", "tools": ["web_search", "note"]})
    assert a.role == "researcher" and a.max_iterations == 8
    for bad in ({"name": ""}, {"name": "x" * 41}, {"name": "A", "role": "god"},
                {"name": "A", "tools": ["shell"]}, {"name": "A", "max_iterations": 0},
                {"name": "A", "timeout_s": True}, {"name": "A", "model": "a b;rm"},
                {"name": "<script>"}, "not a dict"):
        with pytest.raises(ConfigError):
            validate_agent(bad)


# --- tools ----------------------------------------------------------------------------------
def test_workspace_keeps_files_inside(tmp_path):
    ws = Workspace(tmp_path / "a1")
    assert ws.path("notes/x.md").parent.name == "notes"
    for bad in ("../x.md", "/etc/passwd", "C:\\x", "a/../../x", "", "x" * 300, "a|b"):
        with pytest.raises(ToolError):
            ws.path(bad)


def test_calc_is_arithmetic_only():
    assert calc("12*(3+4)") == 84 and calc("7/2") == 3.5 and calc("-2**3") == -8
    for bad in ("__import__('os')", "a+1", "9**9999", "1/0", "[1]", "True+1"):
        with pytest.raises(ToolError):
            calc(bad)


def test_parse_reply_finds_the_json_in_chatter():
    assert parse_reply('Sure!\n```json\n{"answer": "hi {there}"}\n```') == {"answer": "hi {there}"}
    assert parse_reply("no json") is None
    assert parse_reply('{bad} then {"tool": "calc"}') == {"tool": "calc"}


# --- runtime --------------------------------------------------------------------------------
def make_runner(tmp_path, replies, **cfg):
    agent = validate_agent({"name": "Ada", "tools": ["calc", "write_file", "note"], **cfg})
    events = []
    model = Scripted(replies)
    r = AgentRunner(agent, model, Workspace(tmp_path / agent.id),
                    lambda k, d: events.append((k, d)))
    return r, model, events


def test_agent_uses_a_tool_then_answers(tmp_path):
    r, model, events = make_runner(tmp_path, [
        j(thought="work it out", tool="calc", args={"expr": "6*7"}),
        j(answer="It is 42."),
    ])
    res = run(r.run(Task(title="What is 6*7?")))
    assert res.ok and res.answer == "It is 42." and res.tokens > 0
    assert "Tool result (calc):\n42" in model.seen[1][-1]["content"]
    statuses = [d["status"] for k, d in events if k == "agent.status"]
    assert statuses == ["thinking", "working", "thinking", "completed"]


def test_agent_cannot_use_tools_it_was_not_given(tmp_path):
    r, model, _ = make_runner(tmp_path, [
        j(tool="web_search", args={"query": "x"}), j(answer="done"),
    ])
    res = run(r.run(Task(title="t")))
    assert res.ok and res.steps[0]["ok"] is False
    assert "you can't use 'web_search'" in model.seen[1][-1]["content"]


def test_a_file_task_is_only_done_when_the_file_exists(tmp_path):
    r, _, _ = make_runner(tmp_path, [
        j(answer="I wrote it"),                         # lie: no file yet -> sent back
        j(tool="write_file", args={"path": "out/plan.md", "text": "# Plan"}),
        j(answer="Wrote out/plan.md"),
    ])
    res = run(r.run(Task(title="Write a plan", check_file="out/plan.md")))
    assert res.ok and (r.ws.root / "out" / "plan.md").read_text() == "# Plan"
    assert res.steps[0] == {"step": 1, "kind": "answer", "ok": False,
                            "problem": "the file 'out/plan.md' doesn't exist yet (use write_file)"}


def test_runtime_limits_steps_budget_retries_time_and_model_errors(tmp_path):
    loop = [j(tool="calc", args={"expr": "1+1"})] * 10
    res = run(make_runner(tmp_path, loop, max_iterations=3)[0].run(Task(title="t")))
    assert not res.ok and "within 3 steps" in res.error

    res = run(make_runner(tmp_path, loop, token_budget=1000)[0].run(
        Task(title="t", detail="x" * 5000)))
    assert not res.ok and "token budget" in res.error

    res = run(make_runner(tmp_path, [j(answer="")] * 5, max_retries=1)[0].run(Task(title="t")))
    assert not res.ok and "failed its check" in res.error

    res = run(make_runner(tmp_path, [ModelError("Ollama isn't reachable")])[0].run(Task(title="t")))
    assert not res.ok and res.error == "Ollama isn't reachable"

    async def slow(_m):
        await asyncio.sleep(5)
        return j(answer="late")

    r, model, _ = make_runner(tmp_path, [], timeout_s=10)
    r.agent.timeout_s = 0.05  # type: ignore[assignment]
    model.complete = slow
    res = run(r.run(Task(title="t")))
    assert not res.ok and "ran out of time" in res.error

    res = run(make_runner(tmp_path, ["not json", j(answer="ok")])[0].run(Task(title="t")))
    assert res.ok and res.steps[0]["kind"] == "bad_reply"


# --- team -----------------------------------------------------------------------------------
def test_plan_dependencies_only_point_backwards():
    tasks = plan_from_reply(j(tasks=[
        {"title": "A", "role": "researcher"},
        {"title": "B", "depends_on": [1, 2, 5, True, "x"]},
        {"title": "C", "depends_on": [1, 2]},
    ]), "run1")
    assert tasks[1].depends_on == [tasks[0].id]
    assert tasks[2].depends_on == [tasks[0].id, tasks[1].id]
    with pytest.raises(ConfigError):
        plan_from_reply('{"tasks": []}', "r")


def team_of(tmp_path, scripts):
    agents = [validate_agent(d) for d in (
        {"name": "Boss", "role": "manager", "id": "mgr1"},
        {"name": "Ada", "role": "researcher", "id": "res1", "tools": ["note"]},
        {"name": "Wes", "role": "writer", "id": "wri1", "tools": ["write_file"]},
        {"name": "Rex", "role": "reviewer", "id": "rev1"},
    )]
    models = {a.id: Scripted(scripts[a.id]) for a in agents}
    events = []
    team = Team(agents, lambda a: models[a.id], tmp_path, lambda k, d: events.append((k, d)))
    return team, events


def test_team_plans_works_in_order_reviews_and_reports(tmp_path):
    team, events = team_of(tmp_path, {
        "mgr1": [j(tasks=[{"title": "Find facts", "role": "researcher"},
                          {"title": "Write summary", "role": "writer", "depends_on": [1]}]),
                 "Report: facts found and summary written."],
        "res1": [j(answer="Fact: water boils at 100 C at sea level.")],
        "wri1": [lambda m: j(tool="write_file", args={"path": "summary.md", "text":
                                                      "Water boils at 100 C." if "100 C"
                                                      in m[1]["content"] else "no facts"}),
                 j(answer="Wrote summary.md")],
        "rev1": ["PASS: the summary matches the facts."],
    })
    res = run(team.run("Explain boiling water"))
    assert res.ok and [t.state for t in res.tasks] == ["done", "done"]
    assert (tmp_path / "wri1" / "summary.md").read_text() == "Water boils at 100 C."
    assert res.review.startswith("PASS") and res.report.startswith("Report")
    review_prompt = team.model_for(team.reviewer).seen[0][-1]["content"]
    assert "--- Wes: summary.md ---\nWater boils at 100 C." in review_prompt
    order = [d["title"] for k, d in events if k == "task.state" and d["state"] == "running"]
    assert order == ["Find facts", "Write summary"]
    assert events[0][0] == "team.started" and events[-1] == ("team.finished",
                                                             {"run": res.id, "ok": True})


def test_a_failed_task_cancels_what_depends_on_it_and_the_run_is_not_ok(tmp_path):
    team, _ = team_of(tmp_path, {
        "mgr1": [j(tasks=[{"title": "Find", "role": "researcher"},
                          {"title": "Write", "role": "writer", "depends_on": [1]},
                          {"title": "Other", "role": "writer"}]),
                 "Report: research failed."],
        "res1": [ModelError("model missing")] * 2,             # tries 1 and 2: same agent
        "wri1": [j(answer="other done"), ModelError("model missing")],   # try 3: another worker
        "rev1": ["PASS"],
    })
    res = run(team.run("goal"))
    assert [t.state for t in res.tasks] == ["failed", "cancelled", "done"]
    assert not res.ok and res.tasks[0].error == "model missing" and res.tasks[0].attempts == 3


def test_a_failed_task_recovers_on_a_retry(tmp_path):
    team, events = team_of(tmp_path, {
        "mgr1": [j(tasks=[{"title": "Find", "role": "researcher"}]), "Report"],
        "res1": [ModelError("timed out"), j(answer="Fact found on the second try.")],
        "wri1": [], "rev1": ["PASS: ok"]})
    res = run(team.run("goal"))
    assert res.ok and res.tasks[0].attempts == 2
    assert any(k == "task.retry" for k, _ in events)


def test_reviewer_fail_or_no_model_is_reported_honestly(tmp_path):
    team, _ = team_of(tmp_path, {
        "mgr1": [j(tasks=[{"title": "Find", "role": "researcher"}]), "Report"],
        "res1": [j(answer="something")], "wri1": [], "rev1": ["FAIL: no sources"],
    })
    assert not run(team.run("g")).ok

    team, _ = team_of(tmp_path, {"mgr1": [ModelError("Ollama isn't reachable")] * 2,
                                 "res1": [], "wri1": [], "rev1": []})
    res = run(team.run("g"))
    assert not res.ok and "couldn't plan" in res.report and res.tasks == []


def test_any_team_works_missing_roles_are_covered(tmp_path):
    with pytest.raises(ConfigError):
        Team([], lambda a: Scripted([]), tmp_path)
    solo = Team([validate_agent({"name": "A"})], lambda a: Scripted([]), tmp_path)
    assert solo.manager is solo.reviewer and solo.workers == [solo.manager]
    pair = Team([validate_agent({"name": "M", "role": "manager"}), validate_agent({"name": "W"})],
                lambda a: Scripted([]), tmp_path)
    assert pair.reviewer is pair.manager and [w.name for w in pair.workers] == ["W"]


def test_role_words_the_model_invents_are_mapped():
    assert fit_role("Video Editor") == "writer" or fit_role("Video Editor") == "specialist"
    assert fit_role("coder") == "specialist" and fit_role("Data analyst") == "researcher"
    assert fit_role("QA tester") == "" and fit_role("manager") == "" and fit_role("???") == ""
    assert fit_role("researcher", ["writer"]) == ""   # nobody on the team has it: any worker


def test_a_bad_plan_is_retried_then_done_as_one_task(tmp_path):
    team, events = team_of(tmp_path, {
        "mgr1": ["no json here", j(tasks=[{"title": "Find", "role": "video guru"}]), "Report"],
        "res1": [j(answer="Fact found.")], "wri1": [], "rev1": ["PASS: fine"],
    })
    res = run(team.run("Find a fact"))
    assert res.ok and [t.title for t in res.tasks] == ["Find"]
    assert any(k == "agent.status" and "replanning" in d.get("task", "") for k, d in events)
    team, _ = team_of(tmp_path, {
        "mgr1": ["junk", "junk", "junk", "Report"],
        "res1": [j(answer="Did the whole goal.")], "wri1": [j(answer="Did it.")],
        "rev1": ["PASS: ok"]})
    res = run(team.run("Do the thing"))
    assert [t.title for t in res.tasks] == ["Do the thing"] and res.ok


def test_copying_the_example_answer_is_not_a_result(tmp_path):
    r, model, _ = make_runner(tmp_path, [j(answer="the full result for whoever asked"),
                                         j(answer="<your real result>"), j(answer="Real.")],
                              max_retries=2)
    res = run(r.run(Task(title="t")))
    assert res.ok and res.answer == "Real." and len(res.steps) == 3
    assert "example text" in model.seen[1][-1]["content"]
