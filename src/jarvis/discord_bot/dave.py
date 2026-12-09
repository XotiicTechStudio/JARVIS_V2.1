"""Receiving voice in Discord's end-to-end encrypted calls (DAVE, required since March 2026).

discord-ext-voice-recv removes the transport encryption only, so since DAVE every received
frame is still encrypted and decodes as noise. This hook adds the second step: right after the
transport layer (and RTP padding) it decrypts the frame with the DAVE session discord.py 2.7
already keeps for sending, using the speaker's user id. A frame that can't be decrypted becomes
20 ms of silence so the reader keeps running.

Written for JARVIS after reading the approach of github.com/omarthailand2231/voice-recv-dave
(MIT). It relies on private parts of discord.py / voice_recv, so the versions are pinned."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

OPUS_SILENCE = b"\xf8\xff\xfe"
_installed = False
stats = {"ok": 0, "fail": 0, "bypass": 0, "nouser": 0, "passthru": 0, "resync": 0}


def strip_rtp_padding(data: bytes) -> bytes:
    """RTP padding: the last byte says how many bytes at the end are padding."""
    n = data[-1] if data else 0
    return data[:-n] if 0 < n <= len(data) else data


def dave_decrypt(vc: Any, ssrc: int, data: bytes, media: Any) -> bytes:
    """One transport-decrypted frame -> the opus frame (or silence if it can't be read)."""
    conn = getattr(vc, "_connection", None)
    session = getattr(conn, "dave_session", None)
    # not session.ready: davey keeps that False for a member that joined by MLS welcome (the
    # usual case for a bot) even once it holds everyone's keys, so just try to decrypt
    if session is None or not getattr(conn, "dave_protocol_version", 0):
        stats["bypass"] += 1
        return data  # not an encrypted call (yet): nothing to undo
    if data == OPUS_SILENCE:
        return data
    user_id = vc._get_id_from_ssrc(ssrc)
    if user_id is None:
        stats["nouser"] += 1
        return OPUS_SILENCE
    try:
        out = bytes(session.decrypt(user_id, media, bytes(data)))
    except Exception as exc:
        text = str(exc)
        if "Passthrough" in text or "Unencrypted" in text:
            stats["passthru"] += 1
            return data
        stats["fail"] += 1
        if stats["fail"] in (1, 10, 100) or stats["fail"] % 1000 == 0:
            log.warning("DAVE decrypt failed (%d failed, %d ok): %s",
                        stats["fail"], stats["ok"], exc)
        return OPUS_SILENCE
    stats["ok"] += 1
    if stats["ok"] == 1:
        log.info("first end-to-end encrypted voice frame decrypted")
    return out


def install() -> None:
    """Patches voice_recv's reader once (idempotent)."""
    global _installed
    if _installed:
        return
    import os

    if os.environ.get("JARVIS_DAVE_DEBUG"):  # troubleshooting: log the DAVE handshake
        for name in ("discord.gateway", "discord.voice_state"):
            logging.getLogger(name).setLevel(logging.DEBUG)
    import davey
    import discord.opus
    from discord.ext.voice_recv import opus as vr_opus
    from discord.ext.voice_recv import reader
    from nacl.exceptions import CryptoError

    media = davey.MediaType.audio
    original_init = reader.AudioReader.__init__

    def init(self: Any, *args: Any, **kwargs: Any) -> None:
        original_init(self, *args, **kwargs)
        transport: Callable[[Any], bytes] = self.decryptor.decrypt_rtp
        vc = self.voice_client

        def decrypt_rtp(packet: Any) -> bytes:
            try:
                data = transport(packet)
            except CryptoError:  # usually a new key after a reconnect
                stats["resync"] += 1
                key = getattr(vc, "secret_key", None)
                if key:
                    self.update_secret_key(bytes(key))
                return OPUS_SILENCE
            if getattr(packet, "padding", False) and data:
                data = strip_rtp_padding(data)
            if not data:
                return OPUS_SILENCE
            return dave_decrypt(vc, packet.ssrc, data, media)

        self.decryptor.decrypt_rtp = decrypt_rtp

    reader.AudioReader.__init__ = init  # type: ignore[method-assign]
    _signal_transitions()

    # a corrupt frame must not stop the whole reader: decode it as 20 ms of silence
    decoder_cls = getattr(vr_opus, "PacketDecoder", None)
    if decoder_cls is not None and hasattr(decoder_cls, "_decode_packet"):
        original_decode = decoder_cls._decode_packet

        def decode(self: Any, packet: Any) -> Any:
            try:
                return original_decode(self, packet)
            except discord.opus.OpusError:
                return packet, b"\x00" * 3840  # 20 ms, 48 kHz stereo 16-bit

        decoder_cls._decode_packet = decode
    _installed = True


def _signal_transitions() -> None:
    """discord.py 2.7.1 processes the MLS welcome/commit but never tells the DAVE session to
    switch keys (its own comment: "in the future, the session should be signaled too"), so the
    session stays not-ready and holds no decryptor for anyone (NoDecryptorForUser). davey says:
    after a welcome or commit call prepare_transition, and on execute call execute_transition."""
    import struct

    from discord import gateway, voice_state

    ws_cls = gateway.DiscordVoiceWebSocket
    original_binary = ws_cls.received_binary_message

    async def received_binary_message(self: Any, msg: bytes) -> None:
        await original_binary(self, msg)
        try:
            op = msg[2]
            if op not in (ws_cls.MLS_ANNOUNCE_COMMIT_TRANSITION, ws_cls.MLS_WELCOME):
                return
            state = self._connection
            session = state.dave_session
            if session is None:
                return
            tid = struct.unpack_from(">H", msg, 3)[0]
            version = state.dave_pending_transitions.get(tid, state.dave_protocol_version) or 1
            session.prepare_transition(tid, version)
            if tid == 0:  # 0 = use the new keys right away (no execute message follows)
                session.execute_transition(0)
            stats["prepared"] = stats.get("prepared", 0) + 1
        except Exception:
            log.debug("DAVE prepare_transition failed", exc_info=True)

    ws_cls.received_binary_message = received_binary_message  # type: ignore[method-assign]

    state_cls = voice_state.VoiceConnectionState
    original_execute = state_cls._execute_transition

    async def execute_transition(self: Any, transition_id: int) -> None:
        session = self.dave_session
        if session is not None:
            try:
                session.execute_transition(transition_id)
                stats["executed"] = stats.get("executed", 0) + 1
                log.info("DAVE keys switched (transition %d, ready=%s)", transition_id,
                         getattr(session, "ready", None))
            except Exception:
                log.debug("DAVE execute_transition failed", exc_info=True)
        await original_execute(self, transition_id)

    state_cls._execute_transition = execute_transition  # type: ignore[method-assign]
