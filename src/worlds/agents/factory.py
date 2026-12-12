"""The project factory: production rows (video, coding, Roblox, 3D, music, general), each a
conveyor of stations. A project card rides its row's conveyor.

Honest by design:
- An AGENT station is done only when its crew's team run finished and the reviewer said PASS;
  a failed run leaves the card "stuck" at that station with the report.
- A YOU station (recording, modelling in Blender, playtesting, approving) waits for the user:
  agents can't do those, so nothing pretends they did.
- Times shown are measured (started, took) or averages of past real runs; nothing is invented.
Each row has its own crew (manager, reviewer and the station workers), created the first time
the row works, so rows run at the same time while one row works one card at a time.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from worlds.agents.models import ConfigError


@dataclass(frozen=True)
class Station:
    key: str
    label: str
    who: str        # "agents" or "you"
    work: str       # what the agents do (or what the user does)
    role: str = "writer"


def _s(key: str, label: str, who: str, work: str, role: str = "writer") -> Station:
    return Station(key, label, who, work, role)


ROWS: dict[str, dict[str, Any]] = {
    "video": {"name": "Media / Video", "color": "#ff5a8a", "stations": [
        _s("idea", "Fresh idea", "agents", "Research the idea: who it's for, the angle, 3 title "
           "options and the hook. Write idea.md.", "researcher"),
        _s("skeleton", "Skeleton built", "agents", "Write the video skeleton: sections with "
           "timings and the point of each. Write skeleton.md."),
        _s("script", "Script written", "agents", "Write the full script from the skeleton, "
           "spoken words only, with on-screen text notes. Write script.md."),
        _s("broll", "B-roll planned", "agents", "Write the B-roll and shot list for every "
           "section (what to film or find, length). Write broll.md."),
        _s("recorded", "Recorded", "you", "Record the voice/video from the script."),
        _s("edited", "Versions", "you", "Edit; make the versions (long, short, thumbnail)."),
        _s("approved", "Approved", "you", "Watch it and approve it."),
    ]},
    "coding": {"name": "Coding", "color": "#4fc3ff", "stations": [
        _s("idea", "Idea", "agents", "Turn the idea into a short brief: what it does, who for, "
           "what done looks like. Write brief.md.", "planner"),
        _s("plan", "Plan", "agents", "Plan the build: files, steps, tests. Write plan.md.",
           "planner"),
        _s("build", "Built", "agents", "Write the code from the plan into files in your "
           "workspace."),
        _s("tested", "Tested", "agents", "Write tests for the code and a TESTING.md of what to "
           "run and what passing looks like."),
        _s("review", "Reviewed", "you", "Run it and the tests on your PC; check it works."),
        _s("shipped", "Shipped", "you", "Ship it."),
    ]},
    "roblox": {"name": "Roblox games", "color": "#7dff9a", "stations": [
        _s("design", "Design", "agents", "Write the game design: core loop, players, progression,"
           " monetisation ideas. Write design.md.", "planner"),
        _s("art", "Art direction", "agents", "Write the art direction: style, palette, lighting,"
           " key props and UI look. Write art.md."),
        _s("scripts", "Scripts", "agents", "Write the core Luau scripts (server-authoritative, "
           "validated remotes) as .luau files."),
        _s("build", "Built in Studio", "you", "Build the place in Roblox Studio with the scripts."),
        _s("playtest", "Playtested", "you", "Playtest; note bugs and fun problems."),
        _s("publish", "Published", "you", "Publish it."),
    ]},
    "modeling": {"name": "3D modeling", "color": "#ffb74d", "stations": [
        _s("brief", "Brief", "agents", "Write the model brief: what, use, poly budget, style, "
           "size. Write brief.md.", "planner"),
        _s("refs", "References", "agents", "Find reference images/pages on the web and list "
           "them with links (never invented). Write refs.md.", "researcher"),
        _s("blockout", "Blockout plan", "agents", "Write the blockout and topology plan: main "
           "shapes, parts, UV and texture plan. Write blockout.md."),
        _s("model", "Modelled", "you", "Model it in Blender."),
        _s("textured", "Textured", "you", "UVs, textures, materials."),
        _s("exported", "Exported", "you", "Export and check it in the target app."),
    ]},
    "music": {"name": "Music", "color": "#b388ff", "stations": [
        _s("brief", "Brief", "agents", "Write the song brief: genre, mood, tempo, key, "
           "references, structure. Write brief.md.", "planner"),
        _s("lyrics", "Lyrics / structure", "agents", "Write the lyrics or the instrumental "
           "arrangement map by section. Write lyrics.md."),
        _s("beat", "Beat made", "you", "Make the beat (JARVIS: 'produce this', or your DAW)."),
        _s("mixed", "Mixed", "you", "Mix it (JARVIS can check the mix)."),
        _s("mastered", "Mastered", "you", "Master it (JARVIS can master a copy)."),
        _s("released", "Released", "you", "Release it."),
    ]},
    "general": {"name": "General", "color": "#90a4ae", "stations": [
        _s("idea", "Idea", "agents", "Research the idea and write what done looks like. Write "
           "idea.md.", "researcher"),
        _s("plan", "Plan", "agents", "Plan the steps. Write plan.md.", "planner"),
        _s("do", "Done by agents", "agents", "Do the work the plan gives to agents; write the "
           "results into files."),
        _s("check", "Checked", "you", "Check the result."),
        _s("done", "Done", "you", "Mark it finished."),
    ]},
}
CREW = ("manager", "reviewer", "planner", "researcher", "writer")
STATES = ("waiting", "queued", "working", "needs_you", "stuck", "done", "archived")


def row_info() -> list[dict[str, Any]]:
    return [{"key": k, "name": r["name"], "color": r["color"],
             "stations": [{"key": s.key, "label": s.label, "who": s.who, "work": s.work}
                          for s in r["stations"]]} for k, r in ROWS.items()]


class Factory:
    """`world` is the AgentWorld (create_agent, start_run, busy, store)."""

    def __init__(self, db: sqlite3.Connection, world: Any,
                 jarvis_projects: Path | None = None,
                 publish: Callable[[str, dict[str, Any]], None] | None = None) -> None:
        self.db, self.world = db, world
        self.jarvis_projects = jarvis_projects
        self.publish = publish or (lambda kind, data: None)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS factory_cards(
            id TEXT PRIMARY KEY, row TEXT NOT NULL, title TEXT NOT NULL, brief TEXT NOT NULL,
            station INTEGER NOT NULL, state TEXT NOT NULL, auto INTEGER NOT NULL DEFAULT 0,
            run TEXT NOT NULL DEFAULT '', started REAL, source TEXT NOT NULL DEFAULT '',
            history TEXT NOT NULL DEFAULT '[]', created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS factory_crews(row TEXT PRIMARY KEY, agents TEXT NOT NULL);
        """)
        # a station run that was going when the World stopped didn't finish: say so
        for r in db.execute("SELECT id, history FROM factory_cards WHERE state='working'"):
            h = json.loads(r[1])
            h.append({"at": time.time(), "by": "system", "ok": False,
                      "note": "the World stopped while the agents were working"})
            db.execute("UPDATE factory_cards SET state='stuck', run='', history=? WHERE id=?",
                       (json.dumps(h), r[0]))
        world.on_finish.append(self._run_finished)

    # --- reading ----------------------------------------------------------------------------
    def _card(self, r: sqlite3.Row | tuple[Any, ...]) -> dict[str, Any]:
        keys = ("id", "row", "title", "brief", "station", "state", "auto", "run", "started",
                "source", "history", "created", "updated")
        d = dict(zip(keys, r, strict=True))
        d["auto"] = bool(d["auto"])
        d["history"] = json.loads(d["history"])
        st = ROWS[d["row"]]["stations"]
        d["station_key"] = st[d["station"]].key if d["station"] < len(st) else "finished"
        d["station_label"] = st[d["station"]].label if d["station"] < len(st) else "Finished"
        d["who"] = st[d["station"]].who if d["station"] < len(st) else ""
        d["usual_seconds"], d["usual_from"] = self.usual(d["row"], d["station"])
        return d

    def cards(self, include_archived: bool = False) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM factory_cards WHERE state != ? OR ? "
                               "ORDER BY created", ("archived", int(include_archived)))
        return [self._card(r) for r in rows]

    def card(self, cid: str) -> dict[str, Any]:
        r = self.db.execute("SELECT * FROM factory_cards WHERE id=?", (cid,)).fetchone()
        if r is None:
            raise KeyError("no such card")
        return self._card(r)

    def usual(self, row: str, station: int) -> tuple[float | None, int]:
        """Average time of past successful agent runs at this station (measured)."""
        took = []
        for (h,) in self.db.execute("SELECT history FROM factory_cards WHERE row=?", (row,)):
            for e in json.loads(h):
                if e.get("station") == station and e.get("by") == "agents" and e.get("ok") \
                        and e.get("seconds") is not None:
                    took.append(float(e["seconds"]))
        return (round(sum(took) / len(took)) if took else None), len(took)

    def board(self) -> dict[str, Any]:
        cards = self.cards()
        crews = {r[0]: json.loads(r[1]) for r in self.db.execute("SELECT * FROM factory_crews")}
        rows = []
        for info in row_info():
            mine = [c for c in cards if c["row"] == info["key"]]
            crew = crews.get(info["key"], {})
            busy = {aid: self.world.status.get(aid, {}) for aid in crew.values()
                    if aid in self.world.busy}
            rows.append({**info, "cards": mine, "crew": crew,
                         "working": [{"agent": a, **s} for a, s in busy.items()]})
        return {"rows": rows, "at": time.time()}

    # --- changing ---------------------------------------------------------------------------
    def _save(self, c: dict[str, Any]) -> dict[str, Any]:
        self.db.execute(
            "UPDATE factory_cards SET station=?, state=?, auto=?, run=?, started=?, history=?, "
            "title=?, brief=?, updated=? WHERE id=?",
            (c["station"], c["state"], int(c["auto"]), c["run"], c["started"],
             json.dumps(c["history"][-200:]), c["title"], c["brief"], time.time(), c["id"]))
        out = self.card(c["id"])
        self.publish("factory.card", {"card": out["id"], "row": out["row"],
                                      "station": out["station"], "state": out["state"]})
        return out

    def _arrive(self, c: dict[str, Any]) -> None:
        """Sets the state for the station the card is now at."""
        st = ROWS[c["row"]]["stations"]
        if c["station"] >= len(st):
            c["state"], c["auto"] = "done", False
        elif st[c["station"]].who == "you":
            c["state"] = "needs_you"
        else:
            c["state"] = "waiting"

    def add(self, row: Any, title: Any, brief: Any = "", source: str = "",
            auto: Any = False) -> dict[str, Any]:
        if row not in ROWS:
            raise ConfigError(f"row must be one of {', '.join(ROWS)}")
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ConfigError("give the project a title (up to 120 characters)")
        if not isinstance(brief, str) or len(brief) > 4000:
            raise ConfigError("the brief is up to 4000 characters")
        now = time.time()
        cid = uuid.uuid4().hex[:10]
        self.db.execute(
            "INSERT INTO factory_cards(id, row, title, brief, station, state, auto, source, "
            "created, updated) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (cid, row, title.strip(), brief.strip(), 0, "waiting", int(bool(auto)),
             source[:200], now, now))
        c = self.card(cid)
        self._arrive(c)
        return self._save(c)

    def move(self, cid: str, station: Any) -> dict[str, Any]:
        """The user moves a card to any station (e.g. back to redo one)."""
        c = self.card(cid)
        n = len(ROWS[c["row"]]["stations"])
        if not isinstance(station, int) or isinstance(station, bool) or not 0 <= station <= n:
            raise ConfigError(f"station must be 0-{n}")
        if c["state"] == "working":
            raise ConfigError("the agents are working on it: stop the run first")
        c["history"].append({"at": time.time(), "by": "you", "station": station,
                             "note": f"moved from station {c['station'] + 1} to "
                                     f"{station + 1}"})
        c["station"], c["run"], c["started"] = station, "", None
        self._arrive(c)
        return self._save(c)

    def approve(self, cid: str, note: Any = "") -> dict[str, Any]:
        """The user did a YOU station: the card moves on."""
        c = self.card(cid)
        if c["state"] != "needs_you":
            raise ConfigError("this card isn't waiting for you")
        c["history"].append({"at": time.time(), "by": "you", "station": c["station"], "ok": True,
                             "note": str(note or "done")[:500]})
        c["station"] += 1
        self._arrive(c)
        return self._save(c)

    def set_auto(self, cid: str, on: Any) -> dict[str, Any]:
        c = self.card(cid)
        c["auto"] = bool(on)
        return self._save(c)

    def archive(self, cid: str) -> dict[str, Any]:
        c = self.card(cid)
        if c["state"] == "working":
            raise ConfigError("the agents are working on it: stop the run first")
        c["state"] = "archived"
        return self._save(c)

    # --- agents at work ---------------------------------------------------------------------
    def crew(self, row: str) -> dict[str, str]:
        """The row's crew (agent ids by job), created on first use; recreated if deleted."""
        r = self.db.execute("SELECT agents FROM factory_crews WHERE row=?", (row,)).fetchone()
        have: dict[str, str] = json.loads(r[0]) if r else {}
        known = {a.id for a in self.world.store.agents()}
        name = ROWS[row]["name"].split(" /")[0]
        for job in CREW:
            if have.get(job) not in known:
                a = self.world.create_agent({"template": job,
                                             "name": f"{name} {job.title()}"})
                have[job] = a["id"]
        self.db.execute("INSERT INTO factory_crews(row, agents) VALUES(?,?) ON CONFLICT(row) "
                        "DO UPDATE SET agents=excluded.agents", (row, json.dumps(have)))
        return have

    def goal_for(self, c: dict[str, Any]) -> str:
        st: Station = ROWS[c["row"]]["stations"][c["station"]]
        before = [e for e in c["history"] if e.get("by") == "agents" and e.get("ok")][-3:]
        prior = "\n\n".join(f"[{ROWS[c['row']]['stations'][e['station']].label}] "
                            f"{e.get('report', '')[:1200]}" for e in before)
        return (f"Project: {c['title']}\nBrief: {c['brief'] or '(none)'}\n\n"
                f"Station: {st.label}. Your job here: {st.work}\n"
                f"Use a {st.role} for the main work. Write real files; the reviewer checks the "
                "files, not claims."
                + (f"\n\nWhat earlier stations produced:\n{prior}" if prior else ""))[:4000]

    async def run(self, cid: str) -> dict[str, Any]:
        """Starts the crew on the card's station; queues it if the crew is busy."""
        c = self.card(cid)
        if c["state"] not in ("waiting", "stuck", "queued"):
            raise ConfigError("agents can only work a card that is waiting at an agent station")
        crew = self.crew(c["row"])
        if any(aid in self.world.busy for aid in crew.values()):
            c["state"] = "queued"
            return self._save(c)
        st: Station = ROWS[c["row"]]["stations"][c["station"]]
        team = [crew["manager"], crew["reviewer"], crew[st.role if st.role in crew else "writer"]]
        if st.role != "writer":
            team.append(crew["writer"])
        run_id = await self.world.start_run(self.goal_for(c), team)
        c["state"], c["run"], c["started"] = "working", run_id, time.time()
        return self._save(c)

    def _run_finished(self, run_id: str, state: str, ok: bool, report: str,
                      review: str) -> Awaitable[None] | None:
        r = self.db.execute("SELECT id FROM factory_cards WHERE run=?", (run_id,)).fetchone()
        if r is None:
            return None
        c = self.card(r[0])
        took = time.time() - (c["started"] or time.time())
        c["history"].append({"at": time.time(), "by": "agents", "station": c["station"],
                             "run": run_id, "ok": ok, "state": state,
                             "seconds": round(took, 1), "report": report[:4000],
                             "review": review[:1500]})
        c["run"], c["started"] = "", None
        if ok:
            c["station"] += 1
            self._arrive(c)
        else:
            c["state"] = "stuck"
        self._save(c)
        return self.pump()

    async def pump(self) -> None:
        """Starts the next cards whose crews are free: queued ones, then auto ones."""
        for c in self.cards():
            if c["state"] == "queued" or (c["auto"] and c["state"] == "waiting"):
                try:
                    await self.run(c["id"])
                except (ConfigError, KeyError):
                    continue

    # --- JARVIS projects --------------------------------------------------------------------
    def jarvis_list(self) -> list[dict[str, Any]]:
        if self.jarvis_projects is None or not self.jarvis_projects.is_dir():
            return []
        have = {c["source"] for c in self.cards(include_archived=True)}
        out = []
        for f in sorted(self.jarvis_projects.glob("*.json"), key=lambda p: -p.stat().st_mtime):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(p, dict) and p.get("title"):
                out.append({"id": f.stem, "title": str(p["title"])[:120],
                            "summary": str(p.get("summary") or "")[:600],
                            "row": guess_row(f"{p.get('title')} {p.get('summary')}"),
                            "on_floor": f"jarvis:{f.stem}" in have})
        return out[:100]

    def from_jarvis(self, pid: Any, row: Any = "") -> dict[str, Any]:
        if not isinstance(pid, str) or not re.fullmatch(r"[\w.-]{1,80}", pid):
            raise ConfigError("bad project id")
        p = next((x for x in self.jarvis_list() if x["id"] == pid), None)
        if p is None:
            raise KeyError("no such JARVIS project")
        steps = ""
        try:
            raw = json.loads((self.jarvis_projects / f"{pid}.json")  # type: ignore[operator]
                             .read_text(encoding="utf-8"))
            steps = "\n".join(f"- {s.get('name')}" for s in raw.get("steps", [])[:12]
                              if isinstance(s, dict))
        except (OSError, ValueError, AttributeError):
            pass
        brief = p["summary"] + (f"\nPlanned steps:\n{steps}" if steps else "")
        return self.add(row or p["row"], p["title"], brief, source=f"jarvis:{pid}")


ROW_WORDS = {
    "roblox": ("roblox", "obby", "tycoon", "simulator", "luau"),
    "video": ("video", "youtube", "reel", "tiktok", "short", "vlog", "edit", "film"),
    "modeling": ("3d", "model", "blender", "sculpt", "mesh", "render"),
    "music": ("song", "beat", "music", "album", "track", "lyrics"),
    "coding": ("app", "code", "website", "bot", "script", "program", "api", "tool"),
}


def guess_row(text: str) -> str:
    low = f" {text.lower()} "
    for row, words in ROW_WORDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words):
            return row
    return "general"
