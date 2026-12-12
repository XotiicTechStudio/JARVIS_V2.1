"""Standard MIDI Files (type 1), written and read without extra libraries.

A Track is a list of Notes in beats (quarter notes); write() turns them into delta-timed
events at PPQ ticks per beat. read() parses any SMF type 0/1 back into Notes (used to check
our own files and to load the user's MIDI)."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

PPQ = 480
DRUM_CHANNEL = 9   # General MIDI channel 10


@dataclass
class Note:
    pitch: int        # 0-127
    start: float      # in beats
    length: float     # in beats
    velocity: int = 100
    glide: bool = False   # an 808 slide into this note (pitch bend from the previous note)

    def __post_init__(self) -> None:
        self.pitch = max(0, min(127, int(self.pitch)))
        self.velocity = max(1, min(127, int(self.velocity)))
        self.length = max(1 / 64, float(self.length))
        self.start = max(0.0, float(self.start))


@dataclass
class Track:
    name: str
    notes: list[Note] = field(default_factory=list)
    channel: int = 0
    program: int = 0          # General MIDI instrument (ignored on the drum channel)
    bend_range: int = 12      # semitones (for 808 glides)

    def end(self) -> float:
        return max((n.start + n.length for n in self.notes), default=0.0)


def _vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _chunk(kind: bytes, data: bytes) -> bytes:
    return kind + struct.pack(">I", len(data)) + data


def _meta(kind: int, data: bytes) -> bytes:
    return bytes([0xFF, kind]) + _vlq(len(data)) + data


def _track_bytes(events: list[tuple[int, int, bytes]]) -> bytes:
    """events: (tick, order, raw) -> one MTrk with delta times (note-offs before note-ons
    at the same tick so repeated notes retrigger)."""
    events.sort(key=lambda e: (e[0], e[1]))
    out, last = bytearray(), 0
    for tick, _, raw in events:
        out += _vlq(tick - last) + raw
        last = tick
    out += _vlq(0) + _meta(0x2F, b"")
    return _chunk(b"MTrk", bytes(out))


def _bend_value(semis: float, bend_range: int) -> int:
    v = int(round(8192 + 8191 * max(-1.0, min(1.0, semis / bend_range))))
    return max(0, min(16383, v))


def write(path: Path, tracks: list[Track], bpm: float, time_sig: tuple[int, int] = (4, 4),
          title: str = "") -> Path:
    if not 20 <= bpm <= 300:
        raise ValueError("BPM must be 20-300")
    num, den = time_sig
    if den not in (2, 4, 8, 16) or not 1 <= num <= 32:
        raise ValueError("time signature must look like 4/4, 3/4, 6/8")
    tempo = int(round(60_000_000 / bpm))
    head = [(0, 0, _meta(0x51, tempo.to_bytes(3, "big"))),
            (0, 0, _meta(0x58, bytes([num, den.bit_length() - 1, 24, 8])))]
    if title:
        head.append((0, 0, _meta(0x03, title.encode("utf-8")[:120])))
    chunks = [_track_bytes(head)]
    for t in tracks:
        ch = t.channel & 0x0F
        ev: list[tuple[int, int, bytes]] = [(0, 0, _meta(0x03, t.name.encode("utf-8")[:60]))]
        if ch != DRUM_CHANNEL:
            ev.append((0, 1, bytes([0xC0 | ch, t.program & 0x7F])))
        glides = any(n.glide for n in t.notes)
        if glides:  # pitch-bend range (RPN 0) so a glide can reach the next note
            for cc, val in ((101, 0), (100, 0), (6, t.bend_range), (38, 0)):
                ev.append((0, 1, bytes([0xB0 | ch, cc, val])))
        notes = sorted(t.notes, key=lambda n: n.start)
        prev: Note | None = None
        for n in notes:
            on = int(round(n.start * PPQ))
            off = max(on + 1, int(round((n.start + n.length) * PPQ)))
            pitch = n.pitch
            if n.glide and prev is not None and abs(n.pitch - prev.pitch) <= t.bend_range:
                # slide: keep the previous pitch sounding and bend to the new one over 1/8 beat
                steps = 6
                for i in range(1, steps + 1):
                    v = _bend_value((n.pitch - prev.pitch) * i / steps, t.bend_range)
                    tick = on + int(PPQ / 8 * i / steps)
                    ev.append((tick, 2, bytes([0xE0 | ch, v & 0x7F, v >> 7])))
                ev.append((off, 0, bytes([0xE0 | ch, 0x00, 0x40])))  # bend back to centre
                pitch = prev.pitch
            ev.append((on, 3, bytes([0x90 | ch, pitch, n.velocity])))
            ev.append((off, 0, bytes([0x80 | ch, pitch, 0])))
            prev = n
        chunks.append(_track_bytes(ev))
    header = _chunk(b"MThd", struct.pack(">HHH", 1, len(chunks), PPQ))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(header + b"".join(chunks))
    tmp.replace(path)
    return path


def _read_vlq(body: bytes, i: int) -> tuple[int, int]:
    v = 0
    while True:
        if i >= len(body):
            raise ValueError("damaged MIDI event")
        b = body[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


@dataclass
class MidiFile:
    ppq: int
    bpm: float
    time_sig: tuple[int, int]
    tracks: list[Track]


def read(path: Path) -> MidiFile:
    """Parses a Standard MIDI File. Raises ValueError for anything that isn't one."""
    data = path.read_bytes()
    if data[:4] != b"MThd" or len(data) < 14:
        raise ValueError("not a MIDI file")
    hlen = struct.unpack(">I", data[4:8])[0]
    fmt, ntrk, div = struct.unpack(">HHH", data[8:14])
    if fmt > 1 or div & 0x8000:
        raise ValueError("only type 0/1 MIDI files with beat timing are supported")
    pos, bpm, sig = 8 + hlen, 120.0, (4, 4)
    tracks: list[Track] = []
    for _ in range(ntrk):
        if data[pos:pos + 4] != b"MTrk":
            raise ValueError("damaged MIDI track")
        ln = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        body, pos = data[pos + 8:pos + 8 + ln], pos + 8 + ln
        i, tick, status = 0, 0, 0
        name, program, chan = "", 0, 0
        held: dict[tuple[int, int], tuple[int, int]] = {}
        notes: list[Note] = []

        while i < len(body):
            dt, i = _read_vlq(body, i)
            tick += dt
            b = body[i]
            if b & 0x80:
                status, i = b, i + 1
            if status == 0xFF:
                kind = body[i]
                i += 1
                n, i = _read_vlq(body, i)
                d = body[i:i + n]
                i += n
                if kind == 0x51 and n == 3:
                    bpm = round(60_000_000 / int.from_bytes(d, "big"), 3)
                elif kind == 0x58 and n >= 2:
                    sig = (d[0], 2 ** d[1])
                elif kind == 0x03:
                    name = d.decode("utf-8", "replace")
                elif kind == 0x2F:
                    break
                continue
            if status in (0xF0, 0xF7):
                n, i = _read_vlq(body, i)
                i += n
                continue
            kind, ch = status & 0xF0, status & 0x0F
            size = 1 if kind in (0xC0, 0xD0) else 2
            d = body[i:i + size]
            i += size
            if kind == 0xC0:
                program, chan = d[0], ch
            elif kind == 0x90 and d[1] > 0:
                held[(ch, d[0])] = (tick, d[1])
                chan = ch
            elif kind in (0x80, 0x90):
                st = held.pop((ch, d[0]), None)
                if st is not None:
                    notes.append(Note(d[0], st[0] / div, (tick - st[0]) / div, st[1]))
        if notes or name:
            tracks.append(Track(name or f"Track {len(tracks) + 1}", notes, chan, program))
    return MidiFile(div, bpm, sig, [t for t in tracks if t.notes])
