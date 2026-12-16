"""Visual answers: JARVIS draws cards (timelines, charts, tables, flows ...) beside his reply.

Ported from Roamies (https://github.com/KenKaiii/Roamies) by Ken Kai, licensed AGPL-3.0: the
draw tool's checks (`draw.py`, from showcase/tauri/sidecar/draw.mjs) and the glowing card look
(`ink.py`, from showcase/roamies/glass.js and ink.js). See LICENSES/Roamies-AGPL-3.0.txt and
THIRD_PARTY_NOTICES.md. Changes: rewritten in Python; cards are rendered to images with Pillow
so every JARVIS window (WPF, Qt, web) can show them; only the card kinds below for now.
"""
