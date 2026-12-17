# ruff: noqa: E501  (the app notes table reads best one app per line)
"""JARVIS knows the apps on this PC: every installed app (Start menu + the Windows installed-
programs list, or the Applications folders on a Mac / .desktop files on Linux), with its
publisher and version, what kind of app it is, what it does and how to use it.

What an app does comes from (1) the notes below for common apps, written for JARVIS, or (2) a
real web search done only when the user asks about that one app, saved in
<data>/apps_learned.json so he looks it up once. Nothing is made up: an app he has no note for
and hasn't looked up is shown as "not looked up yet". The app list itself never leaves the PC.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CACHE_S = 6 * 3600       # the installed list is rescanned at most every 6 hours (or on ask)
LEARNED_MAX = 400

# (words that identify it, category, what it is, how to use it). Matching: all words of an
# entry appear in the app's name (lowercase). Most specific (more words) wins.
NOTES: list[tuple[str, str, str, str]] = [
    ("chrome", "browser", "Google's web browser.", "Type an address or search in the top bar; Ctrl+T new tab, Ctrl+Shift+T reopens a closed tab, Ctrl+H history."),
    ("edge", "browser", "Microsoft's web browser (built on Chromium), comes with Windows.", "Same keys as Chrome; the sidebar has Copilot; Ctrl+Shift+N private window."),
    ("firefox", "browser", "Mozilla's open-source web browser.", "Ctrl+T new tab, Ctrl+Shift+P private window, add-ons from the menu."),
    ("opera", "browser", "Opera web browser (Opera GX is the gaming version).", "Sidebar for messengers; GX Control limits RAM/CPU use."),
    ("brave", "browser", "Privacy-focused browser that blocks ads and trackers.", "Shields icon in the address bar turns blocking up or down per site."),
    ("discord", "chat", "Voice, video and text chat for communities and friends (servers and DMs).", "Join voice channels on the left, Ctrl+K quick switcher, right-click a user for options; his own JARVIS bot also lives here."),
    ("slack", "chat", "Team chat for work: channels, threads and calls.", "Ctrl+K jump to a channel, @mention people, threads keep side talk tidy."),
    ("teams", "chat", "Microsoft Teams: work/school chat, meetings and calls.", "Calendar tab for meetings, Chat for 1:1s, share screen from the meeting bar."),
    ("zoom", "chat", "Video meetings.", "Join with a meeting ID; Alt+A mute, Alt+V video, Alt+S share screen."),
    ("whatsapp", "chat", "WhatsApp desktop: messages and calls linked to the phone.", "Link by scanning the QR code with the phone app."),
    ("telegram", "chat", "Telegram messenger.", "Chats sync from the cloud; Ctrl+F search."),
    ("skype", "chat", "Skype calls and chat (Microsoft).", "Being replaced by Teams."),
    ("steam", "games", "Valve's PC game store and launcher.", "Library tab lists games; right-click a game > Properties to verify files or set launch options; Shift+Tab overlay in game."),
    ("epic games", "games", "Epic Games Store launcher (Fortnite, free weekly games).", "Library to install/launch; claim free games in the Store tab."),
    ("battle.net", "games", "Blizzard's launcher (Call of Duty, Overwatch, WoW).", "Pick the game on the left, Play; settings cog for install folder."),
    ("ea app", "games", "EA's game launcher (formerly Origin).", "Library > game > Play; repair from the game's menu."),
    ("ubisoft connect", "games", "Ubisoft's launcher.", "Games tab; overlay with Shift+F2."),
    ("xbox", "games", "Xbox app: PC Game Pass games, friends and party chat.", "Install Game Pass games; Win+G opens the Game Bar overlay."),
    ("roblox player", "games", "Plays Roblox games.", "Games launch from the Roblox website or app; Esc for the in-game menu."),
    ("roblox studio", "game dev", "Roblox's editor for building and scripting Roblox games (Luau).", "Explorer and Properties panels; Play/Stop to test; scripts go in ServerScriptService / StarterPlayer; publish from File > Publish to Roblox."),
    ("minecraft", "games", "Minecraft launcher.", "Pick Java or Bedrock edition, then Play; mods need Java edition."),
    ("unity", "game dev", "Unity game engine and editor (C#).", "Unity Hub manages versions and projects; Scene/Game views, Inspector for components, Play to test."),
    ("unreal", "game dev", "Unreal Engine (Epic) game engine (C++ and Blueprints).", "Launched from the Epic launcher; Content Browser for assets, Play in editor to test."),
    ("godot", "game dev", "Free open-source game engine (GDScript/C#).", "Scenes are trees of nodes; F5 runs the project."),
    ("blender", "3d", "Free 3D modelling, sculpting, animation and rendering suite.", "Tab toggles Edit mode; G/R/S move/rotate/scale; F12 renders; File > Export for FBX/glTF (e.g. to Roblox)."),
    ("maya", "3d", "Autodesk Maya: professional 3D animation and modelling.", "Hotbox with Space; W/E/R move/rotate/scale."),
    ("3ds max", "3d", "Autodesk 3ds Max: 3D modelling and rendering.", "Modifier stack on the right; F9 quick render."),
    ("cinema 4d", "3d", "Maxon Cinema 4D: 3D motion graphics.", "Object manager top right; Ctrl+R renders the view."),
    ("zbrush", "3d", "Digital sculpting.", "Draw on a 3D tool with brushes; Shift smooths."),
    ("substance", "3d", "Adobe Substance: 3D texturing/materials (Painter, Designer).", "Paint materials straight on a 3D model, then export texture maps."),
    ("visual studio code", "coding", "VS Code: Microsoft's free code editor with extensions.", "Ctrl+P open file, Ctrl+Shift+P command palette, Ctrl+` terminal, extensions on the left bar."),
    ("visual studio", "coding", "Visual Studio: Microsoft's full IDE for C#, C++ and .NET.", "F5 debug, Ctrl+Shift+B build, Solution Explorer for files."),
    ("cursor", "coding", "Cursor: AI code editor built on VS Code.", "Ctrl+K edit with AI, Ctrl+L chat about the code."),
    ("pycharm", "coding", "JetBrains Python IDE.", "Shift twice searches everything; run configs top right."),
    ("intellij", "coding", "JetBrains Java/Kotlin IDE.", "Shift twice searches everything; Alt+Enter quick fixes."),
    ("rider", "coding", "JetBrains .NET/C# IDE (also Unity/Unreal).", "Shift twice searches everything."),
    ("android studio", "coding", "Google's IDE for Android apps.", "Device manager runs emulators; Run puts the app on a phone or emulator."),
    ("github desktop", "coding", "GitHub Desktop: Git commits, branches and pushes without commands.", "Changes tab to commit, Push origin to upload, Branch menu to switch; the user pushes JARVIS's repos with it."),
    ("git", "coding", "Git version control (command line, Git Bash).", "git status, git add, git commit -m, git push."),
    ("python", "coding", "The Python language runtime.", "Run scripts with python file.py; pip installs packages."),
    ("node.js", "coding", "Node.js JavaScript runtime (with npm).", "node file.js; npm install; npm run dev."),
    ("docker", "coding", "Docker Desktop: runs apps in containers.", "docker compose up; containers listed in the app."),
    ("ollama", "ai", "Runs AI language models locally; JARVIS's own brain runs on it.", "Runs in the tray; models with `ollama list` / `ollama pull`. Don't quit it while JARVIS is running."),
    ("lm studio", "ai", "Runs local AI models with a chat window.", "Search and download a model, then chat or start its local server."),
    ("claude", "ai", "Claude desktop app (Anthropic's AI assistant).", "Chat, projects and code; can be connected to tools."),
    ("chatgpt", "ai", "ChatGPT desktop app (OpenAI).", "Alt+Space quick chat."),
    ("obs", "media", "OBS Studio: free screen recording and live streaming.", "Add Sources (display, window, camera) to a Scene, Start Recording or Start Streaming; Settings > Output for quality."),
    ("streamlabs", "media", "Streamlabs Desktop: streaming built on OBS with alerts and widgets.", "Add a scene, connect Twitch/YouTube, Go Live."),
    ("premiere", "media", "Adobe Premiere Pro: video editing.", "Import clips, drag to the timeline, C razor, export with Ctrl+M."),
    ("after effects", "media", "Adobe After Effects: motion graphics and effects.", "Compositions with layers and keyframes; Ctrl+M render queue."),
    ("davinci resolve", "media", "DaVinci Resolve: free pro video editing and colour.", "Pages along the bottom: Media, Cut, Edit, Fusion, Color, Fairlight, Deliver."),
    ("capcut", "media", "CapCut: easy video editing (TikTok's editor).", "Drop clips on the timeline; auto captions under Text; export top right."),
    ("photoshop", "media", "Adobe Photoshop: photo editing and image design.", "Layers panel; B brush, V move, Ctrl+T transform, generative fill in the context bar."),
    ("illustrator", "media", "Adobe Illustrator: vector graphics.", "Pen tool P, shapes, Artboards for pages."),
    ("gimp", "media", "Free image editor (like Photoshop).", "Layers dock; Filters menu."),
    ("paint.net", "media", "Simple free image editor for Windows.", "Layers, effects and adjustments menus."),
    ("krita", "media", "Free digital painting app.", "Brushes on the right; Tab hides panels."),
    ("audacity", "media", "Free audio recorder and editor.", "Red button records; select and Effect menu; export as MP3/WAV."),
    ("fl studio", "media", "FL Studio: music production (DAW).", "Channel rack for patterns, Playlist to arrange, Mixer for effects."),
    ("ableton", "media", "Ableton Live: music production (DAW).", "Session view for clips, Arrangement for the song."),
    ("vlc", "media", "VLC: plays almost any video or audio file.", "Drag a file in; Space pause, F fullscreen, Media > Convert."),
    ("spotify", "media", "Spotify music and podcasts.", "Search, Your Library; Ctrl+Space can't be global, but JARVIS's media keys work."),
    ("itunes", "media", "Apple iTunes: music and iPhone backups.", ""),
    ("handbrake", "media", "Free video converter/compressor.", "Open a video, pick a preset, Start Encode."),
    ("nvidia app", "system", "NVIDIA app: graphics drivers, game settings and the overlay (ShadowPlay recording).", "Drivers tab updates the GPU driver; Alt+Z overlay; Alt+F10 saves the last moments."),
    ("geforce experience", "system", "NVIDIA GeForce Experience: drivers and game recording (older than the NVIDIA app).", "Alt+Z overlay."),
    ("amd software", "system", "AMD Adrenalin: graphics drivers and settings.", "Alt+R opens it; performance tuning and recording."),
    ("icue", "system", "Corsair iCUE: RGB lighting, fans and peripherals.", ""),
    ("armoury crate", "system", "ASUS Armoury Crate: motherboard/laptop lighting, fans and drivers.", ""),
    ("logi", "system", "Logitech software (G HUB / Options+): mouse, keyboard and headset settings.", ""),
    ("razer synapse", "system", "Razer Synapse: Razer device settings and lighting.", ""),
    ("msi afterburner", "system", "MSI Afterburner: GPU overclocking and the FPS overlay.", "Sliders for clock and fan; overlay via RivaTuner."),
    ("cpu-z", "system", "Shows CPU, RAM and motherboard details.", ""),
    ("hwmonitor", "system", "Shows temperatures, fans and voltages.", ""),
    ("crystaldisk", "system", "Disk health (CrystalDiskInfo) or speed test (CrystalDiskMark).", ""),
    ("7-zip", "files", "7-Zip: free file archiver (zip, 7z, rar).", "Right-click a file > 7-Zip > Extract or Add to archive."),
    ("winrar", "files", "WinRAR: archive tool for rar and zip.", "Right-click > Extract here."),
    ("everything", "files", "Everything: instant file name search for the whole PC.", "Type part of a name; results appear immediately."),
    ("onedrive", "files", "Microsoft OneDrive: cloud storage synced with a folder.", "Cloud icon in the tray shows sync status."),
    ("google drive", "files", "Google Drive for desktop: Drive files as a drive letter.", ""),
    ("dropbox", "files", "Dropbox cloud storage.", ""),
    ("qbittorrent", "files", "qBittorrent: open-source torrent client.", ""),
    ("word", "office", "Microsoft Word: documents.", "Styles on the Home tab; Ctrl+S save; File > Export > PDF."),
    ("excel", "office", "Microsoft Excel: spreadsheets and formulas.", "Formulas start with =; Ctrl+T makes a table; Insert > Chart."),
    ("powerpoint", "office", "Microsoft PowerPoint: slide decks.", "F5 presents; Designer gives layout ideas."),
    ("outlook", "office", "Microsoft Outlook: email and calendar.", ""),
    ("onenote", "office", "Microsoft OneNote: notebooks.", ""),
    ("notion", "office", "Notion: notes, docs and databases.", "/ for blocks; pages nest inside pages."),
    ("obsidian", "office", "Obsidian: Markdown notes in a local vault, linked with [[links]].", "Ctrl+O open note, Ctrl+P commands, graph view; the user's Code Vault is an Obsidian vault."),
    ("acrobat", "office", "Adobe Acrobat (Reader): PDFs.", "Fill & Sign for forms; Ctrl+F search."),
    ("libreoffice", "office", "Free office suite (Writer, Calc, Impress).", ""),
    ("notepad++", "coding", "Notepad++: fast text/code editor.", "Tabs for files; Ctrl+F find, Ctrl+H replace, Language menu for highlighting."),
    ("windows terminal", "system", "Windows Terminal: tabs for PowerShell, Command Prompt and WSL.", "Ctrl+Shift+T new tab; dropdown picks the shell."),
    ("powershell", "system", "PowerShell command shell.", ""),
    ("task manager", "system", "Windows Task Manager: running apps, CPU/RAM use, startup apps.", "Ctrl+Shift+Esc; End task on a frozen app."),
    ("tailscale", "system", "Tailscale: private network between your devices (used by Linked PCs when apart).", "Sign in with the same account on every PC."),
    ("anydesk", "system", "AnyDesk remote desktop.", "Only give your address to people you trust."),
    ("teamviewer", "system", "TeamViewer remote desktop.", "Only give your ID and password to people you trust."),
    ("parsec", "system", "Parsec: low-latency remote desktop for games.", ""),
    ("malwarebytes", "security", "Malwarebytes anti-malware scanner.", "Scan button runs a full check."),
    ("bitwarden", "security", "Bitwarden password manager.", ""),
    ("1password", "security", "1Password password manager.", ""),
    ("nordvpn", "security", "NordVPN VPN client.", ""),
    ("proton", "security", "Proton apps (VPN, Mail, Pass, Drive).", ""),
    ("jarvis", "ai", "JARVIS itself: this assistant (made by XotiicTech).", ""),
    ("xvault", "coding", "XVault Code Builder: the user's own desktop app for planning coding and Roblox projects.", ""),
]

CATEGORIES = sorted({n[1] for n in NOTES} | {"other"})


@dataclass
class App:
    name: str
    publisher: str = ""
    version: str = ""
    path: str = ""          # what opens it (shortcut / .app / .desktop / exe)
    category: str = "other"
    what: str = ""
    how: str = ""
    source: str = ""        # "notes" | "web" | ""


def note_for(name: str) -> tuple[str, str, str] | None:
    low = name.lower()
    best: tuple[int, tuple[str, str, str]] | None = None
    for words, cat, what, how in NOTES:
        ws = words.split()
        if all(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low) for w in ws):
            score = sum(len(w) for w in ws)
            if best is None or score > best[0]:
                best = (score, (cat, what, how))
    return best[1] if best else None


def windows_registry_apps() -> list[App]:
    """The Windows installed-programs list (same as Settings > Apps): name, publisher,
    version. Updates/drivers/runtimes the user never sees are skipped."""
    if sys.platform != "win32":
        return []
    import winreg

    out: list[App] = []
    keys = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
    for hive, path in keys:
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as k:
                        def val(n: str, k: Any = k) -> str:
                            try:
                                return str(winreg.QueryValueEx(k, n)[0])
                            except OSError:
                                return ""
                        name = val("DisplayName")
                        if (not name or val("SystemComponent") == "1" or val("ParentKeyName")
                                or re.search(r"\b(KB\d{6,}|Update for|Redistributable|"
                                             r"Runtime|SDK|Driver)\b", name, re.I)):
                            continue
                        out.append(App(name[:120], val("Publisher")[:80],
                                       val("DisplayVersion")[:40],
                                       val("DisplayIcon").split(",")[0].strip('"')[:300]))
                except OSError:
                    continue
    return out


def scan(launchable: Callable[[], dict[str, str]] | None = None,
         registry: Callable[[], list[App]] = windows_registry_apps) -> list[App]:
    """Every app: Start menu / Applications entries (they can be opened) merged with the
    installed-programs list (publisher, version)."""
    if launchable is None:
        from jarvis.tools.control import installed_apps
        launchable = installed_apps
    apps: dict[str, App] = {}
    for low, path in launchable().items():
        # either slash: a Windows path read on Mac/Linux (tests) is split right too
        name = re.split(r"[\\/]", path)[-1].rsplit(".", 1)[0] if path else low
        apps[low] = App(name=name or low, path=path)
    for a in registry():
        low = a.name.lower()
        match = apps.get(low) or next((v for k, v in apps.items()
                                       if len(k) > 3 and (k in low or low in k)), None)
        if match is not None:
            match.publisher = match.publisher or a.publisher
            match.version = match.version or a.version
        else:
            apps[low] = a
    for a in apps.values():
        n = note_for(a.name)
        if n:
            a.category, a.what, a.how = n
            a.source = "notes"
    return sorted(apps.values(), key=lambda a: a.name.lower())


Search = Callable[[str], Awaitable[str]]


class AppKnowledge:
    """The catalog JARVIS's tools read. Scans lazily (in a thread) and caches."""

    def __init__(self, data_dir: Path, search: Search | None = None,
                 scanner: Callable[[], list[App]] = scan) -> None:
        self.learned_path = data_dir / "apps_learned.json"
        self.search, self.scanner = search, scanner
        self._apps: list[App] = []
        self._at = 0.0
        self._lock = asyncio.Lock()

    def _learned(self) -> dict[str, dict[str, str]]:
        try:
            d = json.loads(self.learned_path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    async def apps(self, refresh: bool = False) -> list[App]:
        async with self._lock:
            if refresh or not self._apps or time.time() - self._at > CACHE_S:
                found = await asyncio.to_thread(self.scanner)
                learned = await asyncio.to_thread(self._learned)
                for a in found:
                    got = learned.get(a.name.lower())
                    if not a.what and got:
                        a.category = got.get("category", "other")
                        a.what, a.how, a.source = got.get("what", ""), "", "web"
                self._apps, self._at = found, time.time()
            return self._apps

    async def summary(self) -> str:
        apps = await self.apps()
        counts: dict[str, int] = {}
        for a in apps:
            counts[a.category] = counts.get(a.category, 0) + 1
        parts = ", ".join(f"{c} {n}" for c, n in sorted(counts.items(), key=lambda x: -x[1]))
        return f"{len(apps)} apps ({parts})"

    async def find(self, name: str) -> App | None:
        from jarvis.tools.control import find_app

        apps = await self.apps()
        by = {a.name.lower(): a for a in apps}
        hit = find_app(name, {k: k for k in by})
        return by[hit[0]] if hit else None

    async def learn(self, app: App) -> App:
        """Looks one app up on the web (only its name and publisher are sent) and saves what
        the first results say. Used only when the user asks about that app."""
        if self.search is None or app.what:
            return app
        q = f"what is {app.name} {app.publisher} software".strip()
        try:
            res = await self.search(q)
        except Exception:  # noqa: BLE001 - offline: say so instead of guessing
            log.info("app lookup failed", exc_info=True)
            return app
        lines = [ln.strip() for ln in res.splitlines() if ln.strip()]
        snippets = [ln for ln in lines if not re.match(r"^(\d+\.|https?://|\(|Results for)", ln)
                    and len(ln) > 40][:2]
        if not snippets:
            return app
        app.what, app.source = " ".join(snippets)[:400], "web"
        learned = self._learned()
        learned[app.name.lower()] = {"what": app.what, "category": app.category,
                                     "at": time.strftime("%Y-%m-%d")}
        if len(learned) > LEARNED_MAX:
            learned = dict(list(learned.items())[-LEARNED_MAX:])
        await asyncio.to_thread(self.learned_path.write_text, json.dumps(learned, indent=1),
                                "utf-8")
        return app


def describe(a: App) -> str:
    bits = [a.name]
    if a.publisher:
        bits.append(f"by {a.publisher}")
    if a.version:
        bits.append(f"v{a.version}")
    head = " ".join(bits) + f" [{a.category}]"
    what = a.what or "Not looked up yet."
    src = " (from a web search)" if a.source == "web" else ""
    how = f"\n  How: {a.how}" if a.how else ""
    opens = "" if a.path else "\n  (no Start menu entry: may be a background program)"
    return f"{head}\n  What: {what}{src}{how}{opens}"


def install(box: Any, know: AppKnowledge) -> None:
    from jarvis.core.permissions import Risk
    from jarvis.tools.base import Param, Tool

    async def list_apps(a: dict[str, Any]) -> str:
        apps = await know.apps(refresh=bool(a.get("refresh")))
        cat, q = str(a.get("category") or "").lower(), str(a.get("query") or "").lower()
        pick = [x for x in apps if (not cat or x.category == cat)
                and (not q or q in f"{x.name} {x.publisher} {x.what}".lower())]
        if not pick:
            return "No installed app matches that."
        lines = [f"- {x.name}" + (f" ({x.publisher})" if x.publisher else "")
                 + f" [{x.category}]" + (f": {x.what[:90]}" if x.what else "")
                 for x in pick[:80]]
        more = f"\n(and {len(pick) - 80} more: narrow it down)" if len(pick) > 80 else ""
        return f"{len(pick)} of {len(apps)} installed apps:\n" + "\n".join(lines) + more

    async def about_app(a: dict[str, Any]) -> str:
        app = await know.find(str(a.get("name") or ""))
        if app is None:
            return "That app isn't installed on this PC (by that name)."
        if not app.what:
            app = await know.learn(app)
        return describe(app)

    box.add(Tool("list_apps", "List the apps installed on this PC (every one, with publisher "
                 "and kind), optionally by category or a search word. Use it when the user "
                 "asks what apps they have, which app does something, or before suggesting an "
                 f"app. Categories: {', '.join(CATEGORIES)}.", Risk.SAFE, list_apps,
                 {"category": Param("string", "Only this category", enum=tuple(CATEGORIES)),
                  "query": Param("string", "A word to look for", max_len=60),
                  "refresh": Param("boolean", "Rescan now (after installing something)")},
                 (), summary=lambda a: "List installed apps"))
    box.add(Tool("about_app", "What an installed app is, who made it, its version and how to "
                 "use it (looked up on the web once if you have no note for it). Use it when "
                 "the user asks what an app is or how to do something in it.", Risk.SAFE,
                 about_app, {"name": Param("string", "The app's name", max_len=100)},
                 ("name",), summary=lambda a: f"About {a.get('name')}"))


def _asdict(a: App) -> dict[str, Any]:  # for the UI later
    return asdict(a)
