"""DAWs: which are installed and running, and control of Ableton Live through AbletonOSC.

Detection uses JARVIS's app catalog (Start menu / installed programs / Applications) and the
process list. Ableton control goes through AbletonOSC (a free MIT-licensed Live control-surface
script, https://github.com/ideoforms/AbletonOSC) which listens for OSC on UDP 11000 and answers
on 11001. Every command that changes Live waits for Live's own answer; if Live doesn't answer,
the tool says it isn't connected instead of pretending. Other DAWs get the generated MIDI files
(drag them in, or JARVIS opens the file with the DAW).
"""

from __future__ import annotations

import asyncio
import logging
import socket
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

DAWS = {  # name -> (words in the app name, process names)
    "Ableton Live": (("ableton live",), ("ableton live", "ableton")),
    "FL Studio": (("fl studio",), ("fl64", "fl studio", "fl.exe")),
    "REAPER": (("reaper",), ("reaper",)),
    "Logic Pro": (("logic pro",), ("logic pro",)),
    "Pro Tools": (("pro tools",), ("protools", "pro tools")),
    "Studio One": (("studio one",), ("studio one",)),
    "Bitwig Studio": (("bitwig",), ("bitwig",)),
    "Cubase": (("cubase",), ("cubase",)),
    "GarageBand": (("garageband",), ("garageband",)),
    "LMMS": (("lmms",), ("lmms",)),
}
SETUP_ABLETON = ("To let JARVIS control Ableton Live: download AbletonOSC (free, "
                 "github.com/ideoforms/AbletonOSC), put its folder in Ableton's 'Remote Scripts' "
                 "folder (Documents\\Ableton\\User Library\\Remote Scripts), restart Live, and "
                 "pick AbletonOSC as a Control Surface in Live's Settings > Link, Tempo & MIDI.")


@dataclass
class DawInfo:
    name: str
    installed: bool
    path: str = ""
    version: str = ""
    running: bool = False
    control: str = "MIDI files"     # how JARVIS works with it
    notes: str = ""


def detect(apps: list[Any] | None = None, processes: list[str] | None = None) -> list[DawInfo]:
    if apps is None:
        from jarvis.tools.apps import scan
        apps = scan()
    if processes is None:
        import psutil

        processes = []
        for p in psutil.process_iter(["name"]):
            try:
                processes.append(str(p.info["name"] or "").lower())
            except Exception:  # noqa: BLE001, S112 - a process that went away
                continue
    out = []
    for name, (words, procs) in DAWS.items():
        hit = next((a for a in apps if any(w in a.name.lower() for w in words)), None)
        running = any(any(pn in p for pn in procs) for p in processes)
        if hit is None and not running:
            continue
        info = DawInfo(name, hit is not None, getattr(hit, "path", ""),
                       getattr(hit, "version", ""), running)
        if name == "Ableton Live":
            info.control = "AbletonOSC (full control) or MIDI files"
            info.notes = SETUP_ABLETON
        out.append(info)
    return out


# --- OSC (just enough of the protocol) ------------------------------------------------------
def _pad(b: bytes) -> bytes:
    return b + b"\0" * (4 - len(b) % 4)


def osc_message(address: str, *args: Any) -> bytes:
    tags, data = ",", b""
    for a in args:
        if isinstance(a, bool):
            tags += "T" if a else "F"
        elif isinstance(a, int):
            tags, data = tags + "i", data + struct.pack(">i", a)
        elif isinstance(a, float):
            tags, data = tags + "f", data + struct.pack(">f", a)
        else:
            tags, data = tags + "s", data + _pad(str(a).encode())
    return _pad(address.encode()) + _pad(tags.encode()) + data


def osc_parse(packet: bytes) -> tuple[str, list[Any]]:
    def string(i: int) -> tuple[str, int]:
        end = packet.index(b"\0", i)
        return packet[i:end].decode(errors="replace"), (end // 4 + 1) * 4

    addr, i = string(0)
    tags, i = string(i)
    args: list[Any] = []
    for t in tags[1:]:
        if t == "i":
            args.append(struct.unpack(">i", packet[i:i + 4])[0])
            i += 4
        elif t == "f":
            args.append(round(struct.unpack(">f", packet[i:i + 4])[0], 4))
            i += 4
        elif t == "s":
            s, i = string(i)
            args.append(s)
        elif t in "TF":
            args.append(t == "T")
    return addr, args


@dataclass
class Ableton:
    host: str = "127.0.0.1"
    send_port: int = 11000
    reply_port: int = 11001
    timeout: float = 2.0
    last_ok: str = ""
    last_error: str = ""
    history: list[str] = field(default_factory=list)

    def _ask(self, address: str, *args: Any, wait: bool = True) -> list[Any] | None:
        """Sends one OSC message; with wait, returns Live's reply args (None = no answer)."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rx:
            rx.settimeout(self.timeout)
            if wait:
                try:
                    rx.bind((self.host, self.reply_port))
                except OSError as e:
                    self.last_error = f"reply port {self.reply_port} is busy ({e.strerror})"
                    return None
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                tx.sendto(osc_message(address, *args), (self.host, self.send_port))
            if not wait:
                return []
            deadline = time.monotonic() + self.timeout
            while time.monotonic() < deadline:
                try:
                    data, _ = rx.recvfrom(65536)
                except TimeoutError:
                    break
                except OSError:
                    break
                addr, got = osc_parse(data)
                if addr == address or addr == "/live/error":
                    if addr == "/live/error":
                        self.last_error = " ".join(map(str, got))
                        return None
                    return got
        self.last_error = "Ableton Live didn't answer (is it open with AbletonOSC set up?)"
        return None

    def _done(self, what: str) -> str:
        self.last_ok = f"{time.strftime('%H:%M:%S')} {what}"
        self.history.append(self.last_ok)
        return what

    def connected(self) -> bool:
        return self._ask("/live/test") is not None

    def status(self) -> dict[str, Any]:
        ok = self.connected()
        out: dict[str, Any] = {"connected": ok, "last_ok": self.last_ok,
                               "error": "" if ok else self.last_error}
        if ok:
            v = self._ask("/live/application/get/version")
            if v:
                out["version"] = ".".join(str(x) for x in v)
            t = self._ask("/live/song/get/tempo")
            if t:
                out["tempo"] = t[0]
            n = self._ask("/live/song/get/num_tracks")
            if n:
                out["tracks"] = n[0]
        return out

    def set_tempo(self, bpm: float) -> str:
        self._ask("/live/song/set/tempo", float(bpm), wait=False)
        got = self._ask("/live/song/get/tempo")
        if not got or abs(float(got[0]) - bpm) > 0.01:
            raise ConnectionError(self.last_error or "Live didn't take the tempo")
        return self._done(f"tempo set to {bpm:g} BPM (Live confirmed {got[0]:g})")

    def play(self, on: bool = True) -> str:
        self._ask("/live/song/start_playing" if on else "/live/song/stop_playing", wait=False)
        got = self._ask("/live/song/get/is_playing")
        if got is None or bool(got[0]) != on:
            raise ConnectionError(self.last_error or "Live didn't confirm playback")
        return self._done("playing" if on else "stopped")

    def add_midi_clip(self, name: str, notes: list[Any], length_beats: float) -> str:
        """New MIDI track at the end, a clip in its first slot, the notes in it; checks the
        note count Live reports back."""
        before = self._ask("/live/song/get/num_tracks")
        if before is None:
            raise ConnectionError(self.last_error)
        idx = int(before[0])
        self._ask("/live/song/create_midi_track", -1, wait=False)
        after = self._ask("/live/song/get/num_tracks")
        if not after or int(after[0]) != idx + 1:
            raise ConnectionError("Live didn't create the track")
        self._ask("/live/track/set/name", idx, name, wait=False)
        self._ask("/live/clip_slot/create_clip", idx, 0, float(length_beats), wait=False)
        flat: list[Any] = [idx, 0]
        for n in notes:
            flat += [int(n.pitch), float(n.start), float(n.length), int(n.velocity), False]
        for i in range(2, len(flat), 5 * 200):  # in chunks so packets stay small
            self._ask("/live/clip/add/notes", *flat[:2], *flat[i:i + 5 * 200], wait=False)
        got = self._ask("/live/clip/get/notes", idx, 0)
        count = (len(got) - 2) // 5 if got else 0
        if count < len(notes):
            raise ConnectionError(f"Live has {count} of {len(notes)} notes in the clip")
        return self._done(f"track {idx + 1} '{name}' with a {length_beats:g}-beat clip of "
                          f"{count} notes (Live confirmed)")


async def run(fn: Callable[..., Any], *args: Any) -> Any:
    return await asyncio.to_thread(fn, *args)
